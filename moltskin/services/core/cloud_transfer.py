"""Move profiles between this device and the workspaces (personal space, teams) of the account.

Every profile is packed, encrypted on this device and uploaded as a new revision; the
server only stores ciphertext. Each device remembers the workspace a profile syncs with
and the revision it last synced, so an upload based on an older revision is refused
instead of overwriting newer cloud data. A profile syncs with one workspace at a time.
The manual sync API and auto sync both go through this module.
"""

from __future__ import annotations

import hashlib
from pathlib import Path
import shutil
import sqlite3
import tempfile
from typing import Any, Iterator

import httpx
from pydantic import ValidationError

from . import cloud_account, cloud_snapshot, cookies, db, launcher, profile_credentials, recycle, secret_store, sync_crypto
from .cloud_account import Account, CloudError, Workspace

TRANSFER_CHUNK = 1024 * 1024


def _import_export():
    # The profile import/export mapping lives with the settings API (file import/export).
    # Imported lazily: that router module imports core modules, including this one's users.
    from ..routers import system_settings

    return system_settings


# ---------------------------------------------------------------------------
# Server calls
# ---------------------------------------------------------------------------


def profiles_path(workspace_id: str, profile_id: str = "", suffix: str = "") -> str:
    path = f"/api/v1/workspaces/{workspace_id}/profiles"
    return f"{path}/{profile_id}{suffix}" if profile_id else path


def remote_profiles(account: Account, workspace_id: str) -> list[dict[str, Any]]:
    """The workspace's profiles this account may reach (a team member sees the assigned ones)."""
    return cloud_account.call(account.server_url, "GET", profiles_path(workspace_id), token=account.token)


def remote_profile(account: Account, workspace_id: str, profile_id: str) -> dict[str, Any] | None:
    return next((item for item in remote_profiles(account, workspace_id) if item["id"] == profile_id), None)


def _key(ws: Workspace) -> bytes:
    if ws.key is None:
        raise CloudError("CLOUD_DATA_UNREADABLE", ws.error or "无法解开这个空间的密钥", 409)
    return ws.key


def profile_key(ws: Workspace, profile_id: str, wrapped: str) -> bytes:
    try:
        return sync_crypto.unwrap(_key(ws), wrapped, sync_crypto.profile_key_purpose(profile_id))
    except sync_crypto.SyncCryptoError as exc:
        raise CloudError("CLOUD_DATA_UNREADABLE", "云端这个环境的密钥无法解开", 409) from exc


def remote_meta(ws: Workspace, remote: dict[str, Any]) -> dict[str, Any]:
    key = profile_key(ws, remote["id"], remote["wrapped_key"])
    try:
        return sync_crypto.decrypt_meta(key, remote["id"], remote["meta"])
    except sync_crypto.SyncCryptoError as exc:
        raise CloudError("CLOUD_DATA_UNREADABLE", "云端这个环境的资料无法解开", 409) from exc


def acquire_lease(
    account: Account, workspace_id: str, profile_id: str, *, timeout: httpx.Timeout = cloud_account.REQUEST_TIMEOUT
) -> dict[str, Any]:
    """Claim or renew the right to run the profile; another device's live lease raises PROFILE_IN_USE."""
    return cloud_account.call(
        account.server_url, "POST", profiles_path(workspace_id, profile_id, "/lease"), token=account.token,
        json={"force": False}, timeout=timeout,
    )


def release_lease(account: Account, workspace_id: str, profile_id: str) -> None:
    cloud_account.call(
        account.server_url, "DELETE", profiles_path(workspace_id, profile_id, "/lease"), token=account.token
    )


def find_workspace(account: Account, workspace_id: str) -> Workspace:
    found = next((ws for ws in cloud_account.workspaces(account) if ws.id == workspace_id), None)
    if found is None:
        raise CloudError("WORKSPACE_NOT_FOUND", "这个空间不存在，或你已不在这个团队", 404)
    return found


# ---------------------------------------------------------------------------
# Local bookkeeping (cloud_profiles)
# ---------------------------------------------------------------------------


def tracked(workspace_id: str) -> dict[str, Any]:
    with db.session() as conn:
        return {
            row["profile_id"]: row
            for row in conn.execute("SELECT * FROM cloud_profiles WHERE workspace_id=?", (workspace_id,))
        }


def all_tracked() -> dict[str, Any]:
    """Every sync record of this device, by profile."""
    with db.session() as conn:
        return {row["profile_id"]: row for row in conn.execute("SELECT * FROM cloud_profiles")}


def tracked_in(profile_id: str) -> str | None:
    """The workspace this device syncs the profile with, if any."""
    with db.session() as conn:
        row = conn.execute("SELECT workspace_id FROM cloud_profiles WHERE profile_id=?", (profile_id,)).fetchone()
    return row["workspace_id"] if row else None


def record_synced(
    workspace_id: str, profile_id: str, revision: int, *, digest: str, synced_at: str | None = None
) -> None:
    """Remember the revision now on both sides, and the local state it corresponds to.

    ``synced_at`` is when the local data was read and ``digest`` its state_digest. A profile
    syncs with one workspace, so a record in another one (moved into a team) is dropped.
    """
    with db.session() as conn:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute("DELETE FROM cloud_profiles WHERE profile_id=? AND workspace_id<>?", (profile_id, workspace_id))
        conn.execute(
            "INSERT INTO cloud_profiles(workspace_id, profile_id, revision, synced_at, state_digest) "
            "VALUES (?, ?, ?, ?, ?) "
            "ON CONFLICT(workspace_id, profile_id) DO UPDATE SET revision=excluded.revision, "
            "synced_at=excluded.synced_at, state_digest=excluded.state_digest, pending_upload=0, "
            "error_code=NULL, error_message=NULL",
            (workspace_id, profile_id, revision, synced_at or db.now(), digest),
        )


def is_dirty(sync, local) -> bool:
    """Whether the local profile changed since it was last synced.

    A closed browser session sets pending_upload; settings edits move profiles.updated_at
    past synced_at; file changes made while the browser was closed (cookie imports, state
    copied from another profile, extension assignments) change the state digest.
    """
    if sync["pending_upload"] or (local["updated_at"] and local["updated_at"] > sync["synced_at"]):
        return True
    recorded = sync["state_digest"]
    if not recorded:
        return False
    current = current_digest(local)
    if cloud_snapshot.same_digest_version(recorded, current):
        return current != recorded
    # Recorded by a Moltskin version whose digest covered other files, e.g. before an upgrade:
    # compare modification times instead, and once nothing changed keep the current digest so
    # later checks compare like with like. Without this every synced profile would look changed
    # after an upgrade, and a newer cloud revision would be reported as a conflict.
    if cloud_snapshot.changed_since(local["id"], Path(local["user_data_dir"]), sync["synced_at"]):
        return True
    with db.session() as conn:
        conn.execute(
            "UPDATE cloud_profiles SET state_digest=? WHERE workspace_id=? AND profile_id=? AND state_digest=?",
            (current, sync["workspace_id"], sync["profile_id"], recorded),
        )
    return False


def current_digest(local) -> str:
    return cloud_snapshot.state_digest(local["id"], Path(local["user_data_dir"]))


def mark_pending(workspace_id: str, profile_id: str) -> bool:
    """Flag a synced profile as changed locally; returns False for profiles that are not synced."""
    with db.session() as conn:
        return bool(conn.execute(
            "UPDATE cloud_profiles SET pending_upload=1 WHERE workspace_id=? AND profile_id=?",
            (workspace_id, profile_id),
        ).rowcount)


def record_error(workspace_id: str, profile_id: str, code: str | None, message: str | None) -> None:
    with db.session() as conn:
        conn.execute(
            "UPDATE cloud_profiles SET error_code=?, error_message=? WHERE workspace_id=? AND profile_id=?",
            (code, message, workspace_id, profile_id),
        )


def forget(workspace_id: str, profile_id: str) -> None:
    with db.session() as conn:
        conn.execute("DELETE FROM cloud_profiles WHERE workspace_id=? AND profile_id=?", (workspace_id, profile_id))


def _local_profile(profile_id: str):
    with db.session() as conn:
        return conn.execute(
            "SELECT id, name, user_data_dir, proxy_id, updated_at FROM profiles WHERE id=?", (profile_id,)
        ).fetchone()


def local_profiles() -> dict[str, Any]:
    with db.session() as conn:
        return {row["id"]: row for row in conn.execute("SELECT id, name, updated_at, user_data_dir FROM profiles")}


def remove_local(profile_id: str, *, actor: str = "autosync") -> None:
    """Delete a team profile this account can no longer reach, with its data and saved logins, and stop syncing it.

    Raises launcher.LaunchError while the profile is running.
    """
    with launcher.reserve_profiles_for_data([profile_id]), db.session() as conn:
        conn.execute("BEGIN IMMEDIATE")
        directory = _remove_record(conn, profile_id)
    if directory is not None:
        shutil.rmtree(directory, ignore_errors=True)
    db.log("cloud.team_profile_removed", profile_id, {}, actor=actor)


def _remove_record(conn, profile_id: str) -> str | None:
    """Delete the profile row, its sync records and saved logins; returns the data directory to remove."""
    directory = None
    if conn.execute("SELECT 1 FROM profiles WHERE id=?", (profile_id,)).fetchone():
        directory = recycle.remove_profile_record(conn, profile_id, True)
    conn.execute("DELETE FROM cloud_profiles WHERE profile_id=?", (profile_id,))
    profile_credentials.remove(conn, profile_id)
    return directory


# ---------------------------------------------------------------------------
# Listing
# ---------------------------------------------------------------------------


def needs_newer_client(meta: dict[str, Any]) -> bool:
    """Whether the cloud revision was written in a snapshot format this version cannot read."""
    return cloud_snapshot.too_new(meta.get("format"))


def _state(row: dict[str, Any], meta: dict[str, Any] | None, local, sync) -> str:
    if meta is None:
        return "unreadable"
    if needs_newer_client(meta) and (sync["revision"] if sync is not None else 0) < row["revision"]:
        return "needs_upgrade"
    if local is None:
        # A sync record without the profile means it was deleted on this device.
        return "deleted_locally" if sync is not None else "not_downloaded"
    local_revision = sync["revision"] if sync is not None else 0
    pending = sync is not None and is_dirty(sync, local)
    if local_revision < row["revision"]:
        return "conflict" if pending else "cloud_newer"
    if local_revision > row["revision"]:
        return "local_ahead"
    return "pending_upload" if pending else "synced"


def workspace_view(ws: Workspace) -> dict[str, Any]:
    return {"id": ws.id, "name": ws.name, "kind": ws.kind, "role": ws.role, "owner_email": ws.owner_email,
            "member_count": ws.member_count, "error": ws.error}


def list_view(account: Account) -> dict[str, Any]:
    workspaces = cloud_account.workspaces(account)
    locals_ = local_profiles()
    items = []
    for ws in workspaces:
        if ws.key is not None:
            items.extend(_workspace_items(account, ws, locals_))
    return {"host_os": cloud_account.host_os(), "workspaces": [workspace_view(ws) for ws in workspaces],
            "items": items, "unsynced": unsynced_local(items, locals_)}


def unsynced_local(items: list[dict[str, Any]], locals_: dict[str, Any]) -> list[dict[str, Any]]:
    """Local profiles never uploaded, oldest first, each with the cloud profile it collides with.

    Profiles of the same name on two devices are separate profiles with their own logins, so
    the user decides about those; ``cloud_copy`` is the most recently uploaded cloud profile
    with that name, if any. A local profile without a sync record whose ID is in the cloud is a
    separate profile under the same ID (starter profiles are seeded with fixed IDs on every
    install): its ``cloud_copy`` has ``same_id``, and it has to be moved to a new ID (``detach``)
    before the cloud copy can come here.
    """
    tracked_ids = set(all_tracked())
    by_id = {item["id"]: item for item in items}
    by_name: dict[str, dict[str, Any]] = {}
    for item in sorted(items, key=lambda item: item["updated_at"] or ""):
        by_name[item["name"].strip()] = item
    rows = sorted(locals_.values(), key=lambda row: (row["updated_at"] or "", row["id"]))
    unsynced = []
    for row in rows:
        if row["id"] in tracked_ids:
            continue
        same_id = row["id"] in by_id
        match = by_id[row["id"]] if same_id else by_name.get((row["name"] or "").strip())
        unsynced.append({
            "id": row["id"],
            "name": row["name"],
            "cloud_copy": None if match is None else {
                "id": match["id"],
                "workspace_id": match["workspace_id"],
                "same_id": same_id,
                "on_this_device": not same_id and match["id"] in locals_,
                "updated_by": match["updated_by"],
                "updated_at": match["updated_at"],
            },
        })
    return unsynced


def _workspace_items(account: Account, ws: Workspace, locals_: dict[str, Any]) -> list[dict[str, Any]]:
    syncs = tracked(ws.id)
    items = []
    for row in remote_profiles(account, ws.id):
        meta: dict[str, Any] | None
        try:
            meta = remote_meta(ws, row)
        except CloudError:
            meta = None
        sync = syncs.get(row["id"])
        local = locals_.get(row["id"])
        lease = row.get("lease")
        items.append({
            "id": row["id"],
            "workspace_id": ws.id,
            "name": (meta or {}).get("name") or row["id"],
            "os": (meta or {}).get("os") or "",
            "group": (meta or {}).get("group") or "",
            "revision": row["revision"],
            "local_revision": sync["revision"] if sync is not None else 0,
            "local_name": local["name"] if local is not None else None,
            "state": _state(row, meta, local, sync),
            "synced": sync is not None,
            "error": {"code": sync["error_code"], "message": sync["error_message"]}
            if sync is not None and sync["error_code"] else None,
            "size": row["blob_size"],
            "updated_at": row["updated_at"],
            "updated_by": (row.get("updated_by") or {}).get("device_name", ""),
            "in_use_by": lease["device_name"] if lease and not lease.get("mine") else "",
        })
    return items


# ---------------------------------------------------------------------------
# Upload
# ---------------------------------------------------------------------------


def _export_item(profile_id: str, proxy_id: str | None) -> dict[str, Any]:
    item = _import_export().profile_export_items([profile_id])[0]
    if item.get("proxy") and proxy_id:
        # Unlike a shared export file, a snapshot is end-to-end encrypted and stays within the
        # account, so it carries the proxy password and the profile works right after download.
        with db.session() as conn:
            row = conn.execute("SELECT password FROM proxies WHERE id=?", (proxy_id,)).fetchone()
        try:
            item["proxy"]["password"] = secret_store.decrypt(row["password"]) if row else ""
        except ValueError:
            item["proxy"]["password"] = ""
    return item


def _chunks(path: Path) -> Iterator[bytes]:
    with path.open("rb") as handle:
        while chunk := handle.read(TRANSFER_CHUNK):
            yield chunk


def _put_blob(account: Account, workspace_id: str, profile_id: str, sealed: Path) -> str:
    try:
        with cloud_account.http_client(account.server_url, account.token, timeout=cloud_account.TRANSFER_TIMEOUT) as client:
            response = client.put(
                profiles_path(workspace_id, profile_id, "/blob"),
                content=_chunks(sealed),
                headers={"Content-Type": "application/octet-stream", "Content-Length": str(sealed.stat().st_size)},
            )
    except httpx.HTTPError as exc:
        raise CloudError("CLOUD_UNREACHABLE", f"上传失败：{exc}", 502) from exc
    cloud_account.raise_for_response(response, signed_in=True)
    return response.json()["data"]["upload_id"]


def upload(
    account: Account, ws: Workspace, profile_id: str, *, force: bool = False, actor: str = "local"
) -> dict[str, Any]:
    """Upload the profile to ``ws`` as a new cloud revision.

    Raises CloudError (REVISION_CONFLICT when the cloud moved on since this device last
    synced, unless ``force``; TRACKED_ELSEWHERE for a profile that syncs with another
    workspace) and launcher.LaunchError while the profile is running.
    """
    local = _local_profile(profile_id)
    if local is None:
        raise CloudError("PROFILE_NOT_FOUND", "环境不存在", 404)
    current_ws = tracked_in(profile_id)
    if current_ws not in (None, ws.id):
        raise CloudError("TRACKED_ELSEWHERE", "这个环境已经和另一个空间同步", 409, workspace_id=current_ws)
    return _upload(account, ws, profile_id, local, force=force, actor=actor)


def _upload(account: Account, ws: Workspace, profile_id: str, local, *, force: bool, actor: str) -> dict[str, Any]:
    remote = remote_profile(account, ws.id, profile_id)
    sync = tracked(ws.id).get(profile_id)
    base_revision = sync["revision"] if sync is not None else 0
    if force:
        base_revision = remote["revision"] if remote else 0
    key = profile_key(ws, profile_id, remote["wrapped_key"]) if remote else sync_crypto.new_key()
    read_at = db.now()
    with tempfile.TemporaryDirectory(dir=cloud_snapshot.staging_dir(), prefix="upload-") as tmp:
        snapshot = Path(tmp) / "snapshot.tgz"
        sealed = Path(tmp) / "snapshot.msk"
        with launcher.reserve_profiles_for_data([profile_id]):
            item = _export_item(profile_id, local["proxy_id"])
            digest = current_digest(local)
            with snapshot.open("wb") as out:
                counts = cloud_snapshot.pack(profile_id, Path(local["user_data_dir"]), item, cloud_account.host_os(), out)
        with snapshot.open("rb") as src, sealed.open("wb") as dst:
            sync_crypto.encrypt_stream(key, profile_id, src, dst)
        snapshot.unlink()
        meta = {
            "name": local["name"],
            "group": item.get("group") or "",
            "os": cloud_account.host_os(),
            "format": cloud_snapshot.FORMAT,
        }
        upload_id = _put_blob(account, ws.id, profile_id, sealed)
        saved = cloud_account.call(
            account.server_url, "POST", profiles_path(ws.id, profile_id, "/commit"), token=account.token,
            json={
                "base_revision": base_revision,
                "wrapped_key": sync_crypto.wrap(_key(ws), key, sync_crypto.profile_key_purpose(profile_id)),
                "meta": sync_crypto.encrypt_meta(key, profile_id, meta),
                "upload_id": upload_id,
            },
        )
    record_synced(ws.id, profile_id, saved["revision"], digest=digest, synced_at=read_at)
    db.log("cloud.upload", profile_id, {"workspace": ws.id, "revision": saved["revision"], "force": force, **counts},
           actor=actor)
    return {"id": profile_id, "workspace_id": ws.id, "revision": saved["revision"], "size": saved["blob_size"], **counts}


def move_to_team(account: Account, profile_id: str, team: Workspace) -> dict[str, Any]:
    """Upload a profile from the personal space to a team, then delete the personal cloud copy.

    The account's other devices follow: they drop the personal copy and pick up the team's.
    """
    local = _local_profile(profile_id)
    if local is None:
        raise CloudError("PROFILE_NOT_FOUND", "环境不存在", 404)
    if team.kind != "team" or not team.adds_profiles:
        raise CloudError("FORBIDDEN", "你在这个团队里不能添加环境", 403)
    source = tracked_in(profile_id)
    if source == team.id:
        raise CloudError("ALREADY_IN_TEAM", "这个环境已经在这个团队里", 409)
    if source not in (None, account.personal_workspace_id):
        raise CloudError("TRACKED_ELSEWHERE", "团队里的环境不能移到其他团队", 409, workspace_id=source)
    old = remote_profile(account, source, profile_id) if source else None
    result = _upload(account, team, profile_id, local, force=False, actor="local")
    if old is not None:
        try:
            cloud_account.call(account.server_url, "DELETE", profiles_path(source, profile_id), token=account.token,
                               params={"base_revision": old["revision"]})
        except CloudError as exc:
            # The profile now syncs with the team either way; a leftover personal copy can
            # be deleted from the list later.
            result["personal_copy_left"] = exc.message
    db.log("cloud.move_to_team", profile_id, {"team": team.id})
    return result


# ---------------------------------------------------------------------------
# Download
# ---------------------------------------------------------------------------


def _download_sealed(account: Account, workspace_id: str, profile_id: str, remote: dict[str, Any], target: Path) -> int:
    digest = hashlib.sha256()
    try:
        with cloud_account.http_client(account.server_url, account.token, timeout=cloud_account.TRANSFER_TIMEOUT) as client:
            with client.stream("GET", profiles_path(workspace_id, profile_id, "/blob")) as response:
                if not response.is_success:
                    response.read()
                    cloud_account.raise_for_response(response, signed_in=True)
                revision = int(response.headers.get("X-Revision") or remote["revision"])
                with target.open("wb") as out:
                    for chunk in response.iter_bytes(TRANSFER_CHUNK):
                        digest.update(chunk)
                        out.write(chunk)
    except httpx.HTTPError as exc:
        raise CloudError("CLOUD_UNREACHABLE", f"下载失败：{exc}", 502) from exc
    expected = response.headers.get("X-Blob-Sha256") or remote["blob_sha256"]
    if digest.hexdigest() != expected:
        raise CloudError("DOWNLOAD_CORRUPTED", "下载的数据不完整，请重试", 502)
    return revision


def download(
    account: Account,
    ws: Workspace,
    profile_id: str,
    *,
    confirm_cross_os: bool = False,
    remote: dict[str, Any] | None = None,
    actor: str = "local",
) -> dict[str, Any]:
    """Replace (or create) the local profile with the cloud revision from ``ws``.

    Raises CloudError (CLIENT_TOO_OLD for a revision in a newer snapshot format;
    CROSS_OS_CONFIRM_REQUIRED for a profile last synced on another operating system unless
    confirmed) and launcher.LaunchError while the profile is running.
    """
    remote = remote or remote_profile(account, ws.id, profile_id)
    if remote is None:
        raise CloudError("PROFILE_NOT_FOUND", "云端没有这个环境", 404)
    key = profile_key(ws, profile_id, remote["wrapped_key"])
    meta = remote_meta(ws, remote)
    if needs_newer_client(meta):
        raise CloudError("CLIENT_TOO_OLD", cloud_snapshot.TOO_NEW_MESSAGE, 409)
    host_os = cloud_account.host_os()
    if meta.get("os") and meta["os"] != host_os and not confirm_cross_os:
        raise CloudError(
            "CROSS_OS_CONFIRM_REQUIRED",
            "这个环境上次在其他操作系统上同步。换到本机后，字体、语音等系统特征会和原来不同，确认后再下载",
            409, profile_os=meta["os"], host_os=host_os,
        )
    settings_api = _import_export()
    with tempfile.TemporaryDirectory(dir=cloud_snapshot.staging_dir(), prefix="download-") as tmp:
        sealed = Path(tmp) / "snapshot.msk"
        archive = Path(tmp) / "snapshot.tgz"
        revision = _download_sealed(account, ws.id, profile_id, remote, sealed)
        try:
            with sealed.open("rb") as src, archive.open("wb") as dst:
                sync_crypto.decrypt_stream(key, profile_id, src, dst)
        except sync_crypto.SyncCryptoError as exc:
            raise CloudError("CLOUD_DATA_INVALID", "云端数据校验失败，可能已损坏", 422) from exc
        sealed.unlink()
        try:
            snapshot = cloud_snapshot.unpack(archive, Path(tmp) / "unpacked")
            item = settings_api._read_import_profile(snapshot.profile)
        except cloud_snapshot.SnapshotTooNew as exc:
            raise CloudError("CLIENT_TOO_OLD", str(exc), 409) from exc
        except ValidationError as exc:
            raise CloudError("SNAPSHOT_INVALID", f"环境配置格式不正确：{exc.errors()[0]['msg']}", 422) from exc
        except ValueError as exc:  # includes cloud_snapshot.SnapshotError
            raise CloudError("SNAPSHOT_INVALID", str(exc), 422) from exc
        archive.unlink()
        try:
            summary, digest = _apply_snapshot(settings_api, profile_id, item, snapshot)
        except (cookies.CookieImportError, OSError, sqlite3.Error) as exc:
            raise CloudError("APPLY_FAILED", f"写入环境数据失败：{exc}", 500) from exc
    record_synced(ws.id, profile_id, revision, digest=digest)
    db.log("cloud.download", profile_id, {"workspace": ws.id, "revision": revision, **summary}, actor=actor)
    return {"id": profile_id, "workspace_id": ws.id, "revision": revision, **summary}


def _apply_snapshot(
    settings_api, profile_id: str, item: Any, snapshot: cloud_snapshot.Snapshot
) -> tuple[dict[str, Any], str]:
    with launcher.reserve_profiles_for_data([profile_id]):
        return _write_snapshot(settings_api, profile_id, item, snapshot)


def _write_snapshot(
    settings_api, profile_id: str, item: Any, snapshot: cloud_snapshot.Snapshot
) -> tuple[dict[str, Any], str]:
    """Create or replace the profile from ``snapshot``. The caller holds the profile's data reservation."""
    local = _local_profile(profile_id)
    created = local is None
    if created:
        name = settings_api._store_import_profile(item, profile_id=profile_id, proxy_password=True)
    else:
        name = settings_api._update_import_profile(profile_id, item, proxy_password=True)
    profile_dir = Path(_local_profile(profile_id)["user_data_dir"])
    try:
        summary = cloud_snapshot.apply(snapshot, profile_id, profile_dir)
        digest = current_digest(_local_profile(profile_id))
    except BaseException:
        if created:
            with db.session() as conn:
                conn.execute("BEGIN IMMEDIATE")
                directory = _remove_record(conn, profile_id)
            if directory is not None:
                shutil.rmtree(directory, ignore_errors=True)
        raise
    return {"name": name, "created": created, **summary}, digest


def detach(profile_id: str, *, actor: str = "local") -> dict[str, Any]:
    """Move a local profile that was never linked to the cloud to a new ID, with all its data.

    Every install seeds its starter profiles under the same fixed IDs, so a starter profile
    uploaded from another device has the ID of this device's own, separate starter profile.
    Moving the local one aside frees the ID for the cloud copy. The copy goes through the same
    snapshot as a sync between devices, so it keeps the configuration, cookies, site storage,
    bookmarks, history, extensions, saved logins and open tabs. Records elsewhere in Moltskin
    that refer to the profile by ID (stores, schedules, agent memories) stay with the old ID.

    Raises CloudError (ALREADY_SYNCED for a profile linked to a cloud copy) and
    launcher.LaunchError while the profile is running.
    """
    local = _local_profile(profile_id)
    if local is None:
        raise CloudError("PROFILE_NOT_FOUND", "环境不存在", 404)
    if tracked_in(profile_id) is not None:
        raise CloudError("ALREADY_SYNCED", "这个环境已经和云端同步，不需要分开", 409)
    settings_api = _import_export()
    from . import main  # imported lazily for the same reason as _import_export

    new_profile_id = main.new_id("pf")
    with launcher.reserve_profiles_for_data([profile_id, new_profile_id]):
        with tempfile.TemporaryDirectory(dir=cloud_snapshot.staging_dir(), prefix="detach-") as tmp:
            archive = Path(tmp) / "snapshot.tgz"
            item = _export_item(profile_id, local["proxy_id"])
            try:
                with archive.open("wb") as out:
                    cloud_snapshot.pack(profile_id, Path(local["user_data_dir"]), item, cloud_account.host_os(), out)
                snapshot = cloud_snapshot.unpack(archive, Path(tmp) / "unpacked")
                _write_snapshot(settings_api, new_profile_id, settings_api._read_import_profile(snapshot.profile), snapshot)
            except (ValueError, ValidationError, cookies.CookieImportError, OSError, sqlite3.Error) as exc:
                # The original is untouched; a half-written copy was removed by _write_snapshot.
                raise CloudError("DETACH_FAILED", f"复制环境数据失败：{exc}", 500) from exc
        with db.session() as conn:
            conn.execute("BEGIN IMMEDIATE")
            original = conn.execute("SELECT name, sort_order FROM profiles WHERE id=?", (profile_id,)).fetchone()
            directory = _remove_record(conn, profile_id)
            # The copy was created while the original still held its name and place in the list.
            conn.execute("UPDATE profiles SET name=?, sort_order=? WHERE id=?",
                         (original["name"], original["sort_order"], new_profile_id))
    if directory is not None:
        shutil.rmtree(directory, ignore_errors=True)
    db.log("cloud.detach", new_profile_id, {"from": profile_id}, actor=actor)
    return {"id": new_profile_id, "from": profile_id, "name": original["name"]}


# ---------------------------------------------------------------------------
# Delete
# ---------------------------------------------------------------------------


def delete(account: Account, workspace_id: str, profile_id: str) -> dict[str, Any]:
    remote = remote_profile(account, workspace_id, profile_id)
    if remote is None:
        raise CloudError("PROFILE_NOT_FOUND", "云端没有这个环境", 404)
    cloud_account.call(
        account.server_url, "DELETE", profiles_path(workspace_id, profile_id), token=account.token,
        params={"base_revision": remote["revision"]},
    )
    forget(workspace_id, profile_id)
    db.log("cloud.delete", profile_id, {"workspace": workspace_id, "revision": remote["revision"]})
    return {"id": profile_id, "deleted": True}

"""Move profiles between this device and the signed-in account's cloud workspace.

Every profile is packed, encrypted on this device and uploaded as a new revision; the
server only stores ciphertext. Each device remembers, per workspace, the revision it last
synced, so an upload based on an older revision is refused instead of overwriting newer
cloud data. The manual sync API and auto sync both go through this module.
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

from . import cloud_account, cloud_snapshot, cookies, db, launcher, recycle, secret_store, sync_crypto
from .cloud_account import Account, CloudError

TRANSFER_CHUNK = 1024 * 1024


def _import_export():
    # The profile import/export mapping lives with the settings API (file import/export).
    # Imported lazily: that router module imports core modules, including this one's users.
    from ..routers import system_settings

    return system_settings


# ---------------------------------------------------------------------------
# Server calls
# ---------------------------------------------------------------------------


def profiles_path(account: Account, profile_id: str = "", suffix: str = "") -> str:
    path = f"/api/v1/workspaces/{account.workspace_id}/profiles"
    return f"{path}/{profile_id}{suffix}" if profile_id else path


def remote_profiles(account: Account) -> list[dict[str, Any]]:
    return cloud_account.call(account.server_url, "GET", profiles_path(account), token=account.token)


def remote_profile(account: Account, profile_id: str) -> dict[str, Any] | None:
    return next((item for item in remote_profiles(account) if item["id"] == profile_id), None)


def profile_key(account: Account, profile_id: str, wrapped: str) -> bytes:
    try:
        return sync_crypto.unwrap(account.workspace_key, wrapped, sync_crypto.profile_key_purpose(profile_id))
    except sync_crypto.SyncCryptoError as exc:
        raise CloudError("CLOUD_DATA_UNREADABLE", "云端这个环境的密钥无法解开", 409) from exc


def remote_meta(account: Account, remote: dict[str, Any]) -> dict[str, Any]:
    key = profile_key(account, remote["id"], remote["wrapped_key"])
    try:
        return sync_crypto.decrypt_meta(key, remote["id"], remote["meta"])
    except sync_crypto.SyncCryptoError as exc:
        raise CloudError("CLOUD_DATA_UNREADABLE", "云端这个环境的资料无法解开", 409) from exc


def acquire_lease(account: Account, profile_id: str, *, timeout: httpx.Timeout = cloud_account.REQUEST_TIMEOUT) -> dict[str, Any]:
    """Claim or renew the right to run the profile; another device's live lease raises PROFILE_IN_USE."""
    return cloud_account.call(
        account.server_url, "POST", profiles_path(account, profile_id, "/lease"), token=account.token,
        json={"force": False}, timeout=timeout,
    )


def release_lease(account: Account, profile_id: str) -> None:
    cloud_account.call(account.server_url, "DELETE", profiles_path(account, profile_id, "/lease"), token=account.token)


# ---------------------------------------------------------------------------
# Local bookkeeping (cloud_profiles)
# ---------------------------------------------------------------------------


def tracked(workspace_id: str) -> dict[str, Any]:
    with db.session() as conn:
        return {
            row["profile_id"]: row
            for row in conn.execute("SELECT * FROM cloud_profiles WHERE workspace_id=?", (workspace_id,))
        }


def record_synced(
    workspace_id: str, profile_id: str, revision: int, *, digest: str, synced_at: str | None = None
) -> None:
    """Remember the revision now on both sides, and the local state it corresponds to.

    ``synced_at`` is when the local data was read and ``digest`` its state_digest.
    """
    with db.session() as conn:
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
    return bool(sync["state_digest"]) and current_digest(local) != sync["state_digest"]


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


# ---------------------------------------------------------------------------
# Listing
# ---------------------------------------------------------------------------


def _state(row: dict[str, Any], meta_ok: bool, local, sync) -> str:
    if not meta_ok:
        return "unreadable"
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


def list_view(account: Account) -> dict[str, Any]:
    remote = remote_profiles(account)
    syncs = tracked(account.workspace_id)
    locals_ = local_profiles()
    items = []
    for row in remote:
        meta: dict[str, Any] = {}
        meta_ok = True
        try:
            meta = remote_meta(account, row)
        except CloudError:
            meta_ok = False
        sync = syncs.get(row["id"])
        local = locals_.get(row["id"])
        lease = row.get("lease")
        items.append({
            "id": row["id"],
            "name": meta.get("name") or row["id"],
            "os": meta.get("os") or "",
            "group": meta.get("group") or "",
            "revision": row["revision"],
            "local_revision": sync["revision"] if sync is not None else 0,
            "local_name": local["name"] if local is not None else None,
            "state": _state(row, meta_ok, local, sync),
            "synced": sync is not None,
            "error": {"code": sync["error_code"], "message": sync["error_message"]}
            if sync is not None and sync["error_code"] else None,
            "size": row["blob_size"],
            "updated_at": row["updated_at"],
            "updated_by": (row.get("updated_by") or {}).get("device_name", ""),
            "in_use_by": lease["device_name"] if lease and not lease.get("mine") else "",
        })
    return {"host_os": cloud_account.host_os(), "items": items}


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


def _put_blob(account: Account, profile_id: str, sealed: Path) -> str:
    try:
        with cloud_account.http_client(account.server_url, account.token, timeout=cloud_account.TRANSFER_TIMEOUT) as client:
            response = client.put(
                profiles_path(account, profile_id, "/blob"),
                content=_chunks(sealed),
                headers={"Content-Type": "application/octet-stream", "Content-Length": str(sealed.stat().st_size)},
            )
    except httpx.HTTPError as exc:
        raise CloudError("CLOUD_UNREACHABLE", f"上传失败：{exc}", 502) from exc
    cloud_account.raise_for_response(response, signed_in=True)
    return response.json()["data"]["upload_id"]


def upload(account: Account, profile_id: str, *, force: bool = False, actor: str = "local") -> dict[str, Any]:
    """Upload the profile as a new cloud revision.

    Raises CloudError (REVISION_CONFLICT when the cloud moved on since this device last
    synced, unless ``force``) and launcher.LaunchError while the profile is running.
    """
    local = _local_profile(profile_id)
    if local is None:
        raise CloudError("PROFILE_NOT_FOUND", "环境不存在", 404)
    remote = remote_profile(account, profile_id)
    sync = tracked(account.workspace_id).get(profile_id)
    base_revision = sync["revision"] if sync is not None else 0
    if force:
        base_revision = remote["revision"] if remote else 0
    key = profile_key(account, profile_id, remote["wrapped_key"]) if remote else sync_crypto.new_key()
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
        upload_id = _put_blob(account, profile_id, sealed)
        saved = cloud_account.call(
            account.server_url, "POST", profiles_path(account, profile_id, "/commit"), token=account.token,
            json={
                "base_revision": base_revision,
                "wrapped_key": sync_crypto.wrap(account.workspace_key, key, sync_crypto.profile_key_purpose(profile_id)),
                "meta": sync_crypto.encrypt_meta(key, profile_id, meta),
                "upload_id": upload_id,
            },
        )
    record_synced(account.workspace_id, profile_id, saved["revision"], digest=digest, synced_at=read_at)
    db.log("cloud.upload", profile_id, {"revision": saved["revision"], "force": force, **counts}, actor=actor)
    return {"id": profile_id, "revision": saved["revision"], "size": saved["blob_size"], **counts}


# ---------------------------------------------------------------------------
# Download
# ---------------------------------------------------------------------------


def _download_sealed(account: Account, profile_id: str, remote: dict[str, Any], target: Path) -> int:
    digest = hashlib.sha256()
    try:
        with cloud_account.http_client(account.server_url, account.token, timeout=cloud_account.TRANSFER_TIMEOUT) as client:
            with client.stream("GET", profiles_path(account, profile_id, "/blob")) as response:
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
    profile_id: str,
    *,
    confirm_cross_os: bool = False,
    remote: dict[str, Any] | None = None,
    actor: str = "local",
) -> dict[str, Any]:
    """Replace (or create) the local profile with the cloud revision.

    Raises CloudError (CROSS_OS_CONFIRM_REQUIRED for a profile last synced on another
    operating system unless confirmed) and launcher.LaunchError while the profile is running.
    """
    remote = remote or remote_profile(account, profile_id)
    if remote is None:
        raise CloudError("PROFILE_NOT_FOUND", "云端没有这个环境", 404)
    key = profile_key(account, profile_id, remote["wrapped_key"])
    meta = remote_meta(account, remote)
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
        revision = _download_sealed(account, profile_id, remote, sealed)
        try:
            with sealed.open("rb") as src, archive.open("wb") as dst:
                sync_crypto.decrypt_stream(key, profile_id, src, dst)
        except sync_crypto.SyncCryptoError as exc:
            raise CloudError("CLOUD_DATA_INVALID", "云端数据校验失败，可能已损坏", 422) from exc
        sealed.unlink()
        try:
            snapshot = cloud_snapshot.unpack(archive, Path(tmp) / "unpacked")
            item = settings_api._read_import_profile(snapshot.profile)
        except ValidationError as exc:
            raise CloudError("SNAPSHOT_INVALID", f"环境配置格式不正确：{exc.errors()[0]['msg']}", 422) from exc
        except ValueError as exc:  # includes cloud_snapshot.SnapshotError
            raise CloudError("SNAPSHOT_INVALID", str(exc), 422) from exc
        archive.unlink()
        try:
            summary, digest = _apply_snapshot(settings_api, profile_id, item, snapshot)
        except (cookies.CookieImportError, OSError, sqlite3.Error) as exc:
            raise CloudError("APPLY_FAILED", f"写入环境数据失败：{exc}", 500) from exc
    record_synced(account.workspace_id, profile_id, revision, digest=digest)
    db.log("cloud.download", profile_id, {"revision": revision, **summary}, actor=actor)
    return {"id": profile_id, "revision": revision, **summary}


def _apply_snapshot(
    settings_api, profile_id: str, item: Any, snapshot: cloud_snapshot.Snapshot
) -> tuple[dict[str, Any], str]:
    with launcher.reserve_profiles_for_data([profile_id]):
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
                    directory = recycle.remove_profile_record(conn, profile_id, True)
                if directory is not None:
                    shutil.rmtree(directory, ignore_errors=True)
            raise
    return {"name": name, "created": created, **summary}, digest


# ---------------------------------------------------------------------------
# Delete
# ---------------------------------------------------------------------------


def delete(account: Account, profile_id: str) -> dict[str, Any]:
    remote = remote_profile(account, profile_id)
    if remote is None:
        raise CloudError("PROFILE_NOT_FOUND", "云端没有这个环境", 404)
    cloud_account.call(
        account.server_url, "DELETE", profiles_path(account, profile_id), token=account.token,
        params={"base_revision": remote["revision"]},
    )
    forget(account.workspace_id, profile_id)
    db.log("cloud.delete", profile_id, {"revision": remote["revision"]})
    return {"id": profile_id, "deleted": True}

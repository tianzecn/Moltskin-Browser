"""Account sync API: sign in to a sync server and move profiles between this device and the cloud.

Every profile is packed, encrypted on this device and uploaded as a new revision; the
server only stores ciphertext. Each device remembers the revision it last synced, so an
upload based on an older revision is refused instead of overwriting newer cloud data.
"""

from __future__ import annotations

import hashlib
from pathlib import Path
import shutil
import tempfile
from typing import Any, Iterator

import httpx
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, ValidationError

from ..core import cloud_account, cloud_snapshot, cookies, db, launcher, recycle, secret_store, sync_crypto
from ..core.cloud_account import Account, CloudError
from . import system_settings

router = APIRouter(tags=["cloud-sync"])

UPLOAD_CHUNK = 1024 * 1024


class SignInRequest(BaseModel):
    server_url: str = Field(default_factory=lambda: cloud_account.DEFAULT_SERVER, max_length=300)
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=1024)


class RegisterRequest(SignInRequest):
    invite_code: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=8, max_length=1024)


class RecoverRequest(BaseModel):
    server_url: str = Field(default_factory=lambda: cloud_account.DEFAULT_SERVER, max_length=300)
    email: str = Field(min_length=3, max_length=254)
    recovery_code: str = Field(min_length=1, max_length=64)
    new_password: str = Field(min_length=8, max_length=1024)


class UploadRequest(BaseModel):
    # Overwrite the cloud copy even if another device uploaded a newer revision.
    force: bool = False


class DownloadRequest(BaseModel):
    # The profile was last uploaded from another operating system; system fonts and voices will differ.
    confirm_cross_os: bool = False


def _http(exc: CloudError) -> HTTPException:
    return HTTPException(exc.status, detail=exc.detail())


def _account_view(account: Account) -> dict[str, Any]:
    view: dict[str, Any] = {
        "signed_in": True,
        "server_url": account.server_url,
        "email": account.email,
        "device_name": account.device_name,
        "host_os": cloud_account.host_os(),
    }
    try:
        view["usage"] = cloud_account.usage(account)
    except CloudError as exc:
        if exc.code == "CLOUD_SIGNED_OUT":
            return _signed_out_view(exc.message)
        view["usage_error"] = exc.message
    return view


def _signed_out_view(notice: str = "") -> dict[str, Any]:
    return {"signed_in": False, "default_server": cloud_account.DEFAULT_SERVER, "notice": notice}


@router.get("/api/v1/cloud/account")
def cloud_status():
    try:
        account = cloud_account.current()
    except CloudError as exc:
        return {"data": {**_signed_out_view(), "signed_in": True, "error": exc.detail()}}
    return {"data": _account_view(account) if account else _signed_out_view()}


@router.post("/api/v1/cloud/register")
def cloud_register(payload: RegisterRequest):
    try:
        account, recovery_code = cloud_account.register(
            payload.server_url, payload.invite_code, payload.email, payload.password
        )
    except CloudError as exc:
        raise _http(exc) from exc
    return {"data": {"account": _account_view(account), "recovery_code": recovery_code}}


@router.post("/api/v1/cloud/login")
def cloud_login(payload: SignInRequest):
    try:
        account = cloud_account.login(payload.server_url, payload.email, payload.password)
    except CloudError as exc:
        raise _http(exc) from exc
    return {"data": _account_view(account)}


@router.post("/api/v1/cloud/recover")
def cloud_recover(payload: RecoverRequest):
    try:
        account = cloud_account.recover(payload.server_url, payload.email, payload.recovery_code, payload.new_password)
    except CloudError as exc:
        raise _http(exc) from exc
    return {"data": _account_view(account)}


@router.post("/api/v1/cloud/logout")
def cloud_logout():
    return {"data": cloud_account.logout()}


# ---------------------------------------------------------------------------
# Profiles
# ---------------------------------------------------------------------------


def _require() -> Account:
    try:
        return cloud_account.require()
    except CloudError as exc:
        raise _http(exc) from exc


def _profiles_path(account: Account, profile_id: str = "", suffix: str = "") -> str:
    path = f"/api/v1/workspaces/{account.workspace_id}/profiles"
    return f"{path}/{profile_id}{suffix}" if profile_id else path


def _remote_profiles(account: Account) -> list[dict[str, Any]]:
    return cloud_account.call(account.server_url, "GET", _profiles_path(account), token=account.token)


def _remote_profile(account: Account, profile_id: str) -> dict[str, Any] | None:
    return next((item for item in _remote_profiles(account) if item["id"] == profile_id), None)


def _local_revisions() -> dict[str, int]:
    with db.session() as conn:
        return {row["profile_id"]: row["revision"] for row in conn.execute("SELECT profile_id, revision FROM cloud_profiles")}


def _set_local_revision(profile_id: str, revision: int) -> None:
    with db.session() as conn:
        conn.execute(
            "INSERT INTO cloud_profiles(profile_id, revision, synced_at) VALUES (?, ?, ?) "
            "ON CONFLICT(profile_id) DO UPDATE SET revision=excluded.revision, synced_at=excluded.synced_at",
            (profile_id, revision, db.now()),
        )


def _profile_key(account: Account, profile_id: str, wrapped: str) -> bytes:
    try:
        return sync_crypto.unwrap(account.workspace_key, wrapped, sync_crypto.profile_key_purpose(profile_id))
    except sync_crypto.SyncCryptoError as exc:
        raise HTTPException(409, detail={"code": "CLOUD_DATA_UNREADABLE", "message": "云端这个环境的密钥无法解开"}) from exc


def _local_profile(profile_id: str):
    with db.session() as conn:
        return conn.execute("SELECT id, name, user_data_dir, proxy_id FROM profiles WHERE id=?", (profile_id,)).fetchone()


@router.get("/api/v1/cloud/profiles")
def cloud_profiles():
    account = _require()
    try:
        remote = _remote_profiles(account)
    except CloudError as exc:
        raise _http(exc) from exc
    revisions = _local_revisions()
    with db.session() as conn:
        local_names = {row["id"]: row["name"] for row in conn.execute("SELECT id, name FROM profiles")}
    items = []
    for row in remote:
        meta: dict[str, Any] = {}
        state = "not_downloaded"
        try:
            key = sync_crypto.unwrap(account.workspace_key, row["wrapped_key"], sync_crypto.profile_key_purpose(row["id"]))
            meta = sync_crypto.decrypt_meta(key, row["id"], row["meta"])
        except sync_crypto.SyncCryptoError:
            state = "unreadable"
        local_revision = revisions.get(row["id"], 0)
        if state != "unreadable" and row["id"] in local_names:
            state = "synced" if local_revision == row["revision"] else "cloud_newer" if local_revision < row["revision"] else "local_ahead"
        lease = row.get("lease")
        items.append({
            "id": row["id"],
            "name": meta.get("name") or row["id"],
            "os": meta.get("os") or "",
            "group": meta.get("group") or "",
            "revision": row["revision"],
            "local_revision": local_revision,
            "local_name": local_names.get(row["id"]),
            "state": state,
            "size": row["blob_size"],
            "updated_at": row["updated_at"],
            "updated_by": (row.get("updated_by") or {}).get("device_name", ""),
            "in_use_by": lease["device_name"] if lease and not lease.get("mine") else "",
        })
    return {"data": {"host_os": cloud_account.host_os(), "items": items}}


def _export_item(profile_id: str, proxy_id: str | None) -> dict[str, Any]:
    item = system_settings.profile_export_items([profile_id])[0]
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
        while chunk := handle.read(UPLOAD_CHUNK):
            yield chunk


def _put_blob(account: Account, profile_id: str, sealed: Path) -> str:
    try:
        with cloud_account.http_client(account.server_url, account.token, timeout=cloud_account.TRANSFER_TIMEOUT) as client:
            response = client.put(
                _profiles_path(account, profile_id, "/blob"),
                content=_chunks(sealed),
                headers={"Content-Type": "application/octet-stream", "Content-Length": str(sealed.stat().st_size)},
            )
    except httpx.HTTPError as exc:
        raise CloudError("CLOUD_UNREACHABLE", f"上传失败：{exc}", 502) from exc
    cloud_account.raise_for_response(response, signed_in=True)
    return response.json()["data"]["upload_id"]


@router.post("/api/v1/cloud/profiles/{profile_id}/upload")
def cloud_upload(profile_id: str, payload: UploadRequest | None = None):
    force = bool(payload and payload.force)
    account = _require()
    local = _local_profile(profile_id)
    if local is None:
        raise HTTPException(404, detail={"code": "PROFILE_NOT_FOUND", "message": "环境不存在"})
    try:
        remote = _remote_profile(account, profile_id)
        base_revision = _local_revisions().get(profile_id, 0)
        if force:
            base_revision = remote["revision"] if remote else 0
        profile_key = _profile_key(account, profile_id, remote["wrapped_key"]) if remote else sync_crypto.new_key()
        with tempfile.TemporaryDirectory(dir=cloud_snapshot.staging_dir(), prefix="upload-") as tmp:
            snapshot = Path(tmp) / "snapshot.tgz"
            sealed = Path(tmp) / "snapshot.msk"
            with launcher.reserve_profiles_for_data([profile_id]):
                item = _export_item(profile_id, local["proxy_id"])
                with snapshot.open("wb") as out:
                    counts = cloud_snapshot.pack(
                        profile_id, Path(local["user_data_dir"]), item, cloud_account.host_os(), out
                    )
            with snapshot.open("rb") as src, sealed.open("wb") as dst:
                sync_crypto.encrypt_stream(profile_key, profile_id, src, dst)
            snapshot.unlink()
            meta = {
                "name": local["name"],
                "group": item.get("group") or "",
                "os": cloud_account.host_os(),
                "format": cloud_snapshot.FORMAT,
            }
            upload_id = _put_blob(account, profile_id, sealed)
            saved = cloud_account.call(
                account.server_url, "POST", _profiles_path(account, profile_id, "/commit"), token=account.token,
                json={
                    "base_revision": base_revision,
                    "wrapped_key": sync_crypto.wrap(
                        account.workspace_key, profile_key, sync_crypto.profile_key_purpose(profile_id)
                    ),
                    "meta": sync_crypto.encrypt_meta(profile_key, profile_id, meta),
                    "upload_id": upload_id,
                },
            )
    except CloudError as exc:
        raise _http(exc) from exc
    except launcher.LaunchError as exc:
        raise HTTPException(exc.status, detail={"code": exc.code, "message": exc.message}) from exc
    _set_local_revision(profile_id, saved["revision"])
    db.log("cloud.upload", profile_id, {"revision": saved["revision"], "force": force, **counts})
    return {"data": {"id": profile_id, "revision": saved["revision"], "size": saved["blob_size"], **counts}}


def _download_sealed(account: Account, profile_id: str, remote: dict[str, Any], target: Path) -> int:
    digest = hashlib.sha256()
    try:
        with cloud_account.http_client(account.server_url, account.token, timeout=cloud_account.TRANSFER_TIMEOUT) as client:
            with client.stream("GET", _profiles_path(account, profile_id, "/blob")) as response:
                if not response.is_success:
                    response.read()
                    cloud_account.raise_for_response(response, signed_in=True)
                revision = int(response.headers.get("X-Revision") or remote["revision"])
                with target.open("wb") as out:
                    for chunk in response.iter_bytes(UPLOAD_CHUNK):
                        digest.update(chunk)
                        out.write(chunk)
    except httpx.HTTPError as exc:
        raise CloudError("CLOUD_UNREACHABLE", f"下载失败：{exc}", 502) from exc
    expected = response.headers.get("X-Blob-Sha256") or remote["blob_sha256"]
    if digest.hexdigest() != expected:
        raise CloudError("DOWNLOAD_CORRUPTED", "下载的数据不完整，请重试", 502)
    return revision


@router.post("/api/v1/cloud/profiles/{profile_id}/download")
def cloud_download(profile_id: str, payload: DownloadRequest | None = None):
    confirm_cross_os = bool(payload and payload.confirm_cross_os)
    account = _require()
    try:
        remote = _remote_profile(account, profile_id)
    except CloudError as exc:
        raise _http(exc) from exc
    if remote is None:
        raise HTTPException(404, detail={"code": "PROFILE_NOT_FOUND", "message": "云端没有这个环境"})
    profile_key = _profile_key(account, profile_id, remote["wrapped_key"])
    try:
        meta = sync_crypto.decrypt_meta(profile_key, profile_id, remote["meta"])
    except sync_crypto.SyncCryptoError as exc:
        raise HTTPException(409, detail={"code": "CLOUD_DATA_UNREADABLE", "message": "云端这个环境的资料无法解开"}) from exc
    host_os = cloud_account.host_os()
    if meta.get("os") and meta["os"] != host_os and not confirm_cross_os:
        raise HTTPException(409, detail={
            "code": "CROSS_OS_CONFIRM_REQUIRED",
            "message": "这个环境上次在其他操作系统上同步。换到本机后，字体、语音等系统特征会和原来不同，确认后再下载",
            "profile_os": meta["os"],
            "host_os": host_os,
        })
    with tempfile.TemporaryDirectory(dir=cloud_snapshot.staging_dir(), prefix="download-") as tmp:
        sealed = Path(tmp) / "snapshot.msk"
        archive = Path(tmp) / "snapshot.tgz"
        try:
            revision = _download_sealed(account, profile_id, remote, sealed)
            with sealed.open("rb") as src, archive.open("wb") as dst:
                sync_crypto.decrypt_stream(profile_key, profile_id, src, dst)
        except CloudError as exc:
            raise _http(exc) from exc
        except sync_crypto.SyncCryptoError as exc:
            raise HTTPException(422, detail={"code": "CLOUD_DATA_INVALID", "message": "云端数据校验失败，可能已损坏"}) from exc
        sealed.unlink()
        try:
            snapshot = cloud_snapshot.unpack(archive, Path(tmp) / "unpacked")
            item = system_settings._read_import_profile(snapshot.profile)
        except cloud_snapshot.SnapshotError as exc:
            raise HTTPException(422, detail={"code": "SNAPSHOT_INVALID", "message": str(exc)}) from exc
        except ValidationError as exc:
            raise HTTPException(422, detail={"code": "SNAPSHOT_INVALID", "message": f"环境配置格式不正确：{exc.errors()[0]['msg']}"}) from exc
        except ValueError as exc:
            raise HTTPException(422, detail={"code": "SNAPSHOT_INVALID", "message": str(exc)}) from exc
        archive.unlink()
        try:
            summary = _apply_snapshot(profile_id, item, snapshot)
        except launcher.LaunchError as exc:
            raise HTTPException(exc.status, detail={"code": exc.code, "message": exc.message}) from exc
        except (cookies.CookieImportError, OSError) as exc:
            raise HTTPException(500, detail={"code": "APPLY_FAILED", "message": f"写入环境数据失败：{exc}"}) from exc
    _set_local_revision(profile_id, revision)
    db.log("cloud.download", profile_id, {"revision": revision, **summary})
    return {"data": {"id": profile_id, "revision": revision, **summary}}


def _apply_snapshot(profile_id: str, item: Any, snapshot: cloud_snapshot.Snapshot) -> dict[str, Any]:
    with launcher.reserve_profiles_for_data([profile_id]):
        local = _local_profile(profile_id)
        created = local is None
        if created:
            name = system_settings._store_import_profile(item, profile_id=profile_id, proxy_password=True)
        else:
            name = system_settings._update_import_profile(profile_id, item, proxy_password=True)
        profile_dir = Path(_local_profile(profile_id)["user_data_dir"])
        try:
            summary = cloud_snapshot.apply(snapshot, profile_id, profile_dir)
        except BaseException:
            if created:
                with db.session() as conn:
                    conn.execute("BEGIN IMMEDIATE")
                    directory = recycle.remove_profile_record(conn, profile_id, True)
                if directory is not None:
                    shutil.rmtree(directory, ignore_errors=True)
            raise
    return {"name": name, "created": created, **summary}


@router.delete("/api/v1/cloud/profiles/{profile_id}")
def cloud_delete(profile_id: str):
    account = _require()
    try:
        remote = _remote_profile(account, profile_id)
        if remote is None:
            raise HTTPException(404, detail={"code": "PROFILE_NOT_FOUND", "message": "云端没有这个环境"})
        cloud_account.call(
            account.server_url, "DELETE", _profiles_path(account, profile_id), token=account.token,
            params={"base_revision": remote["revision"]},
        )
    except CloudError as exc:
        raise _http(exc) from exc
    with db.session() as conn:
        conn.execute("DELETE FROM cloud_profiles WHERE profile_id=?", (profile_id,))
    db.log("cloud.delete", profile_id, {"revision": remote["revision"]})
    return {"data": {"id": profile_id, "deleted": True}}

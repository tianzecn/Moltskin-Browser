"""Account sync API: sign in to a sync server and move profiles between this device and the cloud.

The transfer itself lives in core.cloud_transfer (shared with auto sync in
core.cloud_autosync); this module maps it onto HTTP.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from ..core import cloud_account, cloud_autosync, cloud_transfer, launcher
from ..core.cloud_account import Account, CloudError

router = APIRouter(tags=["cloud-sync"])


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


class SettingsRequest(BaseModel):
    auto_sync: bool


def _http(exc: CloudError | launcher.LaunchError) -> HTTPException:
    if isinstance(exc, launcher.LaunchError):
        return HTTPException(exc.status, detail={"code": exc.code, "message": exc.message})
    return HTTPException(exc.status, detail=exc.detail())


def _account_view(account: Account) -> dict[str, Any]:
    view: dict[str, Any] = {
        "signed_in": True,
        "server_url": account.server_url,
        "email": account.email,
        "device_name": account.device_name,
        "host_os": cloud_account.host_os(),
        "auto_sync": cloud_account.auto_sync_enabled(),
        "autosync": cloud_autosync.status(),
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
    cloud_autosync.wake()
    return {"data": {"account": _account_view(account), "recovery_code": recovery_code}}


@router.post("/api/v1/cloud/login")
def cloud_login(payload: SignInRequest):
    try:
        account = cloud_account.login(payload.server_url, payload.email, payload.password)
    except CloudError as exc:
        raise _http(exc) from exc
    cloud_autosync.wake()
    return {"data": _account_view(account)}


@router.post("/api/v1/cloud/recover")
def cloud_recover(payload: RecoverRequest):
    try:
        account = cloud_account.recover(payload.server_url, payload.email, payload.recovery_code, payload.new_password)
    except CloudError as exc:
        raise _http(exc) from exc
    cloud_autosync.wake()
    return {"data": _account_view(account)}


@router.post("/api/v1/cloud/logout")
def cloud_logout():
    return {"data": cloud_account.logout()}


@router.put("/api/v1/cloud/settings")
def cloud_settings(payload: SettingsRequest):
    try:
        cloud_account.set_auto_sync(payload.auto_sync)
    except CloudError as exc:
        raise _http(exc) from exc
    if payload.auto_sync:
        cloud_autosync.wake()
    return {"data": {"auto_sync": payload.auto_sync}}


@router.post("/api/v1/cloud/sync-now")
def cloud_sync_now():
    _require()
    if not cloud_account.auto_sync_enabled():
        raise HTTPException(409, detail={"code": "AUTO_SYNC_OFF", "message": "自动同步已关闭"})
    cloud_autosync.wake()
    return {"data": {"queued": True}}


# ---------------------------------------------------------------------------
# Profiles
# ---------------------------------------------------------------------------


def _require() -> Account:
    try:
        return cloud_account.require()
    except CloudError as exc:
        raise _http(exc) from exc


@router.get("/api/v1/cloud/profiles")
def cloud_profiles():
    account = _require()
    try:
        return {"data": cloud_transfer.list_view(account)}
    except CloudError as exc:
        raise _http(exc) from exc


@router.post("/api/v1/cloud/profiles/{profile_id}/upload")
def cloud_upload(profile_id: str, payload: UploadRequest | None = None):
    account = _require()
    try:
        return {"data": cloud_transfer.upload(account, profile_id, force=bool(payload and payload.force))}
    except (CloudError, launcher.LaunchError) as exc:
        raise _http(exc) from exc


@router.post("/api/v1/cloud/profiles/{profile_id}/download")
def cloud_download(profile_id: str, payload: DownloadRequest | None = None):
    account = _require()
    try:
        return {"data": cloud_transfer.download(
            account, profile_id, confirm_cross_os=bool(payload and payload.confirm_cross_os)
        )}
    except (CloudError, launcher.LaunchError) as exc:
        raise _http(exc) from exc


@router.delete("/api/v1/cloud/profiles/{profile_id}")
def cloud_delete(profile_id: str):
    account = _require()
    try:
        return {"data": cloud_transfer.delete(account, profile_id)}
    except CloudError as exc:
        raise _http(exc) from exc

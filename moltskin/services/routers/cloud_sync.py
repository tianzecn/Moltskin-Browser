"""Account sync API: sign in, move profiles between this device and the cloud, manage teams.

The transfer itself lives in core.cloud_transfer (shared with auto sync in
core.cloud_autosync) and teams in core.cloud_team; this module maps them onto HTTP.
"""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from ..core import cloud_account, cloud_autosync, cloud_team, cloud_transfer, launcher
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
    # Where a profile that does not sync yet goes; the personal space by default. Naming a
    # team for a profile that syncs with the personal space moves it into the team.
    workspace_id: str | None = Field(default=None, max_length=64)


class DownloadRequest(BaseModel):
    # The profile was last uploaded from another operating system; system fonts and voices will differ.
    confirm_cross_os: bool = False
    workspace_id: str | None = Field(default=None, max_length=64)


class TeamRequest(BaseModel):
    name: str = Field(min_length=1, max_length=80)


class MemberRequest(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    role: Literal["admin", "member", "use_only"] = "member"


class RoleRequest(BaseModel):
    role: Literal["admin", "member", "use_only"]


class AssignRequest(BaseModel):
    profile_ids: list[str] = Field(default_factory=list, max_length=10000)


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
        "user_id": account.user_id,
        "device_name": account.device_name,
        "host_os": cloud_account.host_os(),
        "auto_sync": cloud_account.auto_sync_enabled(),
        "autosync": cloud_autosync.status(),
    }
    try:
        overview = cloud_account.overview(account)
    except CloudError as exc:
        if exc.code == "CLOUD_SIGNED_OUT":
            return _signed_out_view(exc.message)
        view["usage_error"] = exc.message
        return view
    view["usage"] = {"quota_bytes": overview.quota_bytes, "used_bytes": overview.used_bytes}
    view["workspaces"] = [cloud_transfer.workspace_view(ws) for ws in overview.workspaces]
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


def _workspace(account: Account, workspace_id: str | None) -> cloud_account.Workspace:
    return cloud_transfer.find_workspace(account, workspace_id or account.personal_workspace_id)


@router.post("/api/v1/cloud/profiles/{profile_id}/upload")
def cloud_upload(profile_id: str, payload: UploadRequest | None = None):
    account = _require()
    payload = payload or UploadRequest()
    try:
        current = cloud_transfer.tracked_in(profile_id)
        target = _workspace(account, payload.workspace_id or current)
        if target.kind == "team" and current != target.id and current in (None, account.personal_workspace_id):
            result = cloud_transfer.move_to_team(account, profile_id, target)
        else:
            result = cloud_transfer.upload(account, target, profile_id, force=payload.force)
    except (CloudError, launcher.LaunchError) as exc:
        raise _http(exc) from exc
    return {"data": result}


@router.post("/api/v1/cloud/profiles/{profile_id}/download")
def cloud_download(profile_id: str, payload: DownloadRequest | None = None):
    account = _require()
    payload = payload or DownloadRequest()
    try:
        ws = _workspace(account, payload.workspace_id or cloud_transfer.tracked_in(profile_id))
        return {"data": cloud_transfer.download(account, ws, profile_id, confirm_cross_os=payload.confirm_cross_os)}
    except (CloudError, launcher.LaunchError) as exc:
        raise _http(exc) from exc


@router.post("/api/v1/cloud/profiles/{profile_id}/detach")
def cloud_detach(profile_id: str):
    """Move a local profile that shares its ID with a cloud profile to a new ID, keeping its data."""
    _require()
    try:
        return {"data": cloud_transfer.detach(profile_id)}
    except (CloudError, launcher.LaunchError) as exc:
        raise _http(exc) from exc


@router.delete("/api/v1/cloud/profiles/{profile_id}")
def cloud_delete(profile_id: str, workspace_id: str | None = None):
    account = _require()
    try:
        target = workspace_id or cloud_transfer.tracked_in(profile_id) or account.personal_workspace_id
        return {"data": cloud_transfer.delete(account, target, profile_id)}
    except CloudError as exc:
        raise _http(exc) from exc


# ---------------------------------------------------------------------------
# Teams
# ---------------------------------------------------------------------------


def _team_call(work):
    try:
        result = work()
    except CloudError as exc:
        raise _http(exc) from exc
    # Membership and assignments decide what this device syncs; reconcile right away.
    cloud_autosync.wake()
    return {"data": result}


@router.post("/api/v1/cloud/teams")
def cloud_team_create(payload: TeamRequest):
    account = _require()
    return _team_call(lambda: cloud_team.create(account, payload.name))


@router.delete("/api/v1/cloud/teams/{workspace_id}")
def cloud_team_delete(workspace_id: str):
    account = _require()
    return _team_call(lambda: cloud_team.delete(account, workspace_id))


@router.post("/api/v1/cloud/teams/{workspace_id}/leave")
def cloud_team_leave(workspace_id: str):
    account = _require()
    return _team_call(lambda: cloud_team.leave(account, workspace_id))


@router.get("/api/v1/cloud/teams/{workspace_id}/members")
def cloud_team_members(workspace_id: str):
    account = _require()
    try:
        return {"data": cloud_team.members(account, workspace_id)}
    except CloudError as exc:
        raise _http(exc) from exc


@router.post("/api/v1/cloud/teams/{workspace_id}/members")
def cloud_team_add(workspace_id: str, payload: MemberRequest):
    account = _require()
    return _team_call(lambda: cloud_team.add_member(account, workspace_id, payload.email, payload.role))


@router.patch("/api/v1/cloud/teams/{workspace_id}/members/{user_id}")
def cloud_team_role(workspace_id: str, user_id: str, payload: RoleRequest):
    account = _require()
    return _team_call(lambda: cloud_team.set_role(account, workspace_id, user_id, payload.role))


@router.delete("/api/v1/cloud/teams/{workspace_id}/members/{user_id}")
def cloud_team_remove(workspace_id: str, user_id: str):
    account = _require()
    return _team_call(lambda: cloud_team.remove_member(account, workspace_id, user_id))


@router.put("/api/v1/cloud/teams/{workspace_id}/members/{user_id}/profiles")
def cloud_team_assign(workspace_id: str, user_id: str, payload: AssignRequest):
    account = _require()
    return _team_call(lambda: cloud_team.assign(account, workspace_id, user_id, payload.profile_ids))

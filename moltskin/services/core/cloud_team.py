"""Teams of the signed-in account: create and delete teams, manage members and assignments.

A team is a workspace with several members. Adding someone seals the team's workspace key
to their public key on this device, so the server only relays it. Which profiles a member
reaches is enforced by the server; the "use only" limits by ``team_access``.
"""

from __future__ import annotations

from typing import Any

from . import cloud_account, db, sync_crypto
from .cloud_account import Account, CloudError, Workspace

ROLES = ("admin", "member", "use_only")


def _path(workspace_id: str, suffix: str = "") -> str:
    return f"/api/v1/workspaces/{workspace_id}{suffix}"


def _call(account: Account, method: str, path: str, **kwargs: Any) -> Any:
    return cloud_account.call(account.server_url, method, path, token=account.token, **kwargs)


def team(account: Account, workspace_id: str) -> Workspace:
    found = next((ws for ws in cloud_account.workspaces(account) if ws.id == workspace_id), None)
    if found is None or found.kind != "team":
        raise CloudError("TEAM_NOT_FOUND", "团队不存在，或你已不在这个团队", 404)
    return found


def create(account: Account, name: str) -> dict[str, Any]:
    key = sync_crypto.new_key()
    created = _call(account, "POST", "/api/v1/workspaces", json={
        "name": name.strip(),
        "wrapped_workspace_key": sync_crypto.wrap(account.account_key, key, sync_crypto.WORKSPACE_KEY),
    })
    db.log("cloud.team_create", None, {"team": created["id"]})
    return created


def delete(account: Account, workspace_id: str) -> dict[str, Any]:
    _call(account, "DELETE", _path(workspace_id))
    db.log("cloud.team_delete", None, {"team": workspace_id})
    return {"id": workspace_id, "deleted": True}


def members(account: Account, workspace_id: str) -> list[dict[str, Any]]:
    return _call(account, "GET", _path(workspace_id, "/members"))


def add_member(account: Account, workspace_id: str, email: str, role: str) -> dict[str, Any]:
    target = team(account, workspace_id)
    if target.key is None:
        raise CloudError("CLOUD_DATA_UNREADABLE", "无法解开这个团队的密钥", 409)
    found = _call(account, "POST", _path(workspace_id, "/members/lookup"), json={"email": email})
    try:
        sealed = sync_crypto.seal(found["public_key"], target.key, sync_crypto.workspace_key_purpose(workspace_id))
    except sync_crypto.SyncCryptoError as exc:
        raise CloudError("INVALID_PUBLIC_KEY", str(exc), 502) from exc
    added = _call(account, "POST", _path(workspace_id, "/members"), json={
        "user_id": found["user_id"], "role": role, "wrapped_workspace_key": sealed,
    })
    db.log("cloud.team_member_add", None, {"team": workspace_id, "role": role})
    return added


def set_role(account: Account, workspace_id: str, user_id: str, role: str) -> dict[str, Any]:
    return _call(account, "PATCH", _path(workspace_id, f"/members/{user_id}"), json={"role": role})


def remove_member(account: Account, workspace_id: str, user_id: str) -> dict[str, Any]:
    removed = _call(account, "DELETE", _path(workspace_id, f"/members/{user_id}"))
    db.log("cloud.team_member_remove", None, {"team": workspace_id})
    return removed


def leave(account: Account, workspace_id: str) -> dict[str, Any]:
    """Leave the team; the next sync pass removes its profiles from this device."""
    return remove_member(account, workspace_id, account.user_id)


def assign(account: Account, workspace_id: str, user_id: str, profile_ids: list[str]) -> dict[str, Any]:
    return _call(account, "PUT", _path(workspace_id, f"/members/{user_id}/profiles"),
                 json={"profile_ids": profile_ids})

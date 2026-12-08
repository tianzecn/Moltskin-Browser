"""Limits on team profiles assigned to this account as "use only".

A use-only member may open a team profile's browser and fill in its saved logins, and its
login state still syncs back to the team, but may not see its passwords or TOTP secrets,
change its settings, read or export its cookies, copy its data into other profiles, or
delete it. The member's device holds the keys to the data, so the
sync server cannot enforce this; these checks are where the desktop app does.

Roles come from cloud_workspaces, the workspace list last seen on the server, so the
limits hold offline and after signing out.
"""

from __future__ import annotations

from collections.abc import Iterable

from fastapi import HTTPException

from . import db

USE_ONLY_MESSAGE = "这是团队分配给你的「仅使用」环境，只能打开浏览器，不能修改、导出、复制或删除"
CREDENTIALS_MESSAGE = "这是团队分配给你的「仅使用」环境，只能自动填入账号密码，不能查看"


def use_only_ids(profile_ids: Iterable[str] | None = None) -> set[str]:
    """The given profiles (or all) that this device may only use."""
    with db.session() as conn:
        restricted = {
            row["profile_id"]
            for row in conn.execute(
                "SELECT p.profile_id FROM cloud_profiles p JOIN cloud_workspaces w ON w.id = p.workspace_id "
                "WHERE w.kind = 'team' AND w.role = 'use_only'"
            )
        }
    return restricted if profile_ids is None else restricted & set(profile_ids)


def require_editable(*profile_ids: str) -> None:
    if use_only_ids(profile_ids):
        raise HTTPException(403, detail={"code": "PROFILE_USE_ONLY", "message": USE_ONLY_MESSAGE})


def require_credentials_visible(*profile_ids: str) -> None:
    if use_only_ids(profile_ids):
        raise HTTPException(403, detail={"code": "PROFILE_USE_ONLY", "message": CREDENTIALS_MESSAGE})

"""A profile's saved logins in portable form, for cloud snapshots.

On this device the account password, TOTP secret and vault entries are encrypted with the
local key (``secret_store``), which never leaves the machine. A snapshot carries them in
plain text inside its end-to-end encrypted archive, and the receiving device encrypts them
again with its own key.
"""

from __future__ import annotations

import json
from typing import Any

from . import db, secret_store, vault

VAULT_FIELDS = ("id", "title", "platform", "site_url", "username", "notes", "created_at", "updated_at")


def _plain(value: str | None) -> str:
    if not value:
        return ""
    try:
        return secret_store.decrypt(value) or ""
    except ValueError:
        return ""  # written under a key this device no longer has; it cannot be recovered here


def _sealed(value: Any) -> str:
    text = str(value or "")
    return (secret_store.encrypt(text) or "") if text else ""


def export(profile_id: str) -> dict[str, Any]:
    with db.session() as conn:
        vault._ensure_table(conn)
        row = conn.execute(
            "SELECT account_username, account_password, totp_secret FROM profiles WHERE id=?", (profile_id,)
        ).fetchone()
        items = conn.execute("SELECT * FROM vault_items WHERE profile_id=? ORDER BY id", (profile_id,)).fetchall()
    return {
        "account": {
            "username": row["account_username"] or "",
            "password": _plain(row["account_password"]),
            "totp_secret": _plain(row["totp_secret"]),
        },
        "vault": [
            {
                **{name: item[name] or "" for name in VAULT_FIELDS},
                "password": _plain(item["password_enc"]),
                "totp_secret": _plain(item["totp_secret_enc"]),
            }
            for item in items
        ],
    }


def validate(raw: Any) -> dict[str, Any]:
    """Check the shape of a snapshot's credentials; raises ValueError."""
    if not isinstance(raw, dict) or not isinstance(raw.get("account"), dict) or not isinstance(raw.get("vault"), list):
        raise ValueError("快照中的账号凭证格式不正确")
    for item in raw["vault"]:
        if not isinstance(item, dict) or not str(item.get("id") or "").strip():
            raise ValueError("快照中的密码保险箱条目格式不正确")
    return raw


def apply(profile_id: str, data: dict[str, Any]) -> int:
    """Replace the profile's login and bound vault entries with the snapshot's; returns the entry count."""
    account = data["account"]
    with db.session() as conn:
        vault._ensure_table(conn)
        conn.execute("BEGIN IMMEDIATE")
        conn.execute(
            "UPDATE profiles SET account_username=?, account_password=?, totp_secret=? WHERE id=?",
            (str(account.get("username") or "")[:160], _sealed(account.get("password")),
             _sealed(account.get("totp_secret")), profile_id),
        )
        keep = [str(item["id"]) for item in data["vault"]]
        conn.execute(
            "DELETE FROM vault_items WHERE profile_id=? AND id NOT IN (SELECT value FROM json_each(?))",
            (profile_id, json.dumps(keep)),
        )
        now = db.now()
        for item in data["vault"]:
            conn.execute(
                "INSERT INTO vault_items(id, title, platform, site_url, username, password_enc, totp_secret_enc, "
                "profile_id, notes, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(id) DO UPDATE SET title=excluded.title, platform=excluded.platform, "
                "site_url=excluded.site_url, username=excluded.username, password_enc=excluded.password_enc, "
                "totp_secret_enc=excluded.totp_secret_enc, profile_id=excluded.profile_id, notes=excluded.notes, "
                "created_at=excluded.created_at, updated_at=excluded.updated_at",
                (str(item["id"]), str(item.get("title") or ""), str(item.get("platform") or ""),
                 str(item.get("site_url") or ""), str(item.get("username") or ""), _sealed(item.get("password")),
                 _sealed(item.get("totp_secret")), profile_id, str(item.get("notes") or ""),
                 str(item.get("created_at") or now), str(item.get("updated_at") or now)),
            )
    return len(data["vault"])


def remove(conn, profile_id: str) -> None:
    """Drop the vault entries bound to a profile that leaves this device (inside the caller's transaction)."""
    vault._ensure_table(conn)
    conn.execute("DELETE FROM vault_items WHERE profile_id=?", (profile_id,))


def digest_lines(profile_id: str) -> list[str]:
    """What changes when a bound vault entry is added, edited or removed (for change detection)."""
    with db.session() as conn:
        vault._ensure_table(conn)
        rows = conn.execute(
            "SELECT id, updated_at FROM vault_items WHERE profile_id=? ORDER BY id", (profile_id,)
        ).fetchall()
    return [f"vault\0{row['id']}\0{row['updated_at']}" for row in rows]


def last_change(profile_id: str) -> str:
    """When a vault entry bound to the profile was last edited ("" when it has none)."""
    with db.session() as conn:
        vault._ensure_table(conn)
        row = conn.execute("SELECT MAX(updated_at) AS at FROM vault_items WHERE profile_id=?", (profile_id,)).fetchone()
    return row["at"] or ""

"""Encrypted multi-account credential vault (Fernet at rest + RFC 6238 TOTP + biometric autofill)."""

from __future__ import annotations

import secrets
import string
import uuid
from typing import Any

from . import db, secret_store, social_accounts


def _ensure_table(conn) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS vault_items (
            id TEXT PRIMARY KEY,
            title TEXT NOT NULL,
            platform TEXT NOT NULL DEFAULT '',
            site_url TEXT NOT NULL DEFAULT '',
            username TEXT NOT NULL DEFAULT '',
            password_enc TEXT NOT NULL DEFAULT '',
            totp_secret_enc TEXT NOT NULL DEFAULT '',
            profile_id TEXT NOT NULL DEFAULT '',
            notes TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
        """
    )


def _serialize_row(row, profile_map: dict[str, dict[str, Any]]) -> dict[str, Any]:
    has_pw = bool(row["password_enc"])
    has_totp = bool(row["totp_secret_enc"])
    totp_code = ""
    totp_remaining = 0
    if has_totp:
        try:
            raw_totp = secret_store.decrypt(row["totp_secret_enc"]) or ""
            if raw_totp:
                t = social_accounts.generate_totp(raw_totp)
                totp_code = str(t.get("code") or "")
                totp_remaining = int(t.get("remaining_seconds") or 0)
        except Exception:  # noqa: BLE001
            totp_code = ""
            totp_remaining = 0
    pid = row["profile_id"] or ""
    pinfo = profile_map.get(pid) or {}
    return {
        "id": row["id"],
        "title": row["title"],
        "platform": row["platform"] or "",
        "site_url": row["site_url"] or "",
        "username": row["username"] or "",
        "has_password": has_pw,
        "has_totp": has_totp,
        "totp_code": totp_code,
        "totp_remaining": totp_remaining,
        "profile_id": pid,
        "profile_name": pinfo.get("name") or "",
        "profile_status": pinfo.get("status") or "",
        "notes": row["notes"] or "",
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def _load_profile_map(conn) -> dict[str, dict[str, Any]]:
    rows = conn.execute("SELECT id, name, status FROM profiles").fetchall()
    return {r["id"]: {"name": r["name"], "status": r["status"]} for r in rows}


def list_items(
    *,
    q: str = "",
    profile_id: str = "",
    platform: str = "",
) -> list[dict[str, Any]]:
    query = (q or "").strip().lower()
    pid_filter = (profile_id or "").strip()
    plat_filter = (platform or "").strip().lower()
    with db.session() as conn:
        _ensure_table(conn)
        pmap = _load_profile_map(conn)
        rows = conn.execute("SELECT * FROM vault_items ORDER BY updated_at DESC, created_at DESC").fetchall()
    out: list[dict[str, Any]] = []
    for r in rows:
        item = _serialize_row(r, pmap)
        if pid_filter and item["profile_id"] != pid_filter:
            continue
        if plat_filter and item["platform"].lower() != plat_filter:
            continue
        if query:
            hay = " ".join(
                [item["title"], item["platform"], item["site_url"], item["username"], item["profile_name"], item["notes"]]
            ).lower()
            if query not in hay:
                continue
        out.append(item)
    return out


def create_item(
    *,
    title: str,
    platform: str = "",
    site_url: str = "",
    username: str = "",
    password: str = "",
    totp_secret: str = "",
    profile_id: str = "",
    notes: str = "",
) -> dict[str, Any]:
    clean_title = (title or "").strip()
    if not clean_title:
        raise ValueError("凭证名称不能为空")
    item_id = f"vt_{uuid.uuid4().hex[:12]}"
    now = db.now()
    pw_enc = secret_store.encrypt(password) if password else ""
    totp_clean = (totp_secret or "").strip()
    if totp_clean:
        social_accounts.generate_totp(totp_clean)
    totp_enc = secret_store.encrypt(totp_clean) if totp_clean else ""
    with db.session() as conn:
        _ensure_table(conn)
        conn.execute(
            """
            INSERT INTO vault_items
                (id, title, platform, site_url, username, password_enc, totp_secret_enc, profile_id, notes, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                item_id,
                clean_title[:120],
                (platform or "").strip()[:48],
                (site_url or "").strip()[:300],
                (username or "").strip()[:200],
                pw_enc or "",
                totp_enc or "",
                (profile_id or "").strip()[:64],
                (notes or "").strip()[:500],
                now,
                now,
            ),
        )
        pmap = _load_profile_map(conn)
        row = conn.execute("SELECT * FROM vault_items WHERE id = ?", (item_id,)).fetchone()
    db.log("vault.create", item_id, {"title": clean_title})
    return _serialize_row(row, pmap)


def update_item(item_id: str, patch: dict[str, Any]) -> dict[str, Any]:
    with db.session() as conn:
        _ensure_table(conn)
        row = conn.execute("SELECT * FROM vault_items WHERE id = ?", (item_id,)).fetchone()
        if row is None:
            raise KeyError("凭证不存在")
        title = str(patch.get("title", row["title"])).strip()
        if not title:
            raise ValueError("凭证名称不能为空")
        platform = str(patch.get("platform", row["platform"])).strip()[:48]
        site_url = str(patch.get("site_url", row["site_url"])).strip()[:300]
        username = str(patch.get("username", row["username"])).strip()[:200]
        profile_id = str(patch.get("profile_id", row["profile_id"])).strip()[:64]
        notes = str(patch.get("notes", row["notes"])).strip()[:500]

        pw_enc = row["password_enc"]
        if "password" in patch and patch["password"] is not None:
            raw_pw = str(patch["password"])
            if raw_pw != "":
                pw_enc = secret_store.encrypt(raw_pw) or ""
        if patch.get("clear_password"):
            pw_enc = ""

        totp_enc = row["totp_secret_enc"]
        if "totp_secret" in patch and patch["totp_secret"] is not None:
            raw_totp = str(patch["totp_secret"]).strip()
            if raw_totp != "":
                social_accounts.generate_totp(raw_totp)
                totp_enc = secret_store.encrypt(raw_totp) or ""
        if patch.get("clear_totp"):
            totp_enc = ""

        now = db.now()
        conn.execute(
            """
            UPDATE vault_items
            SET title=?, platform=?, site_url=?, username=?, password_enc=?, totp_secret_enc=?,
                profile_id=?, notes=?, updated_at=?
            WHERE id=?
            """,
            (title[:120], platform, site_url, username, pw_enc, totp_enc, profile_id, notes, now, item_id),
        )
        pmap = _load_profile_map(conn)
        updated = conn.execute("SELECT * FROM vault_items WHERE id = ?", (item_id,)).fetchone()
    db.log("vault.update", item_id, {"title": title})
    return _serialize_row(updated, pmap)


def delete_item(item_id: str) -> None:
    with db.session() as conn:
        _ensure_table(conn)
        cur = conn.execute("DELETE FROM vault_items WHERE id = ?", (item_id,))
        if cur.rowcount == 0:
            raise KeyError("凭证不存在")
    db.log("vault.delete", item_id)


def reveal_secret(item_id: str) -> dict[str, Any]:
    with db.session() as conn:
        _ensure_table(conn)
        row = conn.execute("SELECT * FROM vault_items WHERE id = ?", (item_id,)).fetchone()
        if row is None:
            raise KeyError("凭证不存在")
    pw = secret_store.decrypt(row["password_enc"]) if row["password_enc"] else ""
    totp_code = ""
    totp_remaining = 0
    if row["totp_secret_enc"]:
        raw_totp = secret_store.decrypt(row["totp_secret_enc"]) or ""
        if raw_totp:
            t = social_accounts.generate_totp(raw_totp)
            totp_code = str(t.get("code") or "")
            totp_remaining = int(t.get("remaining_seconds") or 0)
    db.log("vault.reveal", item_id, {"title": row["title"]})
    return {
        "id": item_id,
        "username": row["username"] or "",
        "password": pw or "",
        "totp_code": totp_code,
        "totp_remaining": totp_remaining,
    }


def autofill_item(item_id: str, profile_id: str = "", *, submit: bool = False) -> dict[str, Any]:
    with db.session() as conn:
        _ensure_table(conn)
        row = conn.execute("SELECT * FROM vault_items WHERE id = ?", (item_id,)).fetchone()
        if row is None:
            raise KeyError("凭证不存在")
        target_pid = (profile_id or row["profile_id"] or "").strip()
        if not target_pid:
            raise ValueError("请先为该凭证绑定浏览器窗口，或选择目标运行中窗口")
        prof = conn.execute("SELECT id, name, status, user_data_dir FROM profiles WHERE id = ?", (target_pid,)).fetchone()
        if prof is None:
            raise KeyError("目标浏览器窗口不存在")
        if prof["status"] != "running":
            raise ValueError(f"窗口「{prof['name']}」尚未启动，请先打开窗口后再填入")
    pw = secret_store.decrypt(row["password_enc"]) if row["password_enc"] else ""
    totp = secret_store.decrypt(row["totp_secret_enc"]) if row["totp_secret_enc"] else ""
    result = social_accounts.autofill_credentials(
        str(prof["user_data_dir"]),
        username=row["username"] or "",
        password=pw or "",
        totp_secret=totp or "",
        submit=submit,
    )
    db.log("vault.autofill", item_id, {"profile_id": target_pid, "filled": result.get("filled_fields", [])})
    return result


def item_profile(item_id: str) -> str:
    """The profile an entry is bound to ('' when unbound); raises KeyError when it does not exist."""
    with db.session() as conn:
        _ensure_table(conn)
        row = conn.execute("SELECT profile_id FROM vault_items WHERE id = ?", (item_id,)).fetchone()
    if row is None:
        raise KeyError("凭证不存在")
    return row["profile_id"] or ""


def import_from_profiles(skip_profiles: set[str] | frozenset[str] = frozenset()) -> dict[str, int]:
    imported = 0
    skipped = 0
    now = db.now()
    with db.session() as conn:
        _ensure_table(conn)
        existing = {
            (r["profile_id"], r["platform"].lower(), r["username"].lower())
            for r in conn.execute("SELECT profile_id, platform, username FROM vault_items").fetchall()
        }
        profiles = conn.execute(
            "SELECT id, name, social_platform, account_username, account_password, totp_secret FROM profiles"
        ).fetchall()
        for p in profiles:
            if p["id"] in skip_profiles:
                continue
            uname = (p["account_username"] or "").strip()
            has_sec = bool(p["account_password"] or p["totp_secret"])
            if not uname and not has_sec:
                continue
            plat = (p["social_platform"] or "").strip()
            key = (p["id"], plat.lower(), uname.lower())
            if key in existing:
                skipped += 1
                continue
            item_id = f"vt_{uuid.uuid4().hex[:12]}"
            conn.execute(
                """
                INSERT INTO vault_items
                    (id, title, platform, site_url, username, password_enc, totp_secret_enc, profile_id, notes, created_at, updated_at)
                VALUES (?, ?, ?, '', ?, ?, ?, ?, '', ?, ?)
                """,
                (
                    item_id,
                    p["name"],
                    plat,
                    uname,
                    p["account_password"] or "",
                    p["totp_secret"] or "",
                    p["id"],
                    now,
                    now,
                ),
            )
            existing.add(key)
            imported += 1
    if imported:
        db.log("vault.import", None, {"imported": imported, "skipped": skipped})
    return {"imported": imported, "skipped": skipped}


def sync_profile_platform_credentials(
    profile_id: str,
    profile_name: str,
    entries: list[dict[str, Any]],
) -> None:
    """Upsert per-platform credentials for a multi-platform browser window inside `vault_items`."""
    if not profile_id or not entries:
        return
    now = db.now()
    prepared: list[tuple[str, str, str | None, str | None, bool, bool, str]] = []
    for raw in entries:
        if not isinstance(raw, dict):
            continue
        plat_list = social_accounts.parse_platforms(raw.get("platform") or "")
        if not plat_list:
            continue
        plat = plat_list[0]
        uname = str(raw.get("username") or "").strip()[:200]
        raw_pw = raw.get("password")
        pw_enc: str | None = None
        if isinstance(raw_pw, str) and raw_pw != "":
            pw_enc = secret_store.encrypt(raw_pw) or ""
        clear_pw = bool(raw.get("clear_password"))

        raw_totp = str(raw.get("totp_secret") or "").strip()
        totp_enc: str | None = None
        if raw_totp:
            social_accounts.parse_totp_input(raw_totp)
            totp_enc = secret_store.encrypt(raw_totp) or ""
        clear_totp = bool(raw.get("clear_totp"))
        custom_url = str(raw.get("site_url") or "").strip()[:512]
        if custom_url and "://" not in custom_url:
            custom_url = f"https://{custom_url}"
        prepared.append((plat, uname, pw_enc, totp_enc, clear_pw, clear_totp, custom_url))

    if not prepared:
        return

    with db.session() as conn:
        _ensure_table(conn)
        rows = conn.execute(
            "SELECT * FROM vault_items WHERE profile_id = ? ORDER BY updated_at DESC",
            (profile_id,),
        ).fetchall()
        by_plat: dict[str, Any] = {}
        for r in rows:
            pk = str(r["platform"] or "").strip().lower()
            if pk and pk not in by_plat:
                by_plat[pk] = r

        for plat, uname, pw_enc, totp_enc, clear_pw, clear_totp, custom_url in prepared:
            meta = social_accounts.SOCIAL_PLATFORMS.get(plat) or {}
            label = meta.get("label") or plat
            site_url = custom_url or meta.get("url") or ""
            title = f"{profile_name} · {label}"[:120]
            existing = by_plat.get(plat)
            if existing is not None:
                next_pw = "" if clear_pw else (pw_enc if pw_enc is not None else (existing["password_enc"] or ""))
                next_totp = "" if clear_totp else (totp_enc if totp_enc is not None else (existing["totp_secret_enc"] or ""))
                next_url = custom_url if custom_url else (meta.get("url") or existing["site_url"] or "")
                conn.execute(
                    """
                    UPDATE vault_items
                       SET title = ?, platform = ?, site_url = ?, username = ?,
                           password_enc = ?, totp_secret_enc = ?, updated_at = ?
                     WHERE id = ?
                    """,
                    (title, plat, next_url, uname, next_pw, next_totp, now, existing["id"]),
                )
            else:
                if not (uname or pw_enc or totp_enc or custom_url):
                    continue
                item_id = f"vt_{uuid.uuid4().hex[:12]}"
                conn.execute(
                    """
                    INSERT INTO vault_items
                        (id, title, platform, site_url, username, password_enc, totp_secret_enc, profile_id, notes, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, '', ?, ?)
                    """,
                    (
                        item_id,
                        title,
                        plat,
                        site_url,
                        uname,
                        pw_enc or "",
                        totp_enc or "",
                        profile_id,
                        now,
                        now,
                    ),
                )


def profile_platform_accounts_summary(row: Any) -> dict[str, dict[str, Any]]:
    """Return `{platform_key: {platform, username, has_password, has_totp}}` for a profile row."""
    raw_sp = row["social_platform"] if "social_platform" in row.keys() else ""
    plats = social_accounts.parse_platforms(raw_sp)
    out: dict[str, dict[str, Any]] = {}
    with db.session() as conn:
        try:
            _ensure_table(conn)
            vrows = conn.execute(
                "SELECT platform, site_url, username, password_enc, totp_secret_enc FROM vault_items "
                "WHERE profile_id = ? ORDER BY updated_at DESC",
                (row["id"],),
            ).fetchall()
        except Exception:  # noqa: BLE001
            vrows = []

    for vr in vrows:
        try:
            vp_list = social_accounts.parse_platforms(vr["platform"] or "")
        except ValueError:
            vp_list = []
        if not vp_list:
            continue
        pk = vp_list[0]
        if pk not in out:
            out[pk] = {
                "platform": pk,
                "site_url": vr["site_url"] or "",
                "username": vr["username"] or "",
                "has_password": bool(vr["password_enc"]),
                "has_totp": bool(vr["totp_secret_enc"]),
            }

    row_user = (row["account_username"] or "") if "account_username" in row.keys() else ""
    row_has_pw = bool(row["account_password"]) if "account_password" in row.keys() else False
    row_has_totp = bool(row["totp_secret"]) if "totp_secret" in row.keys() else False

    if plats:
        primary = plats[0]
        if primary not in out:
            out[primary] = {
                "platform": primary,
                "username": row_user,
                "has_password": row_has_pw,
                "has_totp": row_has_totp,
            }
        else:
            if not out[primary]["username"] and row_user:
                out[primary]["username"] = row_user
            if not out[primary]["has_password"] and row_has_pw:
                out[primary]["has_password"] = True
            if not out[primary]["has_totp"] and row_has_totp:
                out[primary]["has_totp"] = True
        for pk in plats[1:]:
            if pk not in out:
                out[pk] = {
                    "platform": pk,
                    "username": "",
                    "has_password": False,
                    "has_totp": False,
                }
    return out


def resolve_profile_credentials_map(profile_id: str) -> tuple[tuple[str, str, str], dict[str, tuple[str, str, str]]]:
    """Return `(default_creds, {platform_key: (username, password, totp_secret)})` decrypted in memory."""
    default_creds = ("", "", "")
    plat_map: dict[str, tuple[str, str, str]] = {}
    with db.session() as conn:
        row = conn.execute(
            "SELECT social_platform, account_username, account_password, totp_secret FROM profiles WHERE id = ?",
            (profile_id,),
        ).fetchone()
        if row is None:
            return default_creds, plat_map
        u = str(row["account_username"] or "").strip()
        p = (secret_store.decrypt(row["account_password"]) or "") if row["account_password"] else ""
        t = (secret_store.decrypt(row["totp_secret"]) or "") if row["totp_secret"] else ""
        default_creds = (u, p, t)
        plats = social_accounts.parse_platforms(row["social_platform"] or "")
        if plats and (u or p or t):
            plat_map[plats[0]] = (u, p, t)
        try:
            _ensure_table(conn)
            vrows = conn.execute(
                "SELECT platform, username, password_enc, totp_secret_enc FROM vault_items "
                "WHERE profile_id = ? ORDER BY updated_at DESC",
                (profile_id,),
            ).fetchall()
        except Exception:  # noqa: BLE001
            vrows = []
        for vr in vrows:
            vu = str(vr["username"] or "").strip()
            vp = (secret_store.decrypt(vr["password_enc"]) or "") if vr["password_enc"] else ""
            vt = (secret_store.decrypt(vr["totp_secret_enc"]) or "") if vr["totp_secret_enc"] else ""
            if not (vu or vp or vt):
                continue
            if not any(default_creds):
                default_creds = (vu, vp, vt)
            try:
                vp_list = social_accounts.parse_platforms(vr["platform"] or "")
            except ValueError:
                vp_list = []
            if vp_list:
                pk = vp_list[0]
                if pk not in plat_map or vr["password_enc"] or vr["totp_secret_enc"]:
                    prev_u, prev_p, prev_t = plat_map.get(pk, ("", "", ""))
                    plat_map[pk] = (vu or prev_u, vp or prev_p, vt or prev_t)
    return default_creds, plat_map


def generate_password(length: int = 18) -> str:
    n = max(12, min(48, int(length or 18)))
    alphabet = string.ascii_letters + string.digits + "!@#$%^&*-_=+"
    while True:
        pw = "".join(secrets.choice(alphabet) for _ in range(n))
        if (
            any(c.islower() for c in pw)
            and any(c.isupper() for c in pw)
            and any(c.isdigit() for c in pw)
            and any(c in "!@#$%^&*-_=+" for c in pw)
        ):
            return pw

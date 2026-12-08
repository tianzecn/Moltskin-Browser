"""Social suite routes: TOTP, autofill, human paste, window arrange/sync, bookmarks & Cookie Robot warmup."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException

from ..core import (
    bookmarks_warmup,
    cdp,
    config,
    db,
    jobs,
    launcher,
    social_accounts,
    team_access,
    vault as secret_vault,
    window_manager,
)
from ..core.secret_store import decrypt
from .common import new_id

router = APIRouter()


def _running_chromium_dir(profile_id: str) -> Path:
    from ..core import main as _main

    return _main._running_chromium_dir(profile_id)


def _raise_cdp_error(exc: cdp.CDPError):
    from ..core import main as _main

    _main._raise_cdp_error(exc)


def _resolve_running_dir_if_alive(profile_id: str) -> Path | None:
    try:
        return _running_chromium_dir(profile_id)
    except HTTPException:
        return None


def _collect_running_targets(requested_ids: list[str] | None = None) -> list[tuple[str, Path]]:
    launcher.reap_stale()
    with db.session() as conn:
        if requested_ids:
            placeholders = ",".join("?" for _ in requested_ids)
            rows = conn.execute(
                f"SELECT id, user_data_dir, headless FROM profiles WHERE id IN ({placeholders}) AND status='running'",
                requested_ids,
            ).fetchall()
            by_id = {r["id"]: r for r in rows}
            ordered = [by_id[pid] for pid in requested_ids if pid in by_id]
        else:
            ordered = conn.execute(
                "SELECT id, user_data_dir, headless FROM profiles WHERE status='running' AND headless=0 ORDER BY last_opened_at ASC"
            ).fetchall()
    targets: list[tuple[str, Path]] = []
    for r in ordered:
        try:
            targets.append((r["id"], config.stored_profile_directory(r["id"], r["user_data_dir"])))
        except Exception:  # noqa: BLE001
            continue
    return targets


def _execute_profile_warmup(
    profile_id: str,
    urls: list[str],
    *,
    dwell_seconds: float = 2.0,
    scroll_rounds: int = 2,
) -> dict[str, Any]:
    from ..core import main as _main

    row = _main.get_profile_row(profile_id)
    already_running = _resolve_running_dir_if_alive(profile_id) is not None
    launched_temp = False
    orig_headless = int(row["headless"])
    try:
        if not already_running:
            if not orig_headless:
                with db.session() as conn:
                    conn.execute("UPDATE profiles SET headless=1 WHERE id=?", (profile_id,))
            launcher.launch(profile_id)
            launched_temp = True
        directory = _running_chromium_dir(profile_id)
        report = bookmarks_warmup.run_cookie_robot_on_directory(
            directory,
            urls,
            dwell_seconds=dwell_seconds,
            scroll_rounds=scroll_rounds,
        )
    finally:
        if launched_temp:
            try:
                launcher.stop_profile(profile_id)
            except Exception:  # noqa: BLE001
                pass
            if not orig_headless:
                with db.session() as conn:
                    conn.execute("UPDATE profiles SET headless=0 WHERE id=?", (profile_id,))

    warmed_at = db.now()
    with db.session() as conn:
        conn.execute(
            "UPDATE profiles SET cookie_robot_warmed_at=?, updated_at=? WHERE id=?",
            (warmed_at, warmed_at, profile_id),
        )
    db.log("profile.warmup", profile_id, {"visited": report["visited_total"], "ok": report["succeeded"]})
    return {"profile_id": profile_id, "warmed_at": warmed_at, **report}


@router.get("/api/v1/social/platforms")
def list_social_platforms():
    return {
        "data": {
            "platforms": list(social_accounts.SOCIAL_PLATFORMS.values()),
            "warmup_presets": bookmarks_warmup.WARMUP_PRESETS,
        }
    }


@router.post("/api/v1/totp/generate")
def preview_totp_code(payload: dict[str, Any]):
    secret = str(payload.get("secret") or "")
    try:
        return {"data": social_accounts.generate_totp(secret)}
    except social_accounts.TOTPError as exc:
        raise HTTPException(422, detail={"code": "INVALID_TOTP_SECRET", "message": str(exc)}) from exc


@router.get("/api/v1/profiles/{profile_id}/totp")
def get_profile_totp(profile_id: str, platform: str = ""):
    from ..core import main as _main

    row = _main.get_profile_row(profile_id)
    (_, _, default_totp), plat_map = secret_vault.resolve_profile_credentials_map(profile_id)
    raw_secret = ""
    if platform:
        try:
            plist = social_accounts.parse_platforms(platform)
        except ValueError:
            plist = []
        if plist and plist[0] in plat_map:
            raw_secret = plat_map[plist[0]][2]
    if not raw_secret:
        raw_secret = default_totp or next((t for (_, _, t) in plat_map.values() if t), "")
    if not raw_secret and row["totp_secret"]:
        try:
            raw_secret = decrypt(row["totp_secret"]) or ""
        except ValueError:
            raw_secret = ""
    if not raw_secret:
        raise HTTPException(404, detail={"code": "NO_TOTP_SECRET", "message": "该平台尚未配置 2FA 密钥"})
    try:
        return {"data": social_accounts.generate_totp(raw_secret)}
    except (ValueError, social_accounts.TOTPError) as exc:
        raise HTTPException(422, detail={"code": "INVALID_TOTP_SECRET", "message": str(exc)}) from exc


@router.get("/api/v1/profiles/{profile_id}/credentials")
def get_profile_credentials(profile_id: str):
    from ..core import main as _main

    row = _main.get_profile_row(profile_id)
    team_access.require_credentials_visible(profile_id)
    try:
        password = decrypt(row["account_password"]) or "" if row["account_password"] else ""
    except ValueError:
        password = ""
    return {
        "data": {
            "profile_id": profile_id,
            "social_platform": row["social_platform"] or "",
            "account_username": row["account_username"] or "",
            "account_password": password,
            "has_totp": bool(row["totp_secret"]),
        }
    }


@router.post("/api/v1/profiles/{profile_id}/autofill")
def autofill_profile_login(profile_id: str, payload: dict[str, Any] | None = None):
    from ..core import main as _main

    _main.get_profile_row(profile_id)
    directory = _running_chromium_dir(profile_id)
    body = payload or {}
    (username, password, totp_secret), plat_map = secret_vault.resolve_profile_credentials_map(profile_id)
    req_plat = str(body.get("platform") or "").strip().lower()
    if not req_plat and plat_map:
        try:
            with cdp.CDPBrowserSession(str(directory), timeout=3.0) as session:
                _, active_t = session.attach_page(str(body.get("target_id") or ""))
                req_plat = social_accounts.match_platform_for_url(str(active_t.get("url") or ""))
        except Exception:  # noqa: BLE001
            req_plat = ""
    if req_plat and req_plat in plat_map:
        username, password, totp_secret = plat_map[req_plat]
    if not (username or password or totp_secret):
        raise HTTPException(422, detail={"code": "NO_CREDENTIALS", "message": "该环境尚未保存账号、密码或 2FA 密钥"})
    try:
        res = social_accounts.autofill_credentials(
            str(directory),
            username=username,
            password=password,
            totp_secret=totp_secret,
            target_id=str(body.get("target_id") or ""),
            submit=bool(body.get("submit", False)),
            speed=float(body.get("speed") or 1.15),
        )
    except cdp.CDPError as exc:
        _raise_cdp_error(exc)
    db.log("profile.autofill", profile_id, {"filled": res["filled_fields"]})
    return {"data": res}


@router.post("/api/v1/profiles/{profile_id}/paste-human")
def paste_human_profile(profile_id: str, payload: dict[str, Any]):
    directory = _running_chromium_dir(profile_id)
    try:
        res = social_accounts.paste_as_human_typing(
            str(directory),
            str(payload.get("text") or ""),
            selector=str(payload.get("selector") or ""),
            clear=bool(payload.get("clear", False)),
            submit=bool(payload.get("submit", False)),
            target_id=str(payload.get("target_id") or ""),
            speed=float(payload.get("speed") or 1.2),
        )
    except cdp.CDPError as exc:
        _raise_cdp_error(exc)
    return {"data": res}


@router.post("/api/v1/windows/arrange")
def arrange_windows_endpoint(payload: dict[str, Any] | None = None):
    body = payload or {}
    raw_ids = body.get("profile_ids")
    targets = _collect_running_targets(list(raw_ids) if isinstance(raw_ids, list) and raw_ids else None)
    if not targets:
        raise HTTPException(409, detail={"code": "NO_RUNNING_WINDOWS", "message": "当前没有正在运行的桌面浏览器窗口可排列"})
    arranged = window_manager.arrange_browser_windows(
        targets,
        layout=str(body.get("layout") or "grid"),
        screen_x=int(body.get("screen_x") or 0),
        screen_y=int(body.get("screen_y") if body.get("screen_y") is not None else 28),
        screen_width=int(body.get("screen_width") or 1728),
        screen_height=int(body.get("screen_height") or 1040),
        gap=int(body.get("gap") if body.get("gap") is not None else 8),
        columns=int(body.get("columns") or 0),
    )
    ok_count = sum(1 for item in arranged if item.get("ok"))
    db.log("windows.arrange", None, {"count": ok_count, "layout": body.get("layout") or "grid"})
    return {"data": {"count": ok_count, "items": arranged}}


@router.get("/api/v1/synchronizer/status")
def synchronizer_status():
    return {"data": window_manager.synchronizer.status()}


@router.post("/api/v1/synchronizer/start")
def synchronizer_start(payload: dict[str, Any]):
    master_id = str(payload.get("master_profile_id") or "")
    follower_ids = [str(x) for x in (payload.get("follower_profile_ids") or []) if x]
    if _resolve_running_dir_if_alive(master_id) is None:
        raise HTTPException(409, detail={"code": "MASTER_NOT_RUNNING", "message": "主控窗口尚未运行，请先打开主控窗口"})
    valid_followers = [fid for fid in follower_ids if _resolve_running_dir_if_alive(fid) is not None]
    if not valid_followers:
        raise HTTPException(409, detail={"code": "NO_RUNNING_FOLLOWERS", "message": "请至少选择 1 个正在运行的被控窗口"})
    try:
        state_obj = window_manager.synchronizer.start(
            master_id,
            valid_followers,
            _resolve_running_dir_if_alive,
            sync_url=bool(payload.get("sync_url", True)),
            sync_clicks=bool(payload.get("sync_clicks", True)),
            sync_scroll=bool(payload.get("sync_scroll", True)),
            sync_keyboard=bool(payload.get("sync_keyboard", True)),
        )
    except ValueError as exc:
        raise HTTPException(422, detail={"code": "INVALID_SYNC_CONFIG", "message": str(exc)}) from exc

    arrange_layout = str(payload.get("arrange_layout") or "")
    if arrange_layout in ("grid", "horizontal", "cascade"):
        targets = _collect_running_targets([master_id, *valid_followers])
        window_manager.arrange_browser_windows(targets, layout=arrange_layout)
    db.log("synchronizer.start", master_id, {"followers": len(valid_followers)})
    return {"data": state_obj}


@router.post("/api/v1/synchronizer/stop")
def synchronizer_stop():
    state_obj = window_manager.synchronizer.stop()
    db.log("synchronizer.stop", None, {})
    return {"data": state_obj}


@router.post("/api/v1/synchronizer/broadcast")
def synchronizer_broadcast(payload: dict[str, Any]):
    ids = [str(x) for x in (payload.get("profile_ids") or []) if x]
    targets = _collect_running_targets(ids or None)
    if not targets:
        raise HTTPException(409, detail={"code": "NO_RUNNING_WINDOWS", "message": "没有正在运行的目标窗口"})
    action = str(payload.get("action") or "navigate")
    results = window_manager.broadcast_action(
        targets,
        action=action,
        url=str(payload.get("url") or ""),
        text=str(payload.get("text") or ""),
        texts_per_window=[str(s) for s in (payload.get("texts_per_window") or []) if str(s).strip()],
        selector=str(payload.get("selector") or ""),
        delta_y=float(payload.get("delta_y") if payload.get("delta_y") is not None else 500.0),
        clear=bool(payload.get("clear", False)),
        submit=bool(payload.get("submit", False)),
        speed=float(payload.get("speed") or 1.3),
    )
    ok_count = sum(1 for r in results if r.get("ok"))
    db.log("synchronizer.broadcast", None, {"action": action, "ok": ok_count, "total": len(results)})
    return {"data": {"ok": ok_count, "failed": len(results) - ok_count, "results": results}}


@router.get("/api/v1/bookmarks")
def list_bookmarks(group_id: str = ""):
    with db.session() as conn:
        if group_id:
            rows = conn.execute(
                "SELECT b.*, g.name AS group_name FROM bookmarks b LEFT JOIN groups g ON g.id=b.group_id "
                "WHERE b.group_id IS NULL OR b.group_id=? ORDER BY b.sort_order, b.created_at",
                (group_id,),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT b.*, g.name AS group_name FROM bookmarks b LEFT JOIN groups g ON g.id=b.group_id "
                "ORDER BY b.sort_order, b.created_at"
            ).fetchall()
    return {"data": [dict(r) for r in rows]}


@router.post("/api/v1/bookmarks", status_code=201)
def create_bookmark(payload: dict[str, Any]):
    title = str(payload.get("title") or "").strip()[:80]
    raw_url = str(payload.get("url") or "").strip()
    folder = str(payload.get("folder") or "").strip()[:50]
    group_id = str(payload.get("group_id") or "").strip() or None
    if not title:
        raise HTTPException(422, detail={"code": "INVALID_BOOKMARK", "message": "请填写书签名称"})
    try:
        url = bookmarks_warmup.validate_bookmark_url(raw_url)
    except ValueError as exc:
        raise HTTPException(422, detail={"code": "INVALID_BOOKMARK", "message": str(exc)}) from exc
    bm_id = new_id("bm")
    ts = db.now()
    with db.session() as conn:
        if group_id and not conn.execute("SELECT 1 FROM groups WHERE id=?", (group_id,)).fetchone():
            raise HTTPException(404, detail={"code": "GROUP_NOT_FOUND", "message": "所选分组不存在"})
        order_val = conn.execute("SELECT COALESCE(MAX(sort_order), 0) + 1 FROM bookmarks").fetchone()[0]
        conn.execute(
            "INSERT INTO bookmarks(id, title, url, folder, group_id, sort_order, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (bm_id, title, url, folder, group_id, order_val, ts),
        )
    db.log("bookmark.create", bm_id, {"title": title, "url": url})
    return {"data": {"id": bm_id, "title": title, "url": url, "folder": folder, "group_id": group_id, "created_at": ts}}


@router.post("/api/v1/bookmarks/bulk")
def bulk_import_bookmarks(payload: dict[str, Any]):
    raw_text = str(payload.get("text") or "")
    folder = str(payload.get("folder") or "").strip()[:50]
    group_id = str(payload.get("group_id") or "").strip() or None
    parsed = bookmarks_warmup.parse_bookmarks_import(raw_text)
    if not parsed:
        raise HTTPException(422, detail={"code": "EMPTY_BOOKMARKS", "message": "未识别到有效书签，支持 HTML 书签文件或「名称 | https://...」格式"})
    ts = db.now()
    created: list[dict[str, Any]] = []
    with db.session() as conn:
        order_val = conn.execute("SELECT COALESCE(MAX(sort_order), 0) FROM bookmarks").fetchone()[0]
        for item in parsed:
            order_val += 1
            bm_id = new_id("bm")
            conn.execute(
                "INSERT INTO bookmarks(id, title, url, folder, group_id, sort_order, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (bm_id, item["title"], item["url"], folder, group_id, order_val, ts),
            )
            created.append({"id": bm_id, "title": item["title"], "url": item["url"]})
    db.log("bookmark.bulk_import", None, {"count": len(created)})
    return {"data": {"created": len(created), "items": created}}


@router.delete("/api/v1/bookmarks/{bookmark_id}")
def delete_bookmark(bookmark_id: str):
    with db.session() as conn:
        conn.execute("DELETE FROM bookmarks WHERE id=?", (bookmark_id,))
    db.log("bookmark.delete", bookmark_id, {})
    return {"data": {"id": bookmark_id, "deleted": True}}


@router.post("/api/v1/profiles/{profile_id}/warmup")
def warmup_single_profile(profile_id: str, payload: dict[str, Any] | None = None):
    from ..core import main as _main

    body = payload or {}
    preset_key = str(body.get("preset") or "social_global")
    raw_urls = body.get("urls")
    urls = [str(u).strip() for u in raw_urls if str(u).strip()] if isinstance(raw_urls, list) and raw_urls else list(
        bookmarks_warmup.WARMUP_PRESETS.get(preset_key, bookmarks_warmup.WARMUP_PRESETS["social_global"])
    )
    try:
        for u in urls:
            bookmarks_warmup.validate_bookmark_url(u)
    except ValueError as exc:
        raise HTTPException(422, detail={"code": "INVALID_WARMUP_URL", "message": str(exc)}) from exc
    try:
        result = _execute_profile_warmup(
            profile_id,
            urls,
            dwell_seconds=float(body.get("dwell_seconds") or 2.0),
            scroll_rounds=int(body.get("scroll_rounds") or 2),
        )
    except launcher.LaunchError as exc:
        _main.raise_launch_error(exc)
    return {"data": result}


@router.post("/api/v1/warmup/batch")
def warmup_batch_profiles(payload: dict[str, Any]):
    ids = [str(x) for x in (payload.get("ids") or []) if x]
    if not ids:
        raise HTTPException(422, detail={"code": "EMPTY_IDS", "message": "请至少选择 1 个环境"})
    preset_key = str(payload.get("preset") or "social_global")
    raw_urls = payload.get("urls")
    urls = [str(u).strip() for u in raw_urls if str(u).strip()] if isinstance(raw_urls, list) and raw_urls else list(
        bookmarks_warmup.WARMUP_PRESETS.get(preset_key, bookmarks_warmup.WARMUP_PRESETS["social_global"])
    )
    try:
        for u in urls:
            bookmarks_warmup.validate_bookmark_url(u)
    except ValueError as exc:
        raise HTTPException(422, detail={"code": "INVALID_WARMUP_URL", "message": str(exc)}) from exc
    dwell = float(payload.get("dwell_seconds") or 2.0)
    rounds = int(payload.get("scroll_rounds") or 2)

    with db.session() as conn:
        rows = conn.execute(
            f"SELECT id, name FROM profiles WHERE id IN ({','.join('?' for _ in ids)})", ids
        ).fetchall()
        names = {r["id"]: r["name"] for r in rows}
    items = [{"id": pid, "name": names.get(pid, pid)} for pid in ids]
    workers = max(1, min(4, int(db.get_setting("batch_concurrency", 3))))
    job = jobs.create(
        "warmup",
        items,
        lambda pid: _execute_profile_warmup(pid, urls, dwell_seconds=dwell, scroll_rounds=rounds),
        workers=workers,
    )
    return {"data": job}

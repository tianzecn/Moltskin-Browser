"""Tool execution dispatch, confirmation gates, draft overrides & scrape window helpers."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import re
import time
from typing import TYPE_CHECKING, Any
from urllib.parse import urlparse
import uuid

from . import (
    bookmarks_warmup,
    cdp,
    config,
    db,
    geoip,
    launcher,
    live_view,
    proxy_checker,
    proxy_parser,
    social_accounts,
    window_manager,
)
from .agent_memory import (
    _ordered_profiles_with_seq,
    _profile_brief,
    _strip_dir,
    get_window_memory,
    upsert_window_memory,
)
from .agent_providers import AgentError, get_agent_config
from .agent_tools_schema import _MAX_SNAPSHOT_WINDOWS, READ_ONLY_TOOLS
from .secret_store import decrypt, encrypt

if TYPE_CHECKING:
    from .agent import AgentSession

def _hook(name: str, fallback: Any) -> Any:
    import sys

    mod = sys.modules.get("moltskin.services.core.agent")
    if mod is not None:
        val = getattr(mod, name, None)
        if val is not None:
            return val
    return fallback


def _extract_target_profile_ids(tool_name: str, args: dict[str, Any]) -> list[str]:
    pids: list[str] = []
    single = str(args.get("profile_id") or "").strip()
    if single:
        pids.append(single)
    for key in ("profile_ids", "candidate_profile_ids"):
        raw = args.get(key)
        if isinstance(raw, list):
            for x in raw:
                sx = str(x or "").strip()
                if sx and sx not in pids:
                    pids.append(sx)
    if tool_name == "batch_dispatch_windows" and isinstance(args.get("tasks"), list):
        for task in args["tasks"]:
            if isinstance(task, dict):
                sx = str(task.get("profile_id") or "").strip()
                if sx and sx not in pids:
                    pids.append(sx)
    return list(dict.fromkeys(pids))

_PUBLISH_HINT_RE = re.compile(
    r"(post|tweet|publish|submit|reply|send|share|confirm|delete|remove|发布|发帖|推文|发送|提交|确认发布|删除)",
    re.IGNORECASE,
)



def _running_profile_dir(profile_id: str) -> Path:
    launcher.reap_stale()
    with db.session() as conn:
        row = conn.execute(
            "SELECT id, name, status, user_data_dir FROM profiles WHERE id=?", (profile_id,)
        ).fetchone()
    if row is None:
        raise AgentError(f"窗口环境不存在：{profile_id}")
    if row["status"] != "running":
        raise AgentError(f"窗口「{row['name']}」尚未运行，请先打开窗口")
    return config.stored_profile_directory(row["id"], row["user_data_dir"])


def _capture_preview_jpeg(profile_id: str, *, target_id: str = "") -> str | None:
    try:
        pdir = _hook("_running_profile_dir", _running_profile_dir)(profile_id)
        shot = cdp.screenshot(pdir, target_id=target_id, image_format="jpeg", timeout=1.8)
        b64 = shot.get("data_base64")
        if b64:
            return f"data:image/jpeg;base64,{b64}"
    except Exception:  # noqa: BLE001
        return None
    return None


def _is_high_impact_or_publish(tool_name: str, args: dict[str, Any]) -> bool:
    if tool_name in ("assign_profile_proxy", "stop_profile"):
        return True
    if tool_name == "autofill_login" and bool(args.get("submit")):
        return True
    if tool_name == "press_key" and (
        bool(args.get("is_submit")) or str(args.get("key") or "").lower() == "enter"
    ):
        return True
    if tool_name == "click_element":
        if str(args.get("purpose") or "") == "publish_or_submit":
            return True
        sel = str(args.get("selector") or "")
        if _PUBLISH_HINT_RE.search(sel):
            return True
    if tool_name == "run_browser_steps" and isinstance(args.get("steps"), list):
        for st in args["steps"]:
            if not isinstance(st, dict):
                continue
            act = str(st.get("action") or "").lower()
            if str(st.get("purpose") or "") == "publish_or_submit":
                return True
            if act == "fill" and bool(st.get("submit")):
                return True
            if act == "press" and str(st.get("key") or "").lower() == "enter":
                return True
            if act == "click":
                tgt = str(st.get("target") or st.get("selector") or "")
                if tgt and _PUBLISH_HINT_RE.search(tgt):
                    return True
    if tool_name == "batch_dispatch_windows" and isinstance(args.get("tasks"), list):
        for t in args["tasks"]:
            if not isinstance(t, dict):
                continue
            if str(t.get("purpose") or "") == "publish_or_submit":
                return True
            csel = str(t.get("click_selector") or "")
            if csel and _PUBLISH_HINT_RE.search(csel):
                return True
    return False


def _summarize_gate_chip(tool_name: str, args: dict[str, Any]) -> str:
    if tool_name == "click_element":
        sel = str(args.get("selector") or "").strip()
        short_sel = sel[:22] + ("…" if len(sel) > 22 else "")
        if _is_high_impact_or_publish(tool_name, args):
            return f"点击发布 · {short_sel}" if short_sel else "点击发布提交"
        return f"拟人点击 · {short_sel}" if short_sel else "拟人点击元素"
    if tool_name == "type_text_human":
        txt = str(args.get("text") or "").strip()
        return f"拟人输入 ({len(txt)} 字)"
    if tool_name == "navigate_page":
        u = str(args.get("url") or "").strip()
        host = re.sub(r"^https?://", "", u).split("/")[0][:24]
        return f"访问 {host}" if host else "打开网页"
    if tool_name == "launch_profile":
        return "后台启动窗口"
    if tool_name == "batch_launch_profiles":
        return "批量后台启动"
    if tool_name == "batch_dispatch_windows":
        return "多窗口并发编排"
    if tool_name == "press_key":
        return f"按键 · {args.get('key') or 'Enter'}"
    if tool_name == "scroll_page":
        dy = int(float(args.get("delta_y") or 520))
        return f"{'向下' if dy >= 0 else '向上'}滚动 {abs(dy)}px"
    if tool_name == "autofill_login":
        return "拟人填入账密 / 2FA"
    if tool_name == "assign_profile_proxy":
        return "变更窗口代理"
    if tool_name == "stop_profile":
        return "关闭窗口环境"
    if tool_name == "warmup_profile":
        return "Cookie 预热养号"
    return tool_name


def describe_tool_call(tool_name: str, args: dict[str, Any]) -> tuple[str, str, dict[str, Any] | None]:
    """Return `(step_title, step_detail, primary_profile_brief)`."""
    pids = _extract_target_profile_ids(tool_name, args)
    prof = _hook("_profile_brief", _profile_brief)(pids[0]) if pids else None
    p_tag = f"#{prof['seq']} {prof['name']}" if prof else (pids[0] if pids else "")

    if tool_name == "list_profiles":
        q = args.get("query") or args.get("platform") or "全部"
        return ("检索浏览器环境列表", f"筛选条件：{q}", None)
    if tool_name == "ask_account_choice":
        return ("请求用户选择目标账号窗口", str(args.get("question") or ""), prof)
    if tool_name == "load_skill":
        return ("加载技能手册", str(args.get("name") or ""), None)
    if tool_name == "search_scrape_endpoints":
        bits = [str(args.get(k)) for k in ("platform", "category", "query") if args.get(k)]
        return ("检索采集接口", " · ".join(bits) or "全部", None)
    if tool_name == "run_scrape":
        return (f"运行采集 · {args.get('platform', '')}/{args.get('action', '')}", str(args.get("query") or "")[:72], None)
    if tool_name == "export_data_table":
        rows = args.get("rows") if isinstance(args.get("rows"), list) else []
        return (f"生成数据表 · {args.get('title', '数据导出')}", f"共 {len(rows)} 条 · 支持 Excel / CSV / JSON / MD", None)
    if tool_name == "create_profile":
        return (f"新建独立指纹窗口 · {args.get('name', '新窗口')}", f"模块：{args.get('module') or 'scraper'}", None)
    if tool_name == "read_window_memory":
        return (f"读取窗口独立记忆 · {p_tag}", "", prof)
    if tool_name == "save_window_memory":
        detail = args.get("persona") or f"{args.get('key', '')}: {args.get('value', '')}"
        return (f"写入窗口独立记忆 · {p_tag}", str(detail)[:72], prof)
    if tool_name == "launch_profile":
        return (f"启动浏览器窗口 · {p_tag}", prof["account_username"] if prof else "", prof)
    if tool_name == "batch_launch_profiles":
        names = []
        for pid in pids[:6]:
            b = _hook("_profile_brief", _profile_brief)(pid)
            names.append(f"#{b['seq']} {b['name']}" if b else pid)
        has_tile = str(args.get("arrange_layout") or "none") in ("grid", "horizontal", "cascade")
        verb = f"批量启动并排列 {len(pids)} 个浏览器窗口" if has_tile else f"批量启动 {len(pids)} 个浏览器窗口"
        return (verb, "、".join(names), prof)
    if tool_name == "batch_dispatch_windows":
        tasks = args.get("tasks") or []
        return (f"多窗口并发编排执行（{len(tasks)} 个窗口）", "并发跳转 / 自动填表 / 逐窗口差异化拟人输入", prof)
    if tool_name == "compare_windows_snapshots":
        return (f"多窗口并发巡检页面状态（{len(pids)} 个窗口）", f"按窗口读取页面和截图，每批最多 {_MAX_SNAPSHOT_WINDOWS} 个窗口", prof)
    if tool_name == "stop_profile":
        return (f"关闭浏览器窗口 · {p_tag}", "", prof)
    if tool_name == "arrange_windows":
        return ("排列桌面浏览器窗口", f"布局：{args.get('layout') or 'grid'}", None)
    if tool_name == "navigate_page":
        return (f"打开网页 · {p_tag}", str(args.get("url") or ""), prof)
    if tool_name == "snapshot_page":
        return (f"无痕读取页面结构 · {p_tag}", "Page.createIsolatedWorld", prof)
    if tool_name == "screenshot_page":
        return (f"捕获窗口实时画面 · {p_tag}", "", prof)
    if tool_name == "wait_for_page":
        cond = args.get("selector") or args.get("text") or "页面就绪"
        return (f"等待页面元素 · {p_tag}", str(cond), prof)
    if tool_name == "autofill_login":
        return (f"拟人填入托管账密/2FA · {p_tag}", prof["account_username"] if prof else "", prof)
    if tool_name == "get_profile_totp":
        return (f"生成 6 位 2FA 动态码 · {p_tag}", "", prof)
    if tool_name == "type_text_human":
        preview = str(args.get("text") or "")
        short = preview[:48] + ("…" if len(preview) > 48 else "")
        return (f"仿真真人逐字输入 · {p_tag}", f"「{short}」", prof)
    if tool_name == "click_element":
        is_pub = _is_high_impact_or_publish(tool_name, args)
        prefix = "点击发布/提交按钮" if is_pub else "拟人轨迹点击元素"
        return (f"{prefix} · {p_tag}", str(args.get("selector") or ""), prof)
    if tool_name == "scroll_page":
        dy = float(args.get("delta_y") or 520)
        return (f"惯性滚轮浏览页面 · {p_tag}", f"{'向下' if dy >= 0 else '向上'} {abs(int(dy))}px", prof)
    if tool_name == "press_key":
        return (f"按下键盘按键 · {p_tag}", str(args.get("key") or ""), prof)
    if tool_name == "assign_profile_proxy":
        return (f"修改窗口代理设置 · {p_tag}", str(args.get("mode") or ""), prof)
    if tool_name == "warmup_profile":
        return (f"运行 Cookie Robot 养号 · {p_tag}", str(args.get("preset") or "social_global"), prof)
    if tool_name == "run_browser_steps":
        steps = args.get("steps") if isinstance(args.get("steps"), list) else []
        acts = " → ".join(str(s.get("action") or "") for s in steps[:4] if isinstance(s, dict))
        suffix = f" 等 {len(steps)} 步" if len(steps) > 4 else f"（{len(steps)} 步）"
        return (f"批量执行网页动作 · {p_tag}", f"{acts}{suffix}", prof)
    return (tool_name, json.dumps(args, ensure_ascii=False)[:80], prof)


def _needs_confirmation(
    mode: str,
    tool_name: str,
    args: dict[str, Any],
    approved_profiles_in_turn: set[str],
) -> str | None:
    """Return `'picker'`, `'publish'`, or `'account'` if interactive confirmation is required."""
    if tool_name == "ask_account_choice":
        return "picker"
    if tool_name in READ_ONLY_TOOLS or mode == "auto":
        return None
    high_impact = _is_high_impact_or_publish(tool_name, args)
    if mode == "confirm_publish":
        return "publish" if high_impact else None
    if high_impact:
        return "publish"
    pids = _extract_target_profile_ids(tool_name, args)
    if pids and all(pid in approved_profiles_in_turn for pid in pids):
        return None
    return "account"


def _extract_editable_drafts(remaining_calls: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Extract editable draft text fields from pending `type_text_human` or `batch_dispatch_windows` calls."""
    drafts: list[dict[str, Any]] = []
    for tc in remaining_calls:
        call_id = str(tc.get("id") or "")
        fn = tc.get("function") or {}
        t_name = str(fn.get("name") or "")
        try:
            args = json.loads(fn.get("arguments") or "{}")
        except Exception:  # noqa: BLE001
            continue
        if t_name == "type_text_human" and str(args.get("text") or "").strip():
            prof = _strip_dir(_hook("_profile_brief", _profile_brief)(str(args.get("profile_id") or "")))
            drafts.append(
                {
                    "key": call_id,
                    "profile": prof,
                    "text": str(args.get("text") or ""),
                }
            )
        elif t_name == "batch_dispatch_windows" and isinstance(args.get("tasks"), list):
            for t_idx, task in enumerate(args["tasks"]):
                if isinstance(task, dict) and str(task.get("text") or "").strip():
                    prof = _strip_dir(_hook("_profile_brief", _profile_brief)(str(task.get("profile_id") or "")))
                    drafts.append(
                        {
                            "key": f"{call_id}:{t_idx}",
                            "profile": prof,
                            "text": str(task.get("text") or ""),
                        }
                    )
    return drafts


def _apply_draft_overrides(remaining_calls: list[dict[str, Any]], overrides: dict[str, str]) -> None:
    if not overrides:
        return
    for tc in remaining_calls:
        call_id = str(tc.get("id") or "")
        fn = tc.get("function") or {}
        t_name = str(fn.get("name") or "")
        try:
            args = json.loads(fn.get("arguments") or "{}")
        except Exception:  # noqa: BLE001
            continue
        changed = False
        if t_name == "type_text_human" and call_id in overrides:
            args["text"] = str(overrides[call_id])
            changed = True
        elif t_name == "batch_dispatch_windows" and isinstance(args.get("tasks"), list):
            for t_idx, task in enumerate(args["tasks"]):
                key = f"{call_id}:{t_idx}"
                if isinstance(task, dict) and key in overrides:
                    task["text"] = str(overrides[key])
                    changed = True
        if changed:
            fn["arguments"] = json.dumps(args, ensure_ascii=False)


# ---------------------------------------------------------------------------
# Tool Execution (Single & Multi-Window + Memory Persistence + Card Payloads)
# ---------------------------------------------------------------------------


def _tool_search_scrape_endpoints(args: dict[str, Any]) -> dict[str, Any]:
    from ... import site_cli
    from . import scraper_ops

    plat = site_cli.resolve_platform(str(args.get("platform") or "")) if args.get("platform") else ""
    cat = str(args.get("category") or "").strip().lower()
    terms = [t for t in str(args.get("query") or "").lower().split() if t]
    limit = max(1, min(15, int(args.get("limit") or 10)))

    directory = scraper_ops.get_site_cli_directory()
    cat_labels = {c["key"]: c["label"] for c in directory.get("categories", [])}
    matched: list[dict[str, Any]] = []
    for site in directory.get("sites", []):
        if plat and site["platform"] != plat:
            continue
        for ep in site.get("actions_meta", []):
            if cat and cat not in (ep["category"], str(ep.get("category_label", "")).lower()):
                continue
            hay = " ".join(
                [site["platform"], site["label"], ep["key"], ep["title"], ep["description"], ep["category_label"], " ".join(ep.get("fields") or [])]
            ).lower()
            if terms and not all(t in hay for t in terms):
                continue
            matched.append(
                {
                    "platform": site["platform"],
                    "action": ep["key"],
                    "title": ep["title"],
                    "category": ep["category"],
                    "login": ep["login"],
                    "route": ep["route"],
                    "needs_query": ep["requires_query"],
                    "accepts_query": ep["accepts_query"],
                    "query_hint": ep["placeholder"],
                }
            )
    shown = matched[:limit]
    return {
        "result": {
            "total_matched": len(matched),
            "shown": len(shown),
            "endpoints": shown,
            "categories": cat_labels,
            "tip": "total_matched 大于 shown 时，请加平台/类型/关键词继续缩小范围。",
        },
        "summary": f"匹配 {len(matched)} 个采集接口，返回 {len(shown)} 个",
        "preview_image": None,
        "window_frames": [],
        "card": None,
    }


SETTING_SCRAPE_WINDOW = "agent_scrape_window"
DEFAULT_SCRAPE_WINDOW_NAME = "数据采集"


def _scrape_window_all() -> list[dict[str, Any]]:
    """Every window that could ever be used for collection (store-guarded ones excluded) with its policy."""
    from . import scraper_ops

    return [
        {"name": c["name"], "id": c["id"], "running": c["running"], "ops_account": c["ops_account"], "policy": c["policy"]}
        for c in scraper_ops.get_collect_window()["candidates"]
    ]


def _scrape_window_candidates() -> list[dict[str, Any]]:
    """Windows the user may pick in the card: everything except those set to「拒绝作为采集窗口」."""
    return [c for c in _scrape_window_all() if c["policy"] != "deny"]


def _find_scrape_window(ref: str) -> dict[str, Any] | None:
    needle = (ref or "").strip().lower()
    if not needle:
        return None
    for c in _scrape_window_all():
        if needle in (str(c["name"]).lower(), str(c["id"]).lower()):
            return c
    return None


def _scrape_allowed_window() -> dict[str, Any] | None:
    """The window set to「允许完全使用」(last used one if several): used silently, no card."""
    from . import scraper_ops

    sel = scraper_ops.get_collect_window().get("selected")
    return {"name": sel["name"], "id": sel["id"], "ops_account": sel["ops_account"]} if sel else None


def _scrape_gate_cards() -> tuple[list[dict[str, Any]], str]:
    """Candidate windows for the pre-scrape picker card plus the preselected id."""
    cands = _scrape_window_candidates()
    last = _find_scrape_window(str(db.get_setting(SETTING_SCRAPE_WINDOW, "") or ""))
    shared = next((c for c in cands if c["name"] == DEFAULT_SCRAPE_WINDOW_NAME), None)
    cards: list[dict[str, Any]] = []
    if not any(c["name"] == DEFAULT_SCRAPE_WINDOW_NAME for c in _scrape_window_all()):  # never offer to re-create a denied window
        cards.append(
            {
                "id": "__new__", "seq": "+", "name": f"新建「{DEFAULT_SCRAPE_WINDOW_NAME}」窗口", "status": "new",
                "social_platform": "", "account_username": "", "proxy": "", "virtual": True,
            }
        )
    plain = [c for c in cands if not c["ops_account"]]
    ops = [c for c in cands if c["ops_account"]]
    for c in [*plain, *ops]:
        brief = _strip_dir(_hook("_profile_brief", _profile_brief)(c["id"]))
        if brief is not None:
            cards.append({**brief, "ops_account": c["ops_account"]})
    default_id = (last or shared or {}).get("id") or (cards[0]["id"] if cards else "")
    if last is None and shared is None and cards:
        default_id = "__new__"
    return cards, str(default_id)


def _scrape_needs_window_choice(args: dict[str, Any], sess: AgentSession) -> bool:
    from ... import site_cli

    plat = site_cli.resolve_platform(str(args.get("platform") or ""))
    action = str(args.get("action") or "").strip().lower()
    spec = site_cli.SITE_SPECS.get(plat)
    if spec is None or action not in spec["actions"]:
        return False  # let the tool report the invalid endpoint
    from . import scraper_ops

    if (plat, action) in scraper_ops.SITE_CLI_FAST_API:
        return False  # public API path needs no window
    if args.get("profile") or args.get("new_window"):
        return False
    if sess.scrape_window or _scrape_allowed_window():
        return False  # chosen earlier in this conversation, or a window is set to 允许完全使用
    return True


def _scrape_result(result: dict[str, Any], summary: str) -> dict[str, Any]:
    return {"result": result, "summary": summary, "preview_image": None, "window_frames": [], "card": None}


def _tool_run_scrape(args: dict[str, Any]) -> dict[str, Any]:
    from ... import site_cli
    from . import scraper_ops

    plat = site_cli.resolve_platform(str(args.get("platform") or ""))
    action = str(args.get("action") or "").strip().lower()
    spec = site_cli.SITE_SPECS.get(plat)
    if spec is None or action not in spec["actions"]:
        valid = ", ".join(spec["actions"]) if spec else ", ".join(site_cli.SITE_SPECS)
        return _scrape_result(
            {"ok": False, "error": f"不支持的采集目标 {plat}/{action}。可用：{valid}", "next": "用 search_scrape_endpoints 查找正确的 platform 与 action。"},
            "采集失败：接口不存在",
        )
    needs_window = (plat, action) not in scraper_ops.SITE_CLI_FAST_API
    profile_arg = str(args.get("profile") or "").strip()
    new_window = bool(args.get("new_window"))

    if needs_window:
        if new_window:
            profile_arg = DEFAULT_SCRAPE_WINDOW_NAME  # created on first use, then reused: one shared window
            existing = _find_scrape_window(profile_arg)
            if existing and existing["policy"] == "deny":
                return _scrape_result(
                    {"ok": False, "error": f"窗口「{profile_arg}」已被设为「拒绝作为采集窗口」。", "next": "让用户另选窗口，或到「采集窗口」页修改它的采集权限。"},
                    f"已拦截：{profile_arg} 拒绝作为采集窗口",
                )
        elif profile_arg:
            chosen = _find_scrape_window(profile_arg)
            if chosen and chosen["policy"] == "deny":
                return _scrape_result(
                    {
                        "ok": False,
                        "error": f"窗口「{chosen['name']}」已被设为「拒绝作为采集窗口」。",
                        "next": "不要重试这个窗口；让用户另选一个窗口，或到「采集窗口」页修改它的采集权限。",
                    },
                    f"已拦截：{chosen['name']} 拒绝作为采集窗口",
                )
            if chosen and chosen["ops_account"] and chosen["policy"] != "allow" and not args.get("allow_account_window"):
                return _scrape_result(
                    {
                        "ok": False,
                        "error": f"窗口「{chosen['name']}」绑定了社媒账号，默认不用于数据采集（会增加账号风控风险）。",
                        "next": "请向用户确认是否使用这个运营号窗口；用户明确同意后带 allow_account_window=true 重试，或改用新建的采集窗口（new_window=true）。",
                    },
                    f"已拦截：{chosen['name']} 是运营号窗口",
                )
        else:
            allowed = _scrape_allowed_window()
            if allowed:
                profile_arg = allowed["name"]  # 允许完全使用: runs without asking
            else:
                return _scrape_result(
                    {
                        "ok": False,
                        "needs_window_choice": True,
                        "candidates": _scrape_window_candidates()[:20],
                        "default_new_window": DEFAULT_SCRAPE_WINDOW_NAME,
                        "next": "这个采集接口需要在浏览器窗口里运行，请先让用户在弹窗卡片里选择采集窗口（或新建「数据采集」窗口），再带 profile / new_window 重试。",
                    },
                    "需要先选择采集窗口",
                )
        if profile_arg:
            db.set_setting(SETTING_SCRAPE_WINDOW, profile_arg)  # remember the single shared collection window
    else:
        profile_arg = ""  # public API path needs no window and keeps the sub-second fast path

    payload = {
        "platform": plat,
        "action": action,
        "query": str(args.get("query") or ""),
        "limit": int(args.get("limit") or 8),
        "profile": profile_arg,
    }
    try:
        res = scraper_ops.execute_site_cli_action(payload)
    except (ValueError, KeyError) as exc:
        return {
            "result": {"ok": False, "error": str(exc)},
            "summary": f"采集失败：{str(exc)[:80]}",
            "preview_image": None,
            "window_frames": [],
            "card": None,
        }

    def _clip(v: Any) -> Any:
        return v[:160] if isinstance(v, str) else v

    compact: dict[str, Any] = {
        k: res.get(k) for k in ("platform", "action", "query", "mode", "elapsed_ms", "count", "url", "title", "profile", "login_required", "hint") if res.get(k) not in (None, "")
    }
    for key in ("profile_meta", "video", "product", "note"):
        if isinstance(res.get(key), dict):
            compact[key] = {k: _clip(v) for k, v in res[key].items()}
    items = res.get("items") if isinstance(res.get("items"), list) else []
    compact["items"] = [{k: _clip(v) for k, v in it.items()} for it in items[:12] if isinstance(it, dict)]
    blocked = bool(res.get("login_required"))
    card_rows: list[dict[str, Any]] = [it for it in items[:200] if isinstance(it, dict)]
    if not card_rows and not blocked:
        for meta_key in ("profile_meta", "video", "product", "note"):
            if isinstance(res.get(meta_key), dict) and res[meta_key]:
                card_rows = [res[meta_key]]
                break
    # Whenever a browser window was used for scraping (normal rows, 0 rows, login wall, or CAPTCHA), capture a live screenshot of the actual scraped tab
    res_pid = str(res.get("profile_id") or "").strip()
    res_tid = str(res.get("target_id") or "").strip()
    preview_img: str | None = None
    if res_pid:
        preview_img = _hook("_capture_preview_jpeg", _capture_preview_jpeg)(res_pid, target_id=res_tid)
        if not preview_img and res_tid:
            preview_img = _hook("_capture_preview_jpeg", _capture_preview_jpeg)(res_pid)
        if preview_img:
            compact["screenshot_captured"] = True
    scrape_card = None
    if card_rows or compact or preview_img:
        scrape_card = {
            "card_type": "scrape_data",
            "title": f"{spec.get('label', plat).split('(')[0].strip()} · {action}",
            "platform": plat,
            "action": action,
            "endpoint": f"{plat}/{action}",
            "query": payload["query"],
            "profile": res.get("profile") or profile_arg or "",
            "mode": res.get("mode") or "",
            "elapsed_ms": int(res.get("elapsed_ms") or 0),
            "count": int(res.get("count") or len(card_rows)),
            "blocked": blocked,
            "url": str(res.get("url") or ""),
            "page_title": str(res.get("title") or ""),
            "screenshot": preview_img or "",
            "rows": card_rows,
            "raw": res,
        }
    if blocked or not card_rows:
        compact["diagnosis_required"] = True
        compact["next"] = (
            "页面已打开但未抓到数据（已自动在对话卡片附上现场截图）。请不要盲目用同一窗口重试："
            "先分析可能原因（如窗口指纹/IP被风控、地区/语言限制、登录墙/验证码或页面结构变化），"
            "然后明确询问用户下一步选哪一项：① 切换其他已有窗口重试；② 由 AI 调用 create_profile 新建一个独立指纹的干净窗口再试；③ 用户自己打开该窗口查看/处理后再继续。"
        )
    prof_brief = _strip_dir(_hook("_profile_brief", _profile_brief)(res_pid)) if res_pid else None
    return {
        "result": compact,
        "summary": ("触发登录墙/限流，已停止" if blocked else f"采集完成：{res.get('count', len(items))} 条 · {res.get('mode', '')} · {res.get('elapsed_ms', 0)}ms"),
        "profile": prof_brief,
        "preview_image": preview_img,
        "window_frames": [],
        "card": scrape_card,
    }


def execute_agent_tool(tool_name: str, args: dict[str, Any]) -> dict[str, Any]:
    """Execute one agent tool and return structured execution result + UI metadata."""
    if tool_name == "list_profiles":
        items = _ordered_profiles_with_seq()
        q = str(args.get("query") or "").strip().lower()
        plat = str(args.get("platform") or "").strip().lower()
        if plat == "twitter":
            plat = "x"
        if plat:
            items = [x for x in items if plat in (x.get("social_platforms") or []) or x["social_platform"] == plat]
        if q:
            items = [
                x
                for x in items
                if q in x["name"].lower()
                or q in x["account_username"].lower()
                or q in x["social_platform"].lower()
                or q in x["remark"].lower()
                or q in x["group"].lower()
            ]
        public_items = [_strip_dir(x) for x in items[:40]]
        return {
            "result": {"total": len(public_items), "profiles": public_items},
            "summary": f"找到 {len(public_items)} 个匹配窗口",
            "preview_image": None,
            "window_frames": [],
            "card": None,
        }

    if tool_name == "load_skill":
        from . import agent_skills

        data = agent_skills.render_for_tool(str(args.get("name") or ""))
        return {
            "result": data,
            "summary": f"已加载技能「{data.get('title')}」" if data.get("found") else "未找到该技能",
            "preview_image": None,
            "window_frames": [],
            "card": None,
        }

    if tool_name == "search_scrape_endpoints":
        return _tool_search_scrape_endpoints(args)

    if tool_name == "run_scrape":
        return _tool_run_scrape(args)

    if tool_name == "export_data_table":
        title = str(args.get("title") or "Moltskin 数据表").strip()[:80]
        raw_rows = args.get("rows") if isinstance(args.get("rows"), list) else []
        rows = [r if isinstance(r, dict) else {"value": r} for r in raw_rows[:500]]
        summary_txt = str(args.get("summary") or "").strip()
        if not rows:
            return {
                "result": {"ok": False, "error": "rows 不能为空，请传入至少 1 条结构化数据行"},
                "summary": "生成表格失败：数据为空",
                "preview_image": None,
                "window_frames": [],
                "card": None,
            }
        card = {
            "card_type": "scrape_data",
            "title": title,
            "endpoint": title,
            "query": summary_txt,
            "profile": "",
            "mode": "agent_table",
            "elapsed_ms": 0,
            "count": len(rows),
            "blocked": False,
            "rows": rows,
            "raw": rows,
        }
        return {
            "result": {"ok": True, "title": title, "count": len(rows), "formats": ["xlsx", "csv", "json", "md"]},
            "summary": f"已生成可导出数据表：{len(rows)} 条（支持 Excel / CSV / JSON / MD）",
            "preview_image": None,
            "window_frames": [],
            "card": card,
        }

    if tool_name == "create_profile":
        from . import main as _main
        from . import scraper_ops

        base_name = str(args.get("name") or "AI 采集窗口").strip()[:80] or "AI 采集窗口"
        mod = str(args.get("module") or "scraper").strip().lower()
        if mod not in db.PROFILE_MODULES:
            mod = "scraper"
        startup_url = str(args.get("startup_url") or "").strip()
        allow_collect = bool(args.get("allow_collect", True))

        # Auto-deduplicate name if it already exists
        with db.session() as conn:
            existing = {str(r["name"]).strip() for r in conn.execute("SELECT name FROM profiles").fetchall()}
        final_name = base_name
        idx = 2
        while final_name in existing:
            final_name = f"{base_name}-{idx}"
            idx += 1

        new_req = _main.NewProfile(
            name=final_name,
            engine="chromium",
            module=mod,
            chromium_canvas_noise=True,
            chromium_audio_noise=True,
            startup_page="custom" if startup_url else "blank",
            startup_urls=[startup_url] if startup_url else [],
            remark="由 AI 助手自动生成的独立指纹窗口",
        )
        created = _main.create_profile(new_req)["data"]
        if mod == "scraper" and allow_collect:
            try:
                scraper_ops.set_collect_window({"profile_id": created["id"], "policy": "allow"})
            except Exception:  # noqa: BLE001
                pass
        brief = _strip_dir(_hook("_profile_brief", _profile_brief)(created["id"]))
        return {
            "result": {"ok": True, "profile": brief},
            "summary": f"已创建新窗口：#{brief['seq']} {brief['name']}（{mod}）" if brief else f"已创建新窗口：{final_name}",
            "profile": brief,
            "preview_image": None,
            "window_frames": [],
            "card": None,
        }

    if tool_name == "read_window_memory":
        pid = str(args["profile_id"])
        mem = get_window_memory(pid)
        sop_tag = "已存 SOP" if mem.get("sop_playbook") else "无 SOP"
        return {
            "result": mem,
            "summary": f"已读取记忆（人设 {'已设' if mem['persona'] else '空'} · {sop_tag} · {len(mem['facts'])} 条规则 · {len(mem['recent'])} 条轨迹）",
            "preview_image": None,
            "window_frames": [],
            "card": None,
        }

    if tool_name == "save_window_memory":
        pid = str(args["profile_id"])
        persona_arg = args.get("persona")
        sop_arg = args.get("sop_playbook")
        mem = _hook("upsert_window_memory", upsert_window_memory)(
            pid,
            persona=str(persona_arg) if persona_arg is not None and str(persona_arg).strip() else None,
            sop_playbook=str(sop_arg) if sop_arg is not None and str(sop_arg).strip() else None,
            fact_key=str(args.get("key") or ""),
            fact_value=str(args.get("value") or ""),
        )
        return {
            "result": mem,
            "summary": "已持久化保存至该窗口独立记忆库",
            "preview_image": None,
            "window_frames": [],
            "card": {
                "card_type": "memory_saved",
                "profile": mem["profile"],
                "persona": mem["persona"],
                "sop_playbook": mem["sop_playbook"],
                "facts": mem["facts"],
            },
        }

    if tool_name == "launch_profile":
        pid = str(args["profile_id"])
        prof = _hook("_profile_brief", _profile_brief)(pid)
        if not prof:
            raise AgentError(f"未找到环境：{pid}")
        was_running = prof["status"] == "running"
        if not was_running:
            launcher.launch(pid, background=True)
        if not prof["headless"]:
            launcher.activate_panel_window_fast()
        prof_now = _strip_dir(_hook("_profile_brief", _profile_brief)(pid)) or _strip_dir(prof)
        snap = _hook("_capture_preview_jpeg", _capture_preview_jpeg)(pid)
        _hook("upsert_window_memory", upsert_window_memory)(pid, append_recent="启动浏览器窗口")
        frames = [{"profile": prof_now, "preview_image": snap}] if snap else []
        return {
            "result": {"state": "running", "profile_id": pid},
            "summary": f"窗口 #{prof['seq']}「{prof['name']}」已就绪",
            "preview_image": snap,
            "window_frames": frames,
            "card": None,
        }

    if tool_name == "batch_launch_profiles":
        raw_ids = [str(x).strip() for x in (args.get("profile_ids") or []) if str(x).strip()]
        layout = str(args.get("arrange_layout") or "none")
        launched_items: list[dict[str, Any]] = []
        frames: list[dict[str, Any]] = []

        for pid in raw_ids[:10]:
            prof = _hook("_profile_brief", _profile_brief)(pid)
            if not prof:
                launched_items.append({"profile_id": pid, "ok": False, "error": "窗口不存在"})
                continue
            try:
                was_running = prof["status"] == "running"
                if not was_running:
                    launcher.launch(pid, background=True)
                _hook("upsert_window_memory", upsert_window_memory)(pid, append_recent="批量启动窗口")
                launched_items.append({"profile_id": pid, "name": prof["name"], "seq": prof["seq"], "ok": True})
            except Exception as exc:  # noqa: BLE001
                launched_items.append({"profile_id": pid, "name": prof["name"], "seq": prof["seq"], "ok": False, "error": str(exc)})

        if layout not in ("grid", "horizontal", "cascade"):
            launcher.activate_panel_window_fast()
        time.sleep(0.15)
        desktop_targets = []
        for item in launched_items:
            if item.get("ok"):
                b = _hook("_profile_brief", _profile_brief)(item["profile_id"])
                if b and not b["headless"]:
                    desktop_targets.append((b["id"], config.stored_profile_directory(b["id"], b["user_data_dir"])))
        if desktop_targets and layout in ("grid", "horizontal", "cascade"):
            window_manager.arrange_browser_windows(desktop_targets, layout=layout)

        for item in launched_items:
            if item.get("ok"):
                pid = item["profile_id"]
                snap = _hook("_capture_preview_jpeg", _capture_preview_jpeg)(pid)
                prof_pub = _strip_dir(_hook("_profile_brief", _profile_brief)(pid))
                item["preview_image"] = snap
                if snap and prof_pub:
                    frames.append({"profile": prof_pub, "preview_image": snap})

        ok_cnt = sum(1 for x in launched_items if x.get("ok"))
        return {
            "result": {"launched": ok_cnt, "total": len(launched_items), "items": [{k: v for k, v in x.items() if k != "preview_image"} for x in launched_items]},
            "summary": f"已并发就绪 {ok_cnt}/{len(launched_items)} 个浏览器窗口",
            "preview_image": frames[0]["preview_image"] if frames else None,
            "window_frames": frames,
            "card": {"card_type": "batch_report", "title": f"多窗口批量启动（{ok_cnt}/{len(launched_items)}）", "items": launched_items},
        }

    if tool_name == "batch_dispatch_windows":
        tasks = [t for t in (args.get("tasks") or []) if isinstance(t, dict) and t.get("profile_id")]
        layout = str(args.get("arrange_layout") or "none")

        # Ensure target windows are launched quietly in background first
        for t in tasks[:10]:
            pid = str(t["profile_id"])
            prof = _hook("_profile_brief", _profile_brief)(pid)
            if prof and prof["status"] != "running":
                launcher.launch(pid, background=True)
        if layout not in ("grid", "horizontal", "cascade"):
            launcher.activate_panel_window_fast()

        if layout in ("grid", "horizontal", "cascade"):
            desktop_targets = []
            for t in tasks[:10]:
                b = _hook("_profile_brief", _profile_brief)(str(t["profile_id"]))
                if b and b["status"] == "running" and not b["headless"]:
                    desktop_targets.append((b["id"], config.stored_profile_directory(b["id"], b["user_data_dir"])))
            if desktop_targets:
                window_manager.arrange_browser_windows(desktop_targets, layout=layout)

        def _run_one_window_task(task: dict[str, Any]) -> dict[str, Any]:
            pid = str(task["profile_id"])
            prof = _hook("_profile_brief", _profile_brief)(pid)
            if not prof:
                return {"profile_id": pid, "ok": False, "error": "窗口不存在"}
            steps_done: list[str] = []
            last_u: str | None = None
            try:
                pdir = _hook("_running_profile_dir", _running_profile_dir)(pid)
                live_view.live_manager.ensure_passive_ready(pid, pdir, wait_client_ms=140)
                if task.get("url"):
                    u = str(task["url"]).strip()
                    cdp.navigate(pdir, u, wait_until="domcontentloaded", timeout=20.0)
                    time.sleep(0.3)
                    last_u = u
                    steps_done.append(f"打开 {u}")
                if task.get("autofill"):
                    with db.session() as conn:
                        r = conn.execute("SELECT account_username, account_password, totp_secret FROM profiles WHERE id=?", (pid,)).fetchone()
                    if r and (r["account_username"] or r["account_password"] or r["totp_secret"]):
                        af = social_accounts.autofill_credentials(
                            str(pdir),
                            username=r["account_username"] or "",
                            password=(decrypt(r["account_password"]) or "") if r["account_password"] else "",
                            totp_secret=(decrypt(r["totp_secret"]) or "") if r["totp_secret"] else "",
                            submit=False,
                            speed=1.2,
                        )
                        steps_done.append("填入 " + "/".join(af.get("filled_fields") or ["账密"]))
                if task.get("click_selector"):
                    csel = str(task["click_selector"]).strip()
                    cdp.click(pdir, selector=csel, humanize_input=True, speed=1.1)
                    time.sleep(0.25)
                    steps_done.append(f"拟人点击 {csel}")
                if task.get("text"):
                    txt = str(task["text"])
                    social_accounts.paste_as_human_typing(
                        str(pdir),
                        txt,
                        selector=str(task.get("selector") or ""),
                        clear=bool(task.get("clear", False)),
                        submit=False,
                        speed=1.25,
                    )
                    steps_done.append(f"拟人输入「{txt[:28]}{'…' if len(txt) > 28 else ''}」")
                if task.get("scroll_y") is not None:
                    dy = float(task["scroll_y"])
                    cdp.scroll(pdir, delta_y=dy, humanize_input=True, speed=1.15)
                    steps_done.append(f"滑动 {int(dy)}px")
                if task.get("key"):
                    k_val = str(task["key"])
                    cdp.press_key(pdir, k_val, humanize_input=True, speed=1.15)
                    steps_done.append(f"按键 {k_val}")
                snap = _hook("_capture_preview_jpeg", _capture_preview_jpeg)(pid)
                cur = live_view.live_manager.get_last_cursor(pid)
                action_note = " → ".join(steps_done) or "窗口就绪"
                _hook("upsert_window_memory", upsert_window_memory)(pid, append_recent=action_note, last_url=last_u)
                return {
                    "profile_id": pid,
                    "seq": prof["seq"],
                    "name": prof["name"],
                    "social_platform": prof["social_platform"],
                    "account_username": prof["account_username"],
                    "ok": True,
                    "detail": action_note,
                    "preview_image": snap,
                    "cursor": cur,
                }
            except Exception as exc:  # noqa: BLE001
                return {
                    "profile_id": pid,
                    "seq": prof["seq"],
                    "name": prof["name"],
                    "ok": False,
                    "error": str(exc),
                }

        with ThreadPoolExecutor(max_workers=min(6, max(1, len(tasks)))) as pool:
            results = list(pool.map(_run_one_window_task, tasks[:10]))

        frames = []
        cursors_map: dict[str, Any] = {}
        for r in results:
            if r.get("ok") and r.get("cursor"):
                cursors_map[r["profile_id"]] = r["cursor"]
            if r.get("ok") and r.get("preview_image"):
                prof_pub = _strip_dir(_hook("_profile_brief", _profile_brief)(r["profile_id"]))
                if prof_pub:
                    frames.append({"profile": prof_pub, "preview_image": r["preview_image"]})

        ok_cnt = sum(1 for r in results if r.get("ok"))
        llm_clean = [{k: v for k, v in r.items() if k not in ("preview_image", "cursor")} for r in results]
        card_items = [{k: v for k, v in r.items() if k != "cursor"} for r in results]
        return {
            "result": {"ok": ok_cnt, "total": len(results), "results": llm_clean},
            "summary": f"多窗口并发任务完成（成功 {ok_cnt}/{len(results)} 个窗口）",
            "preview_image": frames[0]["preview_image"] if frames else None,
            "window_frames": frames,
            "cursors": cursors_map,
            "card": {"card_type": "batch_report", "title": f"多窗口并发执行结果（{ok_cnt}/{len(results)}）", "items": card_items},
        }

    if tool_name == "compare_windows_snapshots":
        raw_ids = args.get("profile_ids")
        if (not isinstance(raw_ids, list) or not raw_ids
                or any(not isinstance(pid, str) or not pid.strip() for pid in raw_ids)):
            raise AgentError("请选择要读取的窗口，profile_ids 须为非空窗口 ID 列表。")
        pids = _extract_target_profile_ids(tool_name, {"profile_ids": raw_ids})
        if len(pids) > _MAX_SNAPSHOT_WINDOWS:
            raise AgentError(f"本次指定了 {len(pids)} 个不同窗口，超过单批上限。请分批读取，每批最多 {_MAX_SNAPSHOT_WINDOWS} 个窗口。")
        fields = cdp.normalize_snapshot_fields(args.get("requested_fields"))

        def _snap_one(pid: str) -> tuple[dict[str, Any], dict[str, Any] | None]:
            row = {"profile_id": pid, "name": pid, "ok": False, "has_preview": False}
            target_id = ""
            try:
                prof = _strip_dir(_hook("_profile_brief", _profile_brief)(pid))
                if prof:
                    row.update(name=prof["name"], seq=prof["seq"])
                pdir = _hook("_running_profile_dir", _running_profile_dir)(pid)
            except Exception as exc:  # noqa: BLE001
                row["error"] = str(exc)
                return row, None
            try:
                page = cdp.snapshot(pdir, max_elements=20, text_offset=args.get("text_offset", 0), requested_fields=fields)
                target_id = page["target_id"]
                row.update(target_id=target_id, url=page["url"], title=page["title"], text_excerpt=page["text"],
                           text_offset=page["text_offset"], next_text_offset=page["next_text_offset"],
                           elements=page["elements"])
                if fields:
                    row["field_matches"] = page["field_matches"]
                row["ok"] = True
            except Exception as exc:  # noqa: BLE001
                row["error"] = str(exc)
            image = _hook("_capture_preview_jpeg", _capture_preview_jpeg)(pid, target_id=target_id)
            if image and prof:
                row["has_preview"] = True
                return row, {"profile": prof, "preview_image": image, "url": row.get("url", "")}
            return row, None

        with ThreadPoolExecutor(max_workers=min(6, max(1, len(pids)))) as pool:
            pairs = list(pool.map(_snap_one, pids))
        snapshots = [p[0] for p in pairs]
        frames = [p[1] for p in pairs if p[1] is not None]
        read_count = sum(1 for entry in snapshots if entry["ok"])
        summary = f"已读取 {read_count}/{len(pids)} 个窗口的页面，已获取 {len(frames)}/{len(pids)} 张截图"
        card_items = []
        for row in snapshots:
            item = {k: v for k, v in row.items() if k not in ("target_id", "text_excerpt", "elements", "field_matches")}
            if "field_matches" in row:
                item["matched_fields"] = [m["label"] for m in row["field_matches"] if m["excerpt"] is not None]
                item["missing_fields"] = [m["label"] for m in row["field_matches"] if m["excerpt"] is None]
            card_items.append(item)
        card = {"card_type": "snapshot_report", "title": "多窗口页面读取", "items": card_items}
        if fields:
            card["requested_fields"] = fields
        return {
            "result": {"windows": snapshots, "pages_read": read_count, "screenshots": len(frames)},
            "summary": summary,
            "preview_image": frames[0]["preview_image"] if frames else None,
            "window_frames": frames,
            "card": card,
        }

    if tool_name == "stop_profile":
        pid = str(args["profile_id"])
        prof = _hook("_profile_brief", _profile_brief)(pid)
        res = launcher.stop_profile(pid)
        _hook("upsert_window_memory", upsert_window_memory)(pid, append_recent="关闭浏览器窗口")
        return {
            "result": {"state": res.get("state", "stopped"), "profile_id": pid},
            "summary": f"已关闭窗口「{prof['name'] if prof else pid}」",
            "preview_image": None,
            "window_frames": [],
            "card": None,
        }

    if tool_name == "arrange_windows":
        layout = str(args.get("layout") or "grid")
        running = [
            (x["id"], config.stored_profile_directory(x["id"], x["user_data_dir"]))
            for x in _ordered_profiles_with_seq()
            if x["status"] == "running" and not x["headless"]
        ]
        if not running:
            return {
                "result": {"count": 0, "message": "当前没有正在运行的桌面窗口"},
                "summary": "暂无可排列的桌面窗口",
                "preview_image": None,
                "window_frames": [],
                "card": None,
            }
        arranged = window_manager.arrange_browser_windows(running, layout=layout)
        return {
            "result": {"count": len(arranged), "layout": layout},
            "summary": f"已按 {layout} 排列 {len(arranged)} 个窗口",
            "preview_image": None,
            "window_frames": [],
            "card": None,
        }

    if tool_name == "navigate_page":
        pid = str(args["profile_id"])
        url = str(args["url"]).strip()
        pdir = _hook("_running_profile_dir", _running_profile_dir)(pid)
        res = cdp.navigate(pdir, url, wait_until="domcontentloaded", timeout=22.0)
        time.sleep(0.35)
        final_url = res.get("url", url)
        snap = _hook("_capture_preview_jpeg", _capture_preview_jpeg)(pid)
        _hook("upsert_window_memory", upsert_window_memory)(pid, append_recent=f"访问页面 {final_url}", last_url=final_url)
        prof_pub = _strip_dir(_hook("_profile_brief", _profile_brief)(pid))
        return {
            "result": {"url": final_url, "title": res.get("title", "")},
            "summary": f"已进入 {res.get('title') or final_url}",
            "preview_image": snap,
            "window_frames": [{"profile": prof_pub, "preview_image": snap, "url": final_url}] if (snap and prof_pub) else [],
            "card": None,
        }

    if tool_name == "snapshot_page":
        pid = str(args["profile_id"])
        pdir = _hook("_running_profile_dir", _running_profile_dir)(pid)
        res = cdp.snapshot(pdir, max_elements=60, target_id=args.get("target_id", ""), text_offset=args.get("text_offset", 0),
                           requested_fields=args.get("requested_fields"))
        snap = _hook("_capture_preview_jpeg", _capture_preview_jpeg)(pid, target_id=res["target_id"])
        if res.get("url"):
            _hook("upsert_window_memory", upsert_window_memory)(pid, last_url=str(res["url"]))
        prof_pub = _strip_dir(_hook("_profile_brief", _profile_brief)(pid))
        return {
            "result": res,
            "summary": f"已读取页面快照（{len(res.get('elements') or [])} 个交互元素）",
            "preview_image": snap,
            "window_frames": [{"profile": prof_pub, "preview_image": snap, "url": res.get("url", "")}] if (snap and prof_pub) else [],
            "card": None,
        }

    if tool_name == "screenshot_page":
        pid = str(args["profile_id"])
        snap = _hook("_capture_preview_jpeg", _capture_preview_jpeg)(pid)
        if not snap:
            raise AgentError("截取窗口画面失败，请确认窗口仍在运行")
        prof_pub = _strip_dir(_hook("_profile_brief", _profile_brief)(pid))
        return {
            "result": {"captured": True, "profile_id": pid},
            "summary": "已回传窗口实时画面",
            "preview_image": snap,
            "window_frames": [{"profile": prof_pub, "preview_image": snap}] if prof_pub else [],
            "card": None,
        }

    if tool_name == "wait_for_page":
        pid = str(args["profile_id"])
        pdir = _hook("_running_profile_dir", _running_profile_dir)(pid)
        res = cdp.wait_for(
            pdir,
            selector=args.get("selector") or None,
            text=args.get("text") or None,
            timeout=min(float(args.get("timeout") or 8.0), 25.0),
        )
        snap = _hook("_capture_preview_jpeg", _capture_preview_jpeg)(pid)
        prof_pub = _strip_dir(_hook("_profile_brief", _profile_brief)(pid))
        return {
            "result": res,
            "summary": "目标页面元素已就绪",
            "preview_image": snap,
            "window_frames": [{"profile": prof_pub, "preview_image": snap}] if (snap and prof_pub) else [],
            "card": None,
        }

    if tool_name == "autofill_login":
        pid = str(args["profile_id"])
        pdir = _hook("_running_profile_dir", _running_profile_dir)(pid)
        live_view.live_manager.ensure_passive_ready(pid, pdir, wait_client_ms=140)
        with db.session() as conn:
            row = conn.execute(
                "SELECT social_platform, startup_urls, account_username, account_password, totp_secret FROM profiles WHERE id=?",
                (pid,),
            ).fetchone()
            pc_rows = conn.execute(
                "SELECT platform FROM platform_credentials WHERE profile_id=?", (pid,)
            ).fetchall()
        if not row:
            raise AgentError(f"环境不存在：{pid}")
        username = row["account_username"] or ""
        password = (decrypt(row["account_password"]) or "") if row["account_password"] else ""
        totp_sec = (decrypt(row["totp_secret"]) or "") if row["totp_secret"] else ""
        if not (username or password or totp_sec):
            raise AgentError("该窗口尚未在「社媒与账号」中保存用户名、密码或 2FA 密钥")
        allowed_platforms = list(social_accounts.parse_platforms(row["social_platform"]))
        for pcr in pc_rows:
            if pcr["platform"] and pcr["platform"] not in allowed_platforms:
                allowed_platforms.append(pcr["platform"])
        allowed_hosts: list[str] = []
        try:
            for u in json.loads(row["startup_urls"] or "[]"):
                h = (urlparse(str(u)).hostname or "").lower()
                if h and h not in allowed_hosts:
                    allowed_hosts.append(h)
        except Exception:
            pass
        if not allowed_platforms and not allowed_hosts:
            raise AgentError("安全拦截：该窗口未绑定任何目标平台或启动域名，无法自动校验目标登录页，请先绑定平台或手动登录。")
        try:
            res = social_accounts.autofill_credentials(
                str(pdir),
                username=username,
                password=password,
                totp_secret=totp_sec,
                submit=bool(args.get("submit", False)),
                speed=1.15,
                allowed_platforms=allowed_platforms,
                allowed_hosts=allowed_hosts,
                enforce_domain=True,
            )
        except ValueError as exc:
            raise AgentError(str(exc)) from exc
        # Never leak raw 6-digit TOTP codes back into LLM conversation context.
        safe_res = {k: v for k, v in res.items() if k != "totp_code"}
        if res.get("totp_code"):
            safe_res["totp_filled"] = True
        snap = _hook("_capture_preview_jpeg", _capture_preview_jpeg)(pid)
        cur = live_view.live_manager.get_last_cursor(pid)
        fields_str = " / ".join(safe_res.get("filled_fields") or []) or "未检测到可见登录框"
        _hook("upsert_window_memory", upsert_window_memory)(pid, append_recent=f"自动填入登录信息（{fields_str}）")
        prof_pub = _strip_dir(_hook("_profile_brief", _profile_brief)(pid))
        return {
            "result": safe_res,
            "summary": f"自动填表完成：{fields_str}",
            "preview_image": snap,
            "window_frames": [{"profile": prof_pub, "preview_image": snap}] if (snap and prof_pub) else [],
            "cursors": {pid: cur} if cur else {},
            "card": None,
        }

    if tool_name == "get_profile_totp":
        # Block sending raw 6-digit TOTP codes to remote cloud LLM providers.
        cfg = get_agent_config()
        base_host = (urlparse(str(cfg.get("base_url") or "")).hostname or "").lower()
        if base_host not in ("127.0.0.1", "localhost", "::1"):
            raise AgentError(
                "安全拦截：当前连接的是云端 LLM 接口，为防止 2FA 动态码外泄至云端上下文，已禁用向模型返回明文 TOTP。请改用 autofill_login 在本地域名校验后直接填入。"
            )
        pid = str(args["profile_id"])
        with db.session() as conn:
            row = conn.execute("SELECT totp_secret FROM profiles WHERE id=?", (pid,)).fetchone()
        if not row or not row["totp_secret"]:
            raise AgentError("该窗口未配置 2FA 密钥")
        code_info = social_accounts.generate_totp(decrypt(row["totp_secret"]) or "")
        return {
            "result": code_info,
            "summary": f"当前 2FA 验证码：{code_info['code']}（剩余 {code_info['remaining_seconds']} 秒）",
            "preview_image": None,
            "window_frames": [],
            "card": None,
        }

    if tool_name == "type_text_human":
        pid = str(args["profile_id"])
        pdir = _hook("_running_profile_dir", _running_profile_dir)(pid)
        live_view.live_manager.ensure_passive_ready(pid, pdir, wait_client_ms=140)
        text = str(args.get("text") or "")
        res = social_accounts.paste_as_human_typing(
            str(pdir),
            text,
            selector=str(args.get("selector") or ""),
            clear=bool(args.get("clear", False)),
            submit=False,
            speed=1.2,
        )
        snap = _hook("_capture_preview_jpeg", _capture_preview_jpeg)(pid)
        cur = live_view.live_manager.get_last_cursor(pid)
        _hook("upsert_window_memory", upsert_window_memory)(pid, append_recent=f"拟人输入文案「{text[:42]}{'…' if len(text) > 42 else ''}」")
        prof_pub = _strip_dir(_hook("_profile_brief", _profile_brief)(pid))
        return {
            "result": {**res, "actual_typed_text": text},
            "summary": f"已拟人逐字输入 {len(text)} 个字符（零剪贴板粘贴事件）",
            "preview_image": snap,
            "window_frames": [{"profile": prof_pub, "preview_image": snap}] if (snap and prof_pub) else [],
            "cursors": {pid: cur} if cur else {},
            "card": None,
        }

    if tool_name == "click_element":
        pid = str(args["profile_id"])
        pdir = _hook("_running_profile_dir", _running_profile_dir)(pid)
        live_view.live_manager.ensure_passive_ready(pid, pdir, wait_client_ms=140)
        sel = str(args.get("selector") or "")
        res = cdp.click(pdir, selector=sel, humanize_input=True, speed=1.05)
        time.sleep(0.32)
        snap = _hook("_capture_preview_jpeg", _capture_preview_jpeg)(pid)
        cur = live_view.live_manager.get_last_cursor(pid)
        if _is_high_impact_or_publish(tool_name, args):
            _hook("upsert_window_memory", upsert_window_memory)(pid, append_recent=f"点击发布/提交按钮 ({sel})")
        prof_pub = _strip_dir(_hook("_profile_brief", _profile_brief)(pid))
        return {
            "result": res,
            "summary": f"已拟人点击 {sel}",
            "preview_image": snap,
            "window_frames": [{"profile": prof_pub, "preview_image": snap}] if (snap and prof_pub) else [],
            "cursors": {pid: cur} if cur else {},
            "card": None,
        }

    if tool_name == "scroll_page":
        pid = str(args["profile_id"])
        pdir = _hook("_running_profile_dir", _running_profile_dir)(pid)
        live_view.live_manager.ensure_passive_ready(pid, pdir, wait_client_ms=140)
        dy = float(args.get("delta_y") if args.get("delta_y") is not None else 520.0)
        res = cdp.scroll(pdir, delta_y=dy, humanize_input=True, speed=1.15)
        snap = _hook("_capture_preview_jpeg", _capture_preview_jpeg)(pid)
        cur = live_view.live_manager.get_last_cursor(pid)
        prof_pub = _strip_dir(_hook("_profile_brief", _profile_brief)(pid))
        return {
            "result": res,
            "summary": f"已滑动页面至 Y={int(res.get('scroll_y') or 0)}",
            "preview_image": snap,
            "window_frames": [{"profile": prof_pub, "preview_image": snap}] if (snap and prof_pub) else [],
            "cursors": {pid: cur} if cur else {},
            "card": None,
        }

    if tool_name == "press_key":
        pid = str(args["profile_id"])
        pdir = _hook("_running_profile_dir", _running_profile_dir)(pid)
        live_view.live_manager.ensure_passive_ready(pid, pdir, wait_client_ms=120)
        key = str(args.get("key") or "Enter")
        res = cdp.press_key(pdir, key, humanize_input=True, speed=1.15)
        time.sleep(0.25)
        snap = _hook("_capture_preview_jpeg", _capture_preview_jpeg)(pid)
        cur = live_view.live_manager.get_last_cursor(pid)
        prof_pub = _strip_dir(_hook("_profile_brief", _profile_brief)(pid))
        return {
            "result": res,
            "summary": f"已按下按键 {key}",
            "preview_image": snap,
            "window_frames": [{"profile": prof_pub, "preview_image": snap}] if (snap and prof_pub) else [],
            "cursors": {pid: cur} if cur else {},
            "card": None,
        }

    if tool_name == "assign_profile_proxy":
        pid = str(args["profile_id"])
        prof = _hook("_profile_brief", _profile_brief)(pid)
        if not prof:
            raise AgentError(f"环境不存在：{pid}")
        if prof["status"] == "running":
            raise AgentError("修改代理前请先关闭该浏览器窗口")
        mode_val = str(args.get("mode") or "direct")
        if mode_val == "direct":
            with db.session() as conn:
                conn.execute(
                    "UPDATE profiles SET proxy_id=NULL, "
                    "browser_timezone=CASE WHEN COALESCE(locale_auto, 1)=1 THEN '' ELSE browser_timezone END, "
                    "browser_language=CASE WHEN COALESCE(locale_auto, 1)=1 THEN '' ELSE browser_language END, "
                    "updated_at=? WHERE id=?",
                    (db.now(), pid),
                )
            _hook("upsert_window_memory", upsert_window_memory)(pid, append_recent="切换代理为直连模式")
            return {
                "result": {"mode": "direct", "profile_id": pid},
                "summary": "已切换为直连模式（跟随本机 IP）",
                "preview_image": None,
                "window_frames": [],
                "card": None,
            }
        raw_txt = str(args.get("proxy_text") or "").strip()
        parsed = proxy_parser.parse_proxy_text(raw_txt)
        enc_pw = encrypt(parsed["password"]) if parsed.get("password") else None
        probe = proxy_checker.check_proxy(
            parsed["protocol"],
            parsed["host"],
            parsed["port"],
            parsed["username"],
            enc_pw,
            channel=parsed.get("channel") or "ipinfo",
        )
        px_id = f"px_{uuid.uuid4().hex[:12]}"
        ts = db.now()
        px_name = parsed.get("name") or f"{parsed['host']}:{parsed['port']}"
        with db.session() as conn:
            conn.execute(
                "INSERT INTO proxies(id, name, protocol, host, port, username, password, exit_ip, country, timezone, latitude, longitude, latency_ms, status, last_checked_at, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    px_id, px_name, parsed["protocol"], parsed["host"], parsed["port"],
                    parsed.get("username"), enc_pw, probe.get("exit_ip"), probe.get("country"),
                    probe.get("timezone"), probe.get("latitude"), probe.get("longitude"),
                    probe.get("latency_ms"), probe.get("status", "unchecked"), ts, ts, ts,
                ),
            )
            tz_val = probe.get("timezone") or ""
            loc_val = geoip.locale_for_country(probe.get("country")) or ""
            conn.execute(
                "UPDATE profiles SET proxy_id=?, "
                "browser_timezone=CASE WHEN COALESCE(locale_auto, 1)=1 OR browser_timezone='' THEN ? ELSE browser_timezone END, "
                "browser_language=CASE WHEN COALESCE(locale_auto, 1)=1 OR browser_language='' THEN ? ELSE browser_language END, "
                "updated_at=? WHERE id=?",
                (px_id, tz_val, loc_val, ts, pid),
            )
        _hook("upsert_window_memory", upsert_window_memory)(pid, append_recent=f"绑定代理 {probe.get('exit_ip') or parsed['host']} ({probe.get('country') or ''})")
        return {
            "result": {"mode": "custom", "proxy_id": px_id, "exit_ip": probe.get("exit_ip"), "country": probe.get("country")},
            "summary": f"已绑定代理 {probe.get('exit_ip') or parsed['host']} ({probe.get('country') or ''})",
            "preview_image": None,
            "window_frames": [],
            "card": None,
        }

    if tool_name == "warmup_profile":
        pid = str(args["profile_id"])
        preset = str(args.get("preset") or "social_global")
        urls = bookmarks_warmup.WARMUP_PRESETS.get(preset, bookmarks_warmup.WARMUP_PRESETS["social_global"])[:3]
        pdir = _hook("_running_profile_dir", _running_profile_dir)(pid)
        rep = bookmarks_warmup.run_cookie_robot_on_directory(pdir, urls, dwell_seconds=1.2, scroll_rounds=1)
        ts = db.now()
        with db.session() as conn:
            conn.execute("UPDATE profiles SET cookie_robot_warmed_at=?, updated_at=? WHERE id=?", (ts, ts, pid))
        snap = _hook("_capture_preview_jpeg", _capture_preview_jpeg)(pid)
        _hook("upsert_window_memory", upsert_window_memory)(pid, append_recent=f"执行 Cookie Robot 养号 ({preset})")
        prof_pub = _strip_dir(_hook("_profile_brief", _profile_brief)(pid))
        return {
            "result": rep,
            "summary": f"已完成养号预热（访问 {rep['succeeded']}/{rep['visited_total']} 个站点）",
            "preview_image": snap,
            "window_frames": [{"profile": prof_pub, "preview_image": snap}] if (snap and prof_pub) else [],
            "card": None,
        }

    if tool_name == "run_browser_steps":
        from moltskin import browser_cli

        pid = str(args["profile_id"])
        steps = args.get("steps") if isinstance(args.get("steps"), list) else []
        pdir = _hook("_running_profile_dir", _running_profile_dir)(pid)
        live_view.live_manager.ensure_passive_ready(pid, pdir, wait_client_ms=120)

        class _LocalCDPClient:
            def list_pages(self, _pid: str) -> list[dict[str, Any]]:
                return cdp.list_pages(pdir)

            def new_page(self, _pid: str, url: str = "about:blank") -> dict[str, Any]:
                return cdp.new_page(pdir, url=url)

            def close_page(self, _pid: str, target_id: str) -> dict[str, Any]:
                return cdp.close_page(pdir, target_id)

            def navigate(self, _pid: str, url: str, **kw: Any) -> dict[str, Any]:
                return cdp.navigate(
                    pdir,
                    url,
                    target_id=str(kw.get("target_id") or ""),
                    wait_until=str(kw.get("wait_until") or "load"),
                    timeout=float(kw.get("timeout", 20.0)),
                )

            def snapshot(self, _pid: str, **kw: Any) -> dict[str, Any]:
                return cdp.snapshot(
                    pdir,
                    target_id=str(kw.get("target_id") or ""),
                    max_elements=int(kw.get("max_elements", 80)),
                    include_text=bool(kw.get("include_text", True)),
                )

            def click(self, _pid: str, selector: str | None = None, **kw: Any) -> dict[str, Any]:
                return cdp.click(
                    pdir,
                    selector=selector,
                    target_id=str(kw.get("target_id") or ""),
                    button=str(kw.get("button") or "left"),
                    click_count=int(kw.get("click_count", 1)),
                    humanize_input=bool(kw.get("humanize", True)),
                    speed=1.15,
                )

            def fill(self, _pid: str, selector: str, value: str, **kw: Any) -> dict[str, Any]:
                return cdp.fill(
                    pdir,
                    selector=selector,
                    value=value,
                    target_id=str(kw.get("target_id") or ""),
                    clear=bool(kw.get("clear", True)),
                    submit=bool(kw.get("submit", False)),
                    humanize_input=bool(kw.get("humanize", True)),
                    speed=1.15,
                )

            def hover(self, _pid: str, selector: str | None = None, **kw: Any) -> dict[str, Any]:
                return cdp.hover(
                    pdir,
                    selector=selector,
                    target_id=str(kw.get("target_id") or ""),
                    humanize_input=bool(kw.get("humanize", True)),
                    speed=1.15,
                )

            def press_key(self, _pid: str, key: str, **kw: Any) -> dict[str, Any]:
                return cdp.press_key(
                    pdir,
                    key,
                    target_id=str(kw.get("target_id") or ""),
                    humanize_input=bool(kw.get("humanize", True)),
                    speed=1.15,
                )

            def scroll(self, _pid: str, **kw: Any) -> dict[str, Any]:
                return cdp.scroll(
                    pdir,
                    delta_x=float(kw.get("delta_x", 0.0)),
                    delta_y=float(kw.get("delta_y", 600.0)),
                    target_id=str(kw.get("target_id") or ""),
                    humanize_input=bool(kw.get("humanize", True)),
                    speed=1.15,
                )

            def wait_for(self, _pid: str, **kw: Any) -> dict[str, Any]:
                return cdp.wait_for(
                    pdir,
                    selector=str(kw.get("selector") or ""),
                    text=str(kw.get("text") or ""),
                    url_contains=str(kw.get("url_contains") or ""),
                    timeout=float(kw.get("timeout", 15.0)),
                    target_id=str(kw.get("target_id") or ""),
                )

        sess = browser_cli.MoltskinBrowserSession(_LocalCDPClient(), profile_id=pid, pace=True)  # type: ignore[arg-type]
        try:
            rep = browser_cli.execute_steps(sess, steps)
        except browser_cli.BrowserCLIError as exc:
            raise AgentError(str(exc)) from exc

        snap = _hook("_capture_preview_jpeg", _capture_preview_jpeg)(pid)
        cur = live_view.live_manager.get_last_cursor(pid)
        prof_pub = _strip_dir(_hook("_profile_brief", _profile_brief)(pid))
        return {
            "result": rep,
            "summary": f"已批量执行 {rep['steps_executed']} 步网页动作",
            "preview_image": snap,
            "window_frames": [{"profile": prof_pub, "preview_image": snap}] if (snap and prof_pub) else [],
            "cursors": {pid: cur} if cur else {},
            "card": None,
        }

    raise AgentError(f"未知的工具调用：{tool_name}")


# ---------------------------------------------------------------------------
# Multi-Provider Streaming LLM Client (OpenAI-Compatible + Anthropic Messages)
# ---------------------------------------------------------------------------



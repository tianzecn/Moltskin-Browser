"""Per-window agent memory & persisted conversation thread history."""

from __future__ import annotations

from datetime import datetime
import json
import re
from typing import Any

from . import db, launcher, social_accounts


def _strip_dir(prof: dict[str, Any] | None) -> dict[str, Any] | None:
    if not prof:
        return None
    return {k: v for k, v in prof.items() if k != "user_data_dir"}


def _ordered_profiles_with_seq() -> list[dict[str, Any]]:
    _ensure_window_memory_schema()
    launcher.reap_stale()
    with db.session() as conn:
        rows = conn.execute(
            """
            SELECT p.id, p.name, p.status, p.headless, p.user_data_dir, p.remark,
                   p.social_platform, p.account_username, p.account_password, p.totp_secret,
                   p.cookie_robot_warmed_at,
                   g.name AS group_name,
                   px.exit_ip AS proxy_ip, px.country AS proxy_country,
                   m.persona AS mem_persona, m.sop_playbook AS mem_sop, m.facts_json AS mem_facts
            FROM profiles p
            LEFT JOIN groups g ON g.id = p.group_id
            LEFT JOIN proxies px ON px.id = p.proxy_id
            LEFT JOIN agent_window_memories m ON m.profile_id = p.id
            ORDER BY p.created_at ASC, p.id ASC
            """
        ).fetchall()
    out: list[dict[str, Any]] = []
    for idx, r in enumerate(rows, start=1):
        has_mem = bool(
            (r["mem_persona"] or "").strip()
            or (r["mem_sop"] or "").strip()
            or (r["mem_facts"] and r["mem_facts"] != "[]")
        )
        out.append(
            {
                "seq": idx,
                "id": r["id"],
                "name": r["name"],
                "status": r["status"],
                "headless": bool(r["headless"]),
                "user_data_dir": r["user_data_dir"],
                "group": r["group_name"] or "未分组",
                "social_platform": r["social_platform"] or "",
                "social_platforms": social_accounts.parse_platforms(r["social_platform"] or ""),
                "account_username": r["account_username"] or "",
                "has_password": bool(r["account_password"]),
                "has_totp": bool(r["totp_secret"]),
                "warmed": bool(r["cookie_robot_warmed_at"]),
                "has_memory": has_mem,
                "persona_brief": (r["mem_persona"] or "")[:80],
                "proxy": f"{r['proxy_ip']} ({r['proxy_country'] or ''})" if r["proxy_ip"] else "直连（跟随本机 IP）",
                "remark": r["remark"] or "",
            }
        )
    return out


def _profile_brief(profile_id: str) -> dict[str, Any] | None:
    if not profile_id:
        return None
    for item in _ordered_profiles_with_seq():
        if item["id"] == profile_id:
            return item
    return None

def _local_hhmm() -> str:
    return datetime.now().astimezone().strftime("%m-%d %H:%M")


_MEM_SCHEMA_CHECKED: set[str] = set()


def _ensure_window_memory_schema() -> None:
    with db.session() as conn:
        db_row = conn.execute("PRAGMA database_list").fetchone()
        db_key = str(db_row["file"] if db_row else "")
        if db_key and db_key in _MEM_SCHEMA_CHECKED:
            return
        cols = {r["name"] for r in conn.execute("PRAGMA table_info(agent_window_memories)")}
        if not cols:
            return
        for name, ddl in (
            ("sop_playbook", "TEXT NOT NULL DEFAULT ''"),
            ("sop_updated_at", "TEXT NOT NULL DEFAULT ''"),
            ("sop_runs_since", "INTEGER NOT NULL DEFAULT 0"),
        ):
            if name not in cols:
                conn.execute(f"ALTER TABLE agent_window_memories ADD COLUMN {name} {ddl}")
        if db_key:
            _MEM_SCHEMA_CHECKED.add(db_key)


def get_window_memory(profile_id: str) -> dict[str, Any]:
    _ensure_window_memory_schema()
    with db.session() as conn:
        row = conn.execute(
            "SELECT * FROM agent_window_memories WHERE profile_id=?", (profile_id,)
        ).fetchone()
    prof = _profile_brief(profile_id)
    if row is None:
        return {
            "profile_id": profile_id,
            "profile": _strip_dir(prof),
            "persona": "",
            "sop_playbook": "",
            "sop_updated_at": "",
            "sop_runs_since": 0,
            "facts": [],
            "recent": [],
            "last_url": "",
            "updated_at": None,
        }
    try:
        facts = json.loads(row["facts_json"] or "[]")
    except Exception:  # noqa: BLE001
        facts = []
    try:
        recent = json.loads(row["recent_json"] or "[]")
    except Exception:  # noqa: BLE001
        recent = []
    row_keys = set(row.keys())
    return {
        "profile_id": profile_id,
        "profile": _strip_dir(prof),
        "persona": row["persona"] or "",
        "sop_playbook": (row["sop_playbook"] or "") if "sop_playbook" in row_keys else "",
        "sop_updated_at": (row["sop_updated_at"] or "") if "sop_updated_at" in row_keys else "",
        "sop_runs_since": int(row["sop_runs_since"] or 0) if "sop_runs_since" in row_keys else 0,
        "facts": facts if isinstance(facts, list) else [],
        "recent": recent if isinstance(recent, list) else [],
        "last_url": row["last_url"] or "",
        "updated_at": row["updated_at"],
    }


def list_window_memories() -> list[dict[str, Any]]:
    _ensure_window_memory_schema()
    profiles = _ordered_profiles_with_seq()
    with db.session() as conn:
        rows = conn.execute("SELECT * FROM agent_window_memories").fetchall()
    by_pid = {r["profile_id"]: r for r in rows}
    out: list[dict[str, Any]] = []
    for prof in profiles:
        pid = prof["id"]
        row = by_pid.get(pid)
        facts: list[dict[str, str]] = []
        recent: list[str] = []
        persona = ""
        sop_playbook = ""
        sop_updated_at = ""
        sop_runs_since = 0
        last_url = ""
        updated_at = None
        if row is not None:
            rkeys = set(row.keys())
            persona = row["persona"] or ""
            sop_playbook = (row["sop_playbook"] or "") if "sop_playbook" in rkeys else ""
            sop_updated_at = (row["sop_updated_at"] or "") if "sop_updated_at" in rkeys else ""
            sop_runs_since = int(row["sop_runs_since"] or 0) if "sop_runs_since" in rkeys else 0
            last_url = row["last_url"] or ""
            updated_at = row["updated_at"]
            try:
                facts = json.loads(row["facts_json"] or "[]")
            except Exception:  # noqa: BLE001
                facts = []
            try:
                recent = json.loads(row["recent_json"] or "[]")
            except Exception:  # noqa: BLE001
                recent = []
        out.append(
            {
                "profile_id": pid,
                "profile": _strip_dir(prof),
                "persona": persona,
                "sop_playbook": sop_playbook,
                "sop_updated_at": sop_updated_at,
                "sop_runs_since": sop_runs_since,
                "facts": facts,
                "recent": recent,
                "last_url": last_url,
                "updated_at": updated_at,
                "has_memory": bool(persona or sop_playbook or facts or recent),
            }
        )
    return out


def upsert_window_memory(
    profile_id: str,
    *,
    persona: str | None = None,
    sop_playbook: str | None = None,
    sop_updated_at: str | None = None,
    sop_runs_since: int | None = None,
    facts: list[dict[str, str]] | None = None,
    fact_key: str = "",
    fact_value: str = "",
    append_recent: str = "",
    last_url: str | None = None,
) -> dict[str, Any]:
    _ensure_window_memory_schema()
    current = get_window_memory(profile_id)
    if current["profile"] is None:
        raise ValueError(f"环境不存在：{profile_id}")

    ts = db.now()
    next_persona = current["persona"] if persona is None else str(persona).strip()[:800]
    if sop_playbook is None:
        next_sop = current["sop_playbook"]
        next_sop_ts = current["sop_updated_at"] if sop_updated_at is None else str(sop_updated_at)
        next_sop_runs = current["sop_runs_since"] if sop_runs_since is None else max(0, int(sop_runs_since))
    else:
        next_sop = str(sop_playbook).strip()[:1200]
        next_sop_ts = (ts if next_sop else "") if sop_updated_at is None else str(sop_updated_at)
        next_sop_runs = 0 if sop_runs_since is None else max(0, int(sop_runs_since))

    next_facts: list[dict[str, str]]
    if facts is not None:
        next_facts = [
            {"key": str(f.get("key") or "").strip()[:40], "value": str(f.get("value") or "").strip()[:240]}
            for f in facts
            if str(f.get("key") or "").strip() and str(f.get("value") or "").strip()
        ][:25]
    else:
        next_facts = list(current["facts"])

    k_clean = fact_key.strip()[:40]
    v_clean = fact_value.strip()[:240]
    if k_clean:
        replaced = False
        for item in next_facts:
            if item.get("key", "").lower() == k_clean.lower():
                if v_clean:
                    item["value"] = v_clean
                else:
                    next_facts.remove(item)
                replaced = True
                break
        if not replaced and v_clean:
            next_facts.append({"key": k_clean, "value": v_clean})
        next_facts = next_facts[-25:]

    next_recent = list(current["recent"])
    if append_recent.strip():
        entry = f"[{_local_hhmm()}] {append_recent.strip()[:160]}"
        if not next_recent or next_recent[-1] != entry:
            next_recent.append(entry)
        next_recent = next_recent[-12:]

    next_url = current["last_url"] if last_url is None else str(last_url).strip()[:500]

    with db.session() as conn:
        conn.execute(
            """
            INSERT INTO agent_window_memories(
              profile_id, persona, sop_playbook, sop_updated_at, sop_runs_since,
              facts_json, recent_json, last_url, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(profile_id) DO UPDATE SET
              persona = excluded.persona,
              sop_playbook = excluded.sop_playbook,
              sop_updated_at = excluded.sop_updated_at,
              sop_runs_since = excluded.sop_runs_since,
              facts_json = excluded.facts_json,
              recent_json = excluded.recent_json,
              last_url = excluded.last_url,
              updated_at = excluded.updated_at
            """,
            (
                profile_id,
                next_persona,
                next_sop,
                next_sop_ts,
                next_sop_runs,
                json.dumps(next_facts, ensure_ascii=False),
                json.dumps(next_recent, ensure_ascii=False),
                next_url,
                ts,
            ),
        )
    return get_window_memory(profile_id)


def clear_window_memory(profile_id: str) -> dict[str, Any]:
    with db.session() as conn:
        conn.execute("DELETE FROM agent_window_memories WHERE profile_id=?", (profile_id,))
    return {"profile_id": profile_id, "cleared": True}


# ---------------------------------------------------------------------------
# Persistent Conversation Threads (`agent_threads`)
# ---------------------------------------------------------------------------

_TITLE_FILLER_PREFIX_RE = re.compile(
    r"^(?:(?:嗯|呃|啊|哦|那个|你好|嗨|请问|麻烦|拜托)[，,、。！!\s]+|"
    r"(?:请实际执行这一轮|请执行这一轮|请帮我|麻烦帮我|请你帮我|都给我|都帮我|帮我|给我|请你|请)\s*)+"
)
_WINDOW_SPOKEN_RE = re.compile(r"^(\d+\s*个窗口)呢[，,、\s]*(?:就是)?\s*(?:都给我|给我|都帮我|帮我)?\s*")
_GENERIC_GREETINGS = {"你好", "您好", "hi", "hello", "在吗", "测试", "test"}


def _clean_auto_title(raw_text: str, max_len: int = 44) -> str:
    s = re.sub(r"\s+", " ", (raw_text or "").strip())
    s = re.sub(r"^(?:@#?\d+\s*\S+\s*)+", "", s).strip()
    for _ in range(3):
        nxt = _TITLE_FILLER_PREFIX_RE.sub("", s).strip()
        nxt = _WINDOW_SPOKEN_RE.sub(r"\1", nxt).strip()
        if nxt == s:
            break
        s = nxt
    s = re.sub(r"[，,]\s*然后(?=.{4,})", "，", s)
    s = re.sub(r"[，,]\s*(?:最后告诉我结果怎么样|我看一下|我看看|看看结果)[。！？!?]*$", "", s)
    s = s.strip(" ，,、。；;：:")
    if not s:
        return "新对话"
    # Prefer a crisp first sentence if it lands within a natural title length
    for sep in ("。", "！", "!", "？", "?"):
        idx = s.find(sep)
        if 6 <= idx <= max_len:
            s = s[:idx].strip(" ，,、；;")
            break
    if len(s) <= max_len:
        return s
    # Cut cleanly at a clause boundary near max_len instead of mid-phrase when possible
    window = s[: max_len + 1]
    best_cut = -1
    for sep in ("，", ",", "；", ";", "—"):
        pos = window.rfind(sep)
        if pos >= 18:
            best_cut = max(best_cut, pos)
    if best_cut >= 18:
        return s[:best_cut].rstrip(" ，,、；;")
    return s[: max_len - 1].rstrip(" ，,、；;") + "…"


def _clean_markdown_snippet(raw_text: str, max_len: int = 76) -> str:
    """First meaningful line of a markdown reply; label-only lines ("当前进度：") merge with the next line."""
    if not raw_text:
        return ""
    cleaned = re.sub(r"```[\s\S]*?```", " ", raw_text)
    label = ""
    for raw_line in cleaned.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("|") or line.startswith("---") or line.startswith("> [!"):
            continue
        line = re.sub(r"^#{1,6}\s+", "", line)
        line = re.sub(r"^[-*•]\s+", "", line)
        line = re.sub(r"\*\*([^*]+)\*\*", r"\1", line)
        line = re.sub(r"`([^`]+)`", r"\1", line)
        line = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", line)
        line = re.sub(r"\s+", " ", line).strip()
        if len(line) < 3:
            continue
        if re.search(r"[:：]$", line) and len(line) <= 24:
            # Heading/label with no body yet (e.g. "当前进度与阻塞点:") — keep it as a prefix.
            label = line.rstrip(":： ")
            continue
        if label:
            line = f"{label}：{line}"
        return line if len(line) <= max_len else line[: max_len - 1].rstrip() + "…"
    return ""


def _summarize_thread_row(row: Any) -> dict[str, Any] | None:
    keys = set(row.keys())
    pinned = bool(row["pinned"]) if "pinned" in keys else False
    title_custom = bool(row["title_custom"]) if "title_custom" in keys else False
    try:
        scope_raw = json.loads(row["scope_profiles"] or "[]")
    except Exception:  # noqa: BLE001
        scope_raw = []
    scope: list[str] = [p for p in scope_raw if isinstance(p, str) and p] if isinstance(scope_raw, list) else []

    try:
        ui_events = json.loads(row["ui_events_json"] or "[]") if "ui_events_json" in keys else []
    except Exception:  # noqa: BLE001
        ui_events = []
    if not isinstance(ui_events, list):
        ui_events = []

    try:
        messages = json.loads(row["messages_json"] or "[]") if "messages_json" in keys else []
    except Exception:  # noqa: BLE001
        messages = []
    if not isinstance(messages, list):
        messages = []

    user_texts: list[str] = []
    bot_texts: list[str] = []
    has_steps = False
    for ev in ui_events:
        if not isinstance(ev, dict):
            continue
        ev_type = ev.get("type")
        if ev_type == "user":
            txt = str(ev.get("text") or "").strip()
            if txt:
                user_texts.append(txt)
            for pid in ev.get("pinned") or []:
                if isinstance(pid, str) and pid and pid not in scope and len(scope) < 12:
                    scope.append(pid)
        elif ev_type == "bot_text":
            txt = str(ev.get("text") or "").strip()
            if txt:
                bot_texts.append(txt)
        elif ev_type in ("step", "card"):
            has_steps = True

    if not user_texts and messages:
        for m in messages:
            if isinstance(m, dict) and m.get("role") == "user" and isinstance(m.get("content"), str):
                txt = m["content"].strip()
                if txt:
                    user_texts.append(txt)
    if not bot_texts and messages:
        for m in messages:
            if isinstance(m, dict) and m.get("role") == "assistant" and isinstance(m.get("content"), str):
                txt = m["content"].strip()
                if txt:
                    bot_texts.append(txt)

    raw_title = str(row["title"] or "").strip() or "新对话"
    max_user_len = max((len(t) for t in user_texts), default=0)

    # Filter out aborted single-keystroke / empty ghost threads that have no reply and no custom state
    if (
        not pinned
        and not title_custom
        and raw_title == "新对话"
        and not bot_texts
        and not has_steps
        and max_user_len <= 2
    ):
        return None

    display_title = raw_title
    needs_rederive = (
        not title_custom
        and user_texts
        and (
            raw_title == "新对话"
            or raw_title.endswith("…")
            or bool(_TITLE_FILLER_PREFIX_RE.match(raw_title))
        )
    )
    if needs_rederive:
        # Pick first substantive non-greeting, non-numeric user prompt
        chosen = next(
            (
                t
                for t in user_texts
                if len(t) >= 3 and not t.isdigit() and t.lower() not in _GENERIC_GREETINGS
            ),
            user_texts[0],
        )
        derived = _clean_auto_title(chosen)
        if derived and derived != "新对话":
            display_title = derived

    preview = ""
    for bt in reversed(bot_texts):
        cand = _clean_markdown_snippet(bt)
        if cand and cand != display_title and not cand.startswith(("你好。需要我做什么", "您好，需要我做什么")):
            preview = cand
            break

    search_blob = " ".join(user_texts[:6])[:260]
    return {
        "id": row["id"],
        "title": display_title,
        "title_custom": title_custom,
        "pinned": pinned,
        "turn_count": len(user_texts),
        "preview": preview,
        "search_text": search_blob,
        "scope_profiles": scope,
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def list_agent_threads(limit: int = 50) -> list[dict[str, Any]]:
    with db.session() as conn:
        rows = conn.execute(
            """
            SELECT id, title, title_custom, pinned, scope_profiles, messages_json, ui_events_json, created_at, updated_at
            FROM agent_threads
            ORDER BY pinned DESC, updated_at DESC
            LIMIT ?
            """,
            (max(1, min(limit, 100)),),
        ).fetchall()
    out: list[dict[str, Any]] = []
    for r in rows:
        item = _summarize_thread_row(r)
        if item is not None:
            out.append(item)
    return out


def get_agent_thread(thread_id: str) -> dict[str, Any] | None:
    with db.session() as conn:
        row = conn.execute("SELECT * FROM agent_threads WHERE id=?", (thread_id,)).fetchone()
    if row is None:
        return None
    summary = _summarize_thread_row(row)
    try:
        scope = json.loads(row["scope_profiles"] or "[]")
    except Exception:  # noqa: BLE001
        scope = []
    try:
        ui_events = json.loads(row["ui_events_json"] or "[]")
    except Exception:  # noqa: BLE001
        ui_events = []
    return {
        "id": row["id"],
        "title": summary["title"] if summary else (row["title"] or "新对话"),
        "title_custom": bool(row["title_custom"]) if "title_custom" in row.keys() else False,
        "pinned": bool(row["pinned"]) if "pinned" in row.keys() else False,
        "scope_profiles": scope if isinstance(scope, list) else [],
        "ui_events": ui_events if isinstance(ui_events, list) else [],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def update_agent_thread(
    thread_id: str,
    *,
    title: str | None = None,
    pinned: bool | None = None,
) -> dict[str, Any] | None:
    updates: list[str] = []
    params: list[Any] = []
    clean_title: str | None = None
    if title is not None:
        clean_title = re.sub(r"\s+", " ", str(title)).strip()[:60]
        if not clean_title:
            raise ValueError("对话标题不能为空")
        updates.extend(["title=?", "title_custom=1"])
        params.append(clean_title)
    if pinned is not None:
        updates.append("pinned=?")
        params.append(1 if pinned else 0)
    if not updates:
        return get_agent_thread(thread_id)

    with db.session() as conn:
        cur = conn.execute(
            f"UPDATE agent_threads SET {', '.join(updates)} WHERE id=?",
            (*params, thread_id),
        )
        if cur.rowcount == 0:
            return None
        row = conn.execute("SELECT * FROM agent_threads WHERE id=?", (thread_id,)).fetchone()

    if clean_title is not None:
        from . import agent as _agent

        _agent.orchestrator.update_cached_session_title(thread_id, clean_title, custom=True)
    return _summarize_thread_row(row) if row is not None else None


def delete_agent_thread(thread_id: str) -> dict[str, Any]:
    with db.session() as conn:
        conn.execute("DELETE FROM agent_threads WHERE id=?", (thread_id,))
    from . import agent as _agent

    _agent.orchestrator.drop_cached_session(thread_id)
    return {"id": thread_id, "deleted": True}


# ---------------------------------------------------------------------------
# Tool Specifications for Multi-Window & Memory-Aware DeepSeek Agent
# ---------------------------------------------------------------------------


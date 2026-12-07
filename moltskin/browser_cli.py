"""Code-driven CLI & batch runtime for external AI agents (Claude Code, Codex, Antigravity, Cursor).

Design inspired by ego(lite)'s token-efficient heredoc + snapshot/@ref workflow,
extended with Moltskin's multi-profile isolation, per-profile proxy, and multi-version
open-source Chromium kernels (159 / 158 / 156). Completely decoupled from Moltskin's
built-in AI Agent (`/api/v1/agent/*`) so external and built-in agents never conflict.
"""

from __future__ import annotations

import argparse
import base64
import json
from pathlib import Path
import random
import re
import stat
import subprocess
import sys
import tempfile
import time
from typing import Any
from urllib.parse import urlparse

from moltskin.client import MoltskinClient, MoltskinError, detect_caller_agent

ROOT = Path(__file__).resolve().parents[1]
SKILL_SOURCE_DIR = ROOT / "skills" / "moltskin-browser"

_REF_RE = re.compile(r"^@e?(\d+)$")

_TRANSIENT_CODES = {
    "ELEMENT_NOT_FOUND",
    "ELEMENT_DETACHED",
    "ELEMENT_NOT_VISIBLE",
    "NODE_NOT_FOUND",
    "EXECUTION_CONTEXT_DESTROYED",
    "TARGET_BUSY",
    "TIMEOUT",
    "SNAPSHOT_UNAVAILABLE",
}

_TRANSIENT_HTTP_STATUSES = {408, 429, 502, 503, 504}


class BrowserCLIError(RuntimeError):
    """Structured error with transient vs. permanent classification."""

    def __init__(self, code: str, message: str, *, transient: bool = False):
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message
        self.transient = transient


API_SCHEMA: dict[str, dict[str, str]] = {
    "profiles": {
        "list_profiles()": "List isolated Moltskin profiles (id, name, running, proxy, kernel_version).",
        "use_profile(name_or_id, create=True, kernel='', proxy='', os_family='auto')": (
            "Select (or create) and launch an isolated profile. Never touches built-in Agent state."
        ),
        "stop_profile(profile_id=None)": "Stop the active or specified profile.",
    },
    "tabs": {
        "list_tabs()": "List open tabs in the active profile.",
        "open_or_reuse_tab(url, wait=True, timeout=20.0)": (
            "Reuse an existing tab matching url/origin (or about:blank), or open a new tab and navigate."
        ),
        "new_tab(url='about:blank')": "Open a new tab and make it active.",
        "use_tab(target_id)": "Switch active tab handle by target_id.",
        "close_tab(target_id=None)": "Close the active or specified tab.",
    },
    "inspect": {
        "snapshot_text(max_elements=80, include_text=True, text_limit=2400)": (
            "Return a compact, token-efficient page digest with @1/@2/... interactive element refs."
        ),
        "js(expression, isolated=True, await_promise=True)": (
            "Evaluate JavaScript in the active tab (defaults to isolated world to avoid main-world probes)."
        ),
        "screenshot(path=None, full_page=False)": "Save PNG screenshot to disk and return the file path.",
    },
    "interact": {
        "click(target, button='left', click_count=1, humanize=True, retries=3)": (
            "Click @N, loc=css:..., loc=text:..., loc=role:..., loc=href:..., or CSS selector."
        ),
        "fill(target, value, clear=True, submit=False, humanize=True, retries=3)": (
            "Fill input/textarea resolved via @N, loc=..., or CSS selector."
        ),
        "hover(target, humanize=True, retries=2)": "Hover over target element.",
        "press(key, humanize=True)": "Press keyboard key (e.g. 'Enter', 'Escape', 'Tab').",
        "scroll(delta_y=600, delta_x=0, humanize=True)": "Scroll the active page.",
        "wait_for(selector=None, text=None, url_contains=None, timeout=15.0)": (
            "Wait until selector, visible text, or URL substring appears."
        ),
        "wait_for_human(reason='请完成人工验证', url_contains=None, selector=None, text=None, timeout=180.0)": (
            "Notify user to handle 2FA/login/CAPTCHA in the visible window and auto-resume once condition is met."
        ),
    },
    "util": {
        "log(*args)": "Print structured message to stdout.",
        "help(topic='')": "Print API reference (topics: profiles, tabs, inspect, interact, util).",
        "sleep(seconds)": "Pause briefly between steps.",
    },
}


def format_api_help(topic: str = "") -> str:
    topic_norm = (topic or "").strip().lower()
    if topic_norm and topic_norm in API_SCHEMA:
        sections = {topic_norm: API_SCHEMA[topic_norm]}
    else:
        sections = API_SCHEMA
    lines = ["Moltskin Browser Batch API (stdin heredoc helpers):"]
    for sec, entries in sections.items():
        lines.append(f"\n[{sec}]")
        for sig, desc in entries.items():
            lines.append(f"  {sig}")
            lines.append(f"    {desc}")
    lines.append(
        "\nTarget locators: @1 (from snapshot_text), loc=css:..., loc=text:..., "
        "loc=role:button:Submit, loc=href:..., or raw CSS selector."
    )
    return "\n".join(lines)


def _is_transient_error(exc: Exception) -> bool:
    if isinstance(exc, BrowserCLIError):
        return exc.transient
    if isinstance(exc, MoltskinError):
        if exc.status in _TRANSIENT_HTTP_STATUSES:
            return True
        code = (exc.code or "").upper()
        if code in _TRANSIENT_CODES:
            return True
        msg = (exc.message or "").lower()
        return any(
            kw in msg
            for kw in (
                "not found",
                "detached",
                "not visible",
                "timed out",
                "timeout",
                "context was destroyed",
                "temporarily unavailable",
            )
        )
    return False


def _normalize_url_match(url_a: str, url_b: str) -> bool:
    if not url_a or not url_b:
        return False
    if url_a.rstrip("/") == url_b.rstrip("/"):
        return True
    pa, pb = urlparse(url_a), urlparse(url_b)
    if pa.scheme and pb.scheme and pa.netloc and pa.netloc == pb.netloc:
        if (pa.path or "/").rstrip("/") == (pb.path or "/").rstrip("/"):
            return True
    return False


class MoltskinBrowserSession:
    """Stateful helper exposed to heredoc scripts, backed by MoltskinClient."""

    def __init__(
        self,
        client: MoltskinClient,
        *,
        profile_id: str = "",
        target_id: str = "",
        pace: bool = True,
        output_stream: Any = None,
    ):
        self.client = client
        self.active_profile_id = profile_id
        self.active_target_id = target_id
        self.pace = pace
        self._last_action_at: float = 0.0
        self._refs: dict[str, dict[str, Any]] = {}
        self._last_snapshot: dict[str, Any] | None = None
        self._out = output_stream if output_stream is not None else sys.stdout

    def _pace_before_action(self) -> None:
        if not self.pace:
            return
        now = time.monotonic()
        if self._last_action_at > 0:
            target_gap = random.uniform(0.25, 0.72)
            elapsed = now - self._last_action_at
            if elapsed < target_gap:
                time.sleep(target_gap - elapsed)
        self._last_action_at = time.monotonic()

    def set_pace(self, enabled: bool) -> bool:
        self.pace = bool(enabled)
        return self.pace

    def _require_profile(self) -> str:
        if not self.active_profile_id:
            raise BrowserCLIError(
                "NO_ACTIVE_PROFILE",
                "No active profile selected. Call use_profile('name-or-id') or pass --profile.",
                transient=False,
            )
        return self.active_profile_id

    # ---- Profiles -----------------------------------------------------------

    def list_profiles(self) -> list[dict[str, Any]]:
        profiles = self.client.list_profiles()
        result: list[dict[str, Any]] = []
        for p in profiles:
            result.append(
                {
                    "id": p.get("id", ""),
                    "name": p.get("name", ""),
                    "running": bool(p.get("running", False)),
                    "proxy_id": p.get("proxy_id") or "",
                    "kernel_version": (p.get("fingerprint") or {}).get("chromium_kernel_version", "")
                    if isinstance(p.get("fingerprint"), dict)
                    else p.get("chromium_kernel_version", ""),
                }
            )
        return result

    def use_profile(
        self,
        name_or_id: str,
        *,
        create: bool = True,
        kernel: str = "",
        proxy: str = "",
        os_family: str = "auto",
        background: bool = True,
    ) -> dict[str, Any]:
        needle = (name_or_id or "").strip()
        if not needle:
            raise BrowserCLIError("INVALID_PROFILE", "Profile name or id must not be empty.", transient=False)

        profiles = self.client.list_profiles()
        matched: dict[str, Any] | None = None
        for p in profiles:
            if p.get("id") == needle or p.get("name") == needle:
                matched = p
                break
        if matched is None:
            lower = needle.lower()
            for p in profiles:
                if str(p.get("name") or "").lower() == lower:
                    matched = p
                    break

        if matched is None:
            if not create:
                raise BrowserCLIError(
                    "PROFILE_NOT_FOUND",
                    f"Profile '{needle}' not found (pass create=True to auto-create).",
                    transient=False,
                )
            create_kwargs: dict[str, Any] = {"name": needle}
            if os_family and os_family != "auto":
                create_kwargs["os_family"] = os_family
            if kernel:
                create_kwargs["chromium_kernel_version"] = kernel
            if proxy:
                create_kwargs["proxy_url"] = proxy
            matched = self.client.create_profile(**create_kwargs)

        pid = str(matched["id"])
        st = self.client.status(pid)
        is_running = bool(st.get("running")) or str(st.get("status") or "").lower() in ("running", "starting")
        if not is_running:
            try:
                self.client.launch(pid, background=background)
            except BrowserCLIError as exc:
                if exc.code != "PROFILE_LOCKED":
                    raise
        self.active_profile_id = pid
        self.active_target_id = ""
        self._refs.clear()
        return {"id": pid, "name": matched.get("name", needle), "running": True}

    def stop_profile(self, profile_id: str | None = None) -> dict[str, Any]:
        pid = profile_id or self._require_profile()
        res = self.client.stop(pid)
        if pid == self.active_profile_id:
            self.active_target_id = ""
            self._refs.clear()
        return res

    # ---- Tabs ---------------------------------------------------------------

    def list_tabs(self) -> list[dict[str, Any]]:
        pid = self._require_profile()
        return self.client.list_pages(pid)

    def use_tab(self, target_id: str) -> str:
        self.active_target_id = target_id
        self._refs.clear()
        return target_id

    def new_tab(self, url: str = "about:blank") -> dict[str, Any]:
        pid = self._require_profile()
        tab = self.client.new_page(pid, url=url)
        self.active_target_id = str(tab.get("target_id") or tab.get("id") or "")
        self._refs.clear()
        return tab

    def close_tab(self, target_id: str | None = None) -> dict[str, Any]:
        pid = self._require_profile()
        tid = target_id or self.active_target_id
        if not tid:
            raise BrowserCLIError("NO_ACTIVE_TAB", "No target_id specified or active.", transient=False)
        res = self.client.close_page(pid, tid)
        if tid == self.active_target_id:
            self.active_target_id = ""
            self._refs.clear()
        return res

    def open_or_reuse_tab(self, url: str, *, wait: bool = True, timeout: float = 20.0) -> dict[str, Any]:
        pid = self._require_profile()
        tabs = self.client.list_pages(pid)
        reused: dict[str, Any] | None = None
        blank_tab: dict[str, Any] | None = None
        for t in tabs:
            t_url = str(t.get("url") or "")
            if _normalize_url_match(t_url, url):
                reused = t
                break
            if t_url in ("", "about:blank", "chrome://newtab/", "chrome://new-tab-page/") and blank_tab is None:
                blank_tab = t

        if reused is not None:
            tid = str(reused.get("target_id") or reused.get("id") or "")
            reused_url = str(reused.get("url") or "")
            self.active_target_id = tid
            if reused_url.rstrip("/") != url.rstrip("/"):
                nav = self.client.navigate(pid, url, target_id=tid, wait_until="load" if wait else "none", timeout=timeout)
                self._refs.clear()
                if isinstance(nav, dict):
                    return {**nav, "reused": True, "navigated": True, "previous_url": reused_url}
                return {"target_id": tid, "url": url, "reused": True, "navigated": True, "previous_url": reused_url}
            return {
                "target_id": tid,
                "url": reused_url or url,
                "title": reused.get("title", ""),
                "reused": True,
                "navigated": False,
                "previous_url": "",
            }

        if blank_tab is not None:
            tid = str(blank_tab.get("target_id") or blank_tab.get("id") or "")
            self.active_target_id = tid
            nav = self.client.navigate(pid, url, target_id=tid, wait_until="load" if wait else "none", timeout=timeout)
            self._refs.clear()
            return nav

        tab = self.client.new_page(pid, url="about:blank")
        tid = str(tab.get("target_id") or tab.get("id") or "")
        self.active_target_id = tid
        nav = self.client.navigate(pid, url, target_id=tid, wait_until="load" if wait else "none", timeout=timeout)
        self._refs.clear()
        return nav

    def capture_network_json(
        self,
        url: str,
        url_patterns: list[str] | tuple[str, ...],
        *,
        timeout: float = 8.0,
        min_captures: int = 1,
        max_captures: int = 6,
        settle_seconds: float = 0.35,
    ) -> dict[str, Any]:
        pid = self._require_profile()
        tabs = self.client.list_pages(pid)
        chosen_tid = ""
        for t in tabs:
            t_url = str(t.get("url") or "")
            if _normalize_url_match(t_url, url):
                chosen_tid = str(t.get("target_id") or t.get("id") or "")
                break
        if not chosen_tid:
            for t in tabs:
                t_url = str(t.get("url") or "")
                if t_url in ("", "about:blank", "chrome://newtab/", "chrome://new-tab-page/"):
                    chosen_tid = str(t.get("target_id") or t.get("id") or "")
                    break
        if not chosen_tid:
            tab = self.client.new_page(pid, url="about:blank")
            chosen_tid = str(tab.get("target_id") or tab.get("id") or "")
        self.active_target_id = chosen_tid
        self._refs.clear()
        return self.client.capture_network_json(
            pid,
            url,
            url_patterns,
            target_id=chosen_tid,
            timeout=timeout,
            min_captures=min_captures,
            max_captures=max_captures,
            settle_seconds=settle_seconds,
        )

    # ---- Snapshot & Element Resolver ---------------------------------------

    def snapshot_text(
        self,
        *,
        max_elements: int = 80,
        include_text: bool = True,
        text_limit: int = 2400,
    ) -> str:
        pid = self._require_profile()
        data = self.client.snapshot(
            pid,
            target_id=self.active_target_id,
            max_elements=max_elements,
            include_text=include_text,
        )
        if data.get("target_id"):
            self.active_target_id = str(data["target_id"])
        self._last_snapshot = data
        self._refs.clear()

        url = str(data.get("url") or "")
        title = str(data.get("title") or "")
        elements = data.get("elements") or []
        lines = [f"URL: {url}", f"Title: {title}", f"Tab: {self.active_target_id}"]

        if elements:
            lines.append("\nInteractive elements:")
            for idx, el in enumerate(elements, start=1):
                ref = f"@{idx}"
                self._refs[ref] = el
                tag = str(el.get("tag") or "el")
                role = str(el.get("role") or "")
                kind = f"{tag}[{role}]" if role and role != tag else tag
                if el.get("type"):
                    kind += f"({el['type']})"
                label = str(el.get("label") or "").replace("\n", " ").strip()
                parts = [f"  {ref} {kind}"]
                if label:
                    parts.append(f'"{label[:90]}"')
                if el.get("value"):
                    parts.append(f'val="{str(el["value"])[:40]}"')
                if el.get("href"):
                    parts.append(f'href="{str(el["href"])[:80]}"')
                if el.get("disabled"):
                    parts.append("[disabled]")
                lines.append(" ".join(parts))

        if include_text and data.get("text"):
            body = str(data["text"]).strip()
            if len(body) > text_limit:
                body = body[:text_limit].rstrip() + "\n... [truncated]"
            lines.append("\nPage text:\n" + body)

        return "\n".join(lines)

    def resolve_target(self, target: str) -> str:
        raw = (target or "").strip()
        if not raw:
            raise BrowserCLIError("INVALID_LOCATOR", "Target locator must not be empty.", transient=False)

        m = _REF_RE.match(raw)
        if m:
            norm_ref = f"@{m.group(1)}"
            el = self._refs.get(norm_ref)
            if not el:
                raise BrowserCLIError(
                    "INVALID_REF",
                    f"Unknown ref '{raw}'. Call snapshot_text() first to refresh @N refs.",
                    transient=False,
                )
            sel = str(el.get("selector") or "")
            if not sel:
                raise BrowserCLIError("INVALID_REF", f"Ref '{raw}' has no CSS selector.", transient=False)
            return sel

        if raw.startswith("loc=css:"):
            return raw[len("loc=css:") :].strip()

        if raw.startswith("loc=href:"):
            needle = raw[len("loc=href:") :].strip()
            for el in self._refs.values():
                if needle and needle in str(el.get("href") or ""):
                    return str(el["selector"])
            escaped = needle.replace('"', '\\"')
            return f'a[href*="{escaped}"]'

        if raw.startswith("loc=text:"):
            needle = raw[len("loc=text:") :].strip().lower()
            for el in self._refs.values():
                if needle and needle in str(el.get("label") or "").lower():
                    return str(el["selector"])
            raise BrowserCLIError(
                "ELEMENT_NOT_FOUND",
                f"No element matching '{raw}' in latest snapshot. Refresh with snapshot_text().",
                transient=True,
            )

        if raw.startswith("loc=role:"):
            rest = raw[len("loc=role:") :].strip()
            role_part, _, label_part = rest.partition(":")
            role_l = role_part.strip().lower()
            label_l = label_part.strip().lower()
            for el in self._refs.values():
                el_role = str(el.get("role") or el.get("tag") or "").lower()
                el_label = str(el.get("label") or "").lower()
                if el_role == role_l and (not label_l or label_l in el_label):
                    return str(el["selector"])
            raise BrowserCLIError(
                "ELEMENT_NOT_FOUND",
                f"No element matching '{raw}' in latest snapshot.",
                transient=True,
            )

        return raw

    def _with_retry(self, fn: Any, *, retries: int = 3) -> Any:
        attempts = max(1, int(retries))
        last_err: Exception | None = None
        for attempt in range(attempts):
            try:
                return fn()
            except Exception as exc:  # noqa: BLE001
                last_err = exc
                if attempt + 1 >= attempts or not _is_transient_error(exc):
                    raise
                time.sleep(0.35 * (attempt + 1))
        if last_err is not None:
            raise last_err
        return None

    # ---- Interactions -------------------------------------------------------

    def click(
        self,
        target: str,
        *,
        button: str = "left",
        click_count: int = 1,
        humanize: bool = True,
        retries: int = 3,
    ) -> dict[str, Any]:
        pid = self._require_profile()
        self._pace_before_action()

        def _do() -> dict[str, Any]:
            sel = self.resolve_target(target)
            return self.client.click(
                pid,
                selector=sel,
                target_id=self.active_target_id,
                button=button,
                click_count=click_count,
                humanize=humanize,
            )

        res = self._with_retry(_do, retries=retries)
        self._last_action_at = time.monotonic()
        return res

    def fill(
        self,
        target: str,
        value: str,
        *,
        clear: bool = True,
        submit: bool = False,
        humanize: bool = True,
        retries: int = 3,
    ) -> dict[str, Any]:
        pid = self._require_profile()
        self._pace_before_action()

        def _do() -> dict[str, Any]:
            sel = self.resolve_target(target)
            return self.client.fill(
                pid,
                selector=sel,
                value=value,
                target_id=self.active_target_id,
                clear=clear,
                submit=submit,
                humanize=humanize,
            )

        res = self._with_retry(_do, retries=retries)
        self._last_action_at = time.monotonic()
        return res

    def hover(self, target: str, *, humanize: bool = True, retries: int = 2) -> dict[str, Any]:
        pid = self._require_profile()
        self._pace_before_action()

        def _do() -> dict[str, Any]:
            sel = self.resolve_target(target)
            return self.client.hover(pid, selector=sel, target_id=self.active_target_id, humanize=humanize)

        res = self._with_retry(_do, retries=retries)
        self._last_action_at = time.monotonic()
        return res

    def press(self, key: str, *, humanize: bool = True) -> dict[str, Any]:
        pid = self._require_profile()
        self._pace_before_action()
        res = self.client.press_key(pid, key, target_id=self.active_target_id, humanize=humanize)
        self._last_action_at = time.monotonic()
        return res

    def scroll(self, delta_y: float = 600, *, delta_x: float = 0, humanize: bool = True) -> dict[str, Any]:
        pid = self._require_profile()
        self._pace_before_action()
        res = self.client.scroll(
            pid, delta_y=delta_y, delta_x=delta_x, target_id=self.active_target_id, humanize=humanize
        )
        self._last_action_at = time.monotonic()
        return res

    def wait_for(
        self,
        selector: str | None = None,
        *,
        text: str | None = None,
        url_contains: str | None = None,
        timeout: float = 15.0,
    ) -> dict[str, Any]:
        pid = self._require_profile()
        resolved = self.resolve_target(selector) if selector else None
        return self.client.wait_for(
            pid,
            selector=resolved,
            text=text,
            url_contains=url_contains,
            target_id=self.active_target_id,
            timeout=timeout,
        )

    def wait_for_human(
        self,
        reason: str = "请完成人工验证后继续",
        *,
        url_contains: str | None = None,
        selector: str | None = None,
        text: str | None = None,
        timeout: float = 180.0,
        poll_interval: float = 1.5,
    ) -> dict[str, Any]:
        """Pause for human handoff (2FA / login / CAPTCHA) and auto-resume when condition is satisfied."""
        pid = self._require_profile()
        _notify_desktop("Moltskin 需要人工接管", reason)
        self.log(f"[HANDOFF] profile={pid} reason={reason}")

        has_condition = bool(url_contains or selector or text)
        if has_condition:
            deadline = time.monotonic() + max(1.0, float(timeout))
            while time.monotonic() < deadline:
                try:
                    snap = self.client.snapshot(
                        pid,
                        target_id=self.active_target_id,
                        max_elements=80,
                        include_text=bool(text),
                    )
                    if snap.get("target_id"):
                        self.active_target_id = str(snap["target_id"])
                    cur_url = str(snap.get("url") or "")
                    cur_text = str(snap.get("text") or "")
                    cur_els = snap.get("elements") or []
                    url_ok = (not url_contains) or (url_contains in cur_url)
                    text_ok = (not text) or (text in cur_text)
                    sel_ok = (not selector) or any(
                        str(el.get("selector") or "") == selector
                        or selector.lower() in str(el.get("label") or "").lower()
                        for el in cur_els
                    )
                    if url_ok and text_ok and sel_ok:
                        self.log(f"[HANDOFF_RESUMED] url={cur_url}")
                        return {"resumed": True, "url": cur_url, "target_id": self.active_target_id}
                except Exception:  # noqa: BLE001
                    pass
                time.sleep(max(0.1, float(poll_interval)))
            raise BrowserCLIError(
                "HANDOFF_TIMEOUT",
                f"Timed out after {timeout:.0f}s waiting for human handoff: {reason}",
                transient=True,
            )

        if sys.stdin.isatty():
            print(f"[HANDOFF] {reason} — 完成后按 Enter 继续…", file=sys.stderr, flush=True)
            input()
            return {"resumed": True, "target_id": self.active_target_id}

        raise BrowserCLIError(
            "HANDOFF_REQUIRED",
            f"Human action required in Moltskin window: {reason}. "
            "Pass url_contains/text/selector to wait_for_human() for auto-resume.",
            transient=False,
        )

    def js(self, expression: str, *, isolated: bool = True, await_promise: bool = True) -> Any:
        pid = self._require_profile()
        return self.client.evaluate(
            pid, expression, target_id=self.active_target_id, isolated=isolated, await_promise=await_promise
        )

    def screenshot(self, path: str | None = None, *, full_page: bool = False) -> str:
        pid = self._require_profile()
        res = self.client.screenshot(pid, target_id=self.active_target_id, full_page=full_page, format="png")
        b64 = res.get("data_base64") or res.get("data") or ""
        if not b64:
            raise BrowserCLIError("SCREENSHOT_EMPTY", "Screenshot response contained no image data.", transient=True)
        out_path = Path(path).expanduser() if path else Path(tempfile.gettempdir()) / f"moltskin-shot-{int(time.time())}.png"
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_bytes(base64.b64decode(b64))
        return str(out_path)

    def log(self, *args: Any) -> None:
        text = " ".join(
            json.dumps(a, ensure_ascii=False) if isinstance(a, (dict, list)) else str(a) for a in args
        )
        print(text, file=self._out, flush=True)

    def site(self, platform: str, action: str, query: str = "", *, profile: str = "", limit: int = 8) -> dict[str, Any]:
        from moltskin import site_cli
        return site_cli.run_site_action(self, platform, action, query=query, profile=profile, limit=limit)

    def api_help(self, topic: str = "") -> str:
        text = format_api_help(topic)
        self.log(text)
        return text

    def build_namespace(self) -> dict[str, Any]:
        return {
            "session": self,
            "client": self.client,
            "list_profiles": self.list_profiles,
            "use_profile": self.use_profile,
            "stop_profile": self.stop_profile,
            "list_tabs": self.list_tabs,
            "use_tab": self.use_tab,
            "new_tab": self.new_tab,
            "close_tab": self.close_tab,
            "open_or_reuse_tab": self.open_or_reuse_tab,
            "snapshot_text": self.snapshot_text,
            "resolve_target": self.resolve_target,
            "click": self.click,
            "fill": self.fill,
            "hover": self.hover,
            "press": self.press,
            "scroll": self.scroll,
            "wait_for": self.wait_for,
            "wait_for_human": self.wait_for_human,
            "js": self.js,
            "screenshot": self.screenshot,
            "set_pace": self.set_pace,
            "site": self.site,
            "log": self.log,
            "help": self.api_help,
            "sleep": time.sleep,
            "json": json,
        }


def run_script(code: str, session: MoltskinBrowserSession) -> dict[str, Any]:
    ns = session.build_namespace()
    compiled = compile(code, "<moltskin-browser>", "exec")
    exec(compiled, ns, ns)  # noqa: S102
    return ns


ALLOWED_BATCH_ACTIONS = frozenset(
    {
        "open_or_reuse_tab",
        "snapshot_text",
        "click",
        "fill",
        "hover",
        "press",
        "scroll",
        "wait_for",
        "sleep",
    }
)


def execute_steps(
    session: MoltskinBrowserSession,
    steps: list[dict[str, Any]],
    *,
    max_steps: int = 20,
) -> dict[str, Any]:
    """Execute a whitelisted list of structured browser steps (no exec/shell, safe for built-in Agent)."""
    if not isinstance(steps, list) or not steps:
        raise BrowserCLIError("INVALID_STEPS", "steps must be a non-empty list.", transient=False)
    if len(steps) > max_steps:
        raise BrowserCLIError("TOO_MANY_STEPS", f"At most {max_steps} steps per batch.", transient=False)

    results: list[dict[str, Any]] = []
    last_snapshot = ""

    for idx, step in enumerate(steps, start=1):
        if not isinstance(step, dict):
            raise BrowserCLIError("INVALID_STEP", f"Step #{idx} must be an object.", transient=False)
        action = str(step.get("action") or "").strip().lower()
        if action not in ALLOWED_BATCH_ACTIONS:
            raise BrowserCLIError(
                "DISALLOWED_ACTION",
                f"Step #{idx} action '{action}' is not allowed. Allowed: {sorted(ALLOWED_BATCH_ACTIONS)}",
                transient=False,
            )

        if action == "open_or_reuse_tab":
            url = str(step.get("url") or "").strip()
            res = session.open_or_reuse_tab(
                url,
                wait=bool(step.get("wait", True)),
                timeout=float(step.get("timeout", 20.0)),
            )
            results.append({"step": idx, "action": action, "url": res.get("url", url), "reused": bool(res.get("reused"))})
        elif action == "snapshot_text":
            snap = session.snapshot_text(
                max_elements=int(step.get("max_elements", 80)),
                include_text=bool(step.get("include_text", True)),
                text_limit=int(step.get("text_limit", 2400)),
            )
            last_snapshot = snap
            results.append({"step": idx, "action": action, "chars": len(snap)})
        elif action == "click":
            target = str(step.get("target") or step.get("selector") or "").strip()
            res = session.click(
                target,
                button=str(step.get("button") or "left"),
                click_count=int(step.get("click_count", 1)),
                humanize=bool(step.get("humanize", True)),
            )
            results.append({"step": idx, "action": action, "target": target, "ok": True, "selector": res.get("selector", "")})
        elif action == "fill":
            target = str(step.get("target") or step.get("selector") or "").strip()
            val = str(step.get("value") if step.get("value") is not None else step.get("text") or "")
            res = session.fill(
                target,
                val,
                clear=bool(step.get("clear", True)),
                submit=bool(step.get("submit", False)),
                humanize=bool(step.get("humanize", True)),
            )
            results.append({"step": idx, "action": action, "target": target, "chars": len(val), "ok": True})
        elif action == "hover":
            target = str(step.get("target") or step.get("selector") or "").strip()
            session.hover(target, humanize=bool(step.get("humanize", True)))
            results.append({"step": idx, "action": action, "target": target, "ok": True})
        elif action == "press":
            key = str(step.get("key") or "Enter")
            session.press(key, humanize=bool(step.get("humanize", True)))
            results.append({"step": idx, "action": action, "key": key, "ok": True})
        elif action == "scroll":
            dy = float(step.get("delta_y", 600))
            dx = float(step.get("delta_x", 0))
            session.scroll(delta_y=dy, delta_x=dx, humanize=bool(step.get("humanize", True)))
            results.append({"step": idx, "action": action, "delta_y": dy, "ok": True})
        elif action == "wait_for":
            res = session.wait_for(
                selector=step.get("selector") or step.get("target"),
                text=step.get("text"),
                url_contains=step.get("url_contains"),
                timeout=float(step.get("timeout", 15.0)),
            )
            results.append({"step": idx, "action": action, "ok": True, "matched": res})
        elif action == "sleep":
            secs = max(0.0, min(5.0, float(step.get("seconds", 0.5))))
            time.sleep(secs)
            results.append({"step": idx, "action": action, "seconds": secs})

    return {
        "ok": True,
        "steps_executed": len(results),
        "active_target_id": session.active_target_id,
        "results": results,
        "last_snapshot": last_snapshot,
    }


def _notify_desktop(title: str, message: str) -> None:
    if sys.platform != "darwin":
        return
    try:
        safe_title = title.replace('"', '\\"')
        safe_msg = message.replace('"', '\\"')
        subprocess.run(
            ["osascript", "-e", f'display notification "{safe_msg}" with title "{safe_title}"'],
            check=False,
            capture_output=True,
            timeout=2.0,
        )
    except Exception:  # noqa: BLE001
        pass


# ---- Skill & CLI installer --------------------------------------------------

AGENT_META: tuple[dict[str, str], ...] = (
    {"id": "claude", "name": "Claude Code", "home_dir": ".claude"},
    {"id": "codex", "name": "Codex CLI", "home_dir": ".codex"},
    {"id": "antigravity", "name": "Antigravity", "home_dir": ".gemini"},
    {"id": "cursor", "name": "Cursor", "home_dir": ".cursor"},
)


def default_skill_targets(home: Path | None = None) -> dict[str, Path]:
    h = home or Path.home()
    return {
        "claude": h / ".claude" / "skills" / "moltskin-browser",
        "codex": h / ".codex" / "skills" / "moltskin-browser",
        "antigravity": h / ".gemini" / "config" / "skills" / "moltskin-browser",
        "cursor": h / ".cursor" / "skills" / "moltskin-browser",
    }


def detect_agent_skills(home: Path | None = None) -> dict[str, Any]:
    h = home or Path.home()
    targets = default_skill_targets(h)
    bin_path = h / ".local" / "bin" / "moltskin-browser"
    agents: list[dict[str, Any]] = []
    for meta in AGENT_META:
        aid = meta["id"]
        dest = targets[aid]
        detected = (h / meta["home_dir"]).exists()
        installed = (dest / "SKILL.md").exists()
        agents.append(
            {
                "id": aid,
                "name": meta["name"],
                "detected": detected,
                "installed": installed,
                "skill_path": str(dest),
            }
        )
    return {
        "skill_source": str(SKILL_SOURCE_DIR),
        "bin_path": str(bin_path),
        "bin_installed": bin_path.exists(),
        "agents": agents,
    }


def _find_python_executable() -> str:
    venv_py = ROOT / ".venv" / "bin" / "python"
    if venv_py.exists():
        return str(venv_py)
    return sys.executable


def install_skills(
    *,
    targets: list[str] | None = None,
    home: Path | None = None,
    install_bin: bool = True,
) -> dict[str, Any]:
    if not (SKILL_SOURCE_DIR / "SKILL.md").exists():
        raise FileNotFoundError(f"Skill source not found: {SKILL_SOURCE_DIR / 'SKILL.md'}")

    all_targets = default_skill_targets(home)
    h = home or Path.home()
    if targets:
        selected = {k: all_targets[k] for k in targets if k in all_targets}
    else:
        # Always install for claude, codex, antigravity; include cursor if ~/.cursor exists
        selected = {
            k: v
            for k, v in all_targets.items()
            if k in ("claude", "codex", "antigravity") or (h / f".{k}").exists()
        }

    installed: dict[str, str] = {}
    for name, dest in selected.items():
        dest.parent.mkdir(parents=True, exist_ok=True)
        if dest.is_symlink() or dest.exists():
            if dest.is_symlink():
                dest.unlink()
            elif dest.is_dir():
                # Keep user's custom directory intact if non-symlink; overwrite SKILL.md inside
                (dest / "SKILL.md").write_text((SKILL_SOURCE_DIR / "SKILL.md").read_text(encoding="utf-8"), encoding="utf-8")
                installed[name] = str(dest)
                continue
            else:
                dest.unlink()
        dest.symlink_to(SKILL_SOURCE_DIR)
        installed[name] = str(dest)

    bin_path_str = ""
    if install_bin:
        bin_dir = h / ".local" / "bin"
        bin_dir.mkdir(parents=True, exist_ok=True)
        bin_path = bin_dir / "moltskin-browser"
        py_exec = _find_python_executable()
        wrapper = (
            "#!/usr/bin/env bash\n"
            "set -euo pipefail\n"
            f'export PYTHONPATH="{ROOT}:${{PYTHONPATH:-}}"\n'
            f'exec "{py_exec}" -m moltskin.browser_cli "$@"\n'
        )
        bin_path.write_text(wrapper, encoding="utf-8")
        bin_path.chmod(bin_path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        bin_path_str = str(bin_path)

    return {"skill_source": str(SKILL_SOURCE_DIR), "installed": installed, "bin": bin_path_str}


# ---- CLI entrypoint ---------------------------------------------------------

def _cmd_status(args: argparse.Namespace) -> int:
    with MoltskinClient(base_url=args.base_url, token=args.token) as client:
        engine = client.engine_info()
        profiles = client.list_profiles()
        kernels_info: list[dict[str, Any]] = []
        try:
            kdata = client._request("GET", "/kernels")
            kernels_info = [
                {
                    "version": k.get("version"),
                    "channel": k.get("channel"),
                    "installed": bool(k.get("installed")),
                    "is_default": bool(k.get("is_default")),
                }
                for k in (kdata.get("kernels") or [])
            ]
        except Exception:  # noqa: BLE001
            pass
        payload = {
            "service_url": client.base_url,
            "engine": engine.get("mode") or engine.get("version") or "ready",
            "caller_agent": detect_caller_agent(getattr(args, "agent", None)) or "cli",
            "profiles_total": len(profiles),
            "running_profiles": [
                {
                    "id": p.get("id"),
                    "name": p.get("name"),
                    "agent_control": p.get("agent_control"),
                }
                for p in profiles
                if p.get("running") or p.get("status") == "running"
            ],
            "kernels": kernels_info,
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


def _cmd_run(args: argparse.Namespace) -> int:
    if args.code is not None:
        code = args.code
    elif args.file:
        code = Path(args.file).read_text(encoding="utf-8")
    else:
        if sys.stdin.isatty():
            print("Reading script from stdin (or pass -c CODE / -f FILE). Use Ctrl-D to run.", file=sys.stderr)
        code = sys.stdin.read()

    if not code.strip():
        print("No script provided on stdin.", file=sys.stderr)
        return 2

    agent_src = detect_caller_agent(getattr(args, "agent", None)) or "cli"
    with MoltskinClient(base_url=args.base_url, token=args.token, agent_source=agent_src) as client:
        session = MoltskinBrowserSession(client, pace=not args.fast)
        if args.profile:
            session.use_profile(args.profile, kernel=args.kernel or "", proxy=args.proxy or "")
        run_script(code, session)
    return 0


def _cmd_site(args: argparse.Namespace) -> int:
    from moltskin import site_cli

    fmt = getattr(args, "format", "json") or "json"
    if args.platform == "list" or not args.action:
        print(site_cli.format_site_output(site_cli.list_site_directory(), fmt))
        return 0

    query = " ".join(args.query or []).strip()
    # Try sub-second Tier-1 public API fast path before connecting to local daemon
    if not args.profile and not args.proxy:
        fast = site_cli._try_direct_fast_path(
            (args.platform or "").strip().lower(),
            (args.action or "").strip().lower(),
            query,
            args.limit,
            t0=time.monotonic(),
        )
        if fast is not None:
            print(site_cli.format_site_output(fast, fmt))
            return 0

    agent_src = detect_caller_agent(getattr(args, "agent", None)) or "cli"
    with MoltskinClient(base_url=args.base_url, token=args.token, agent_source=agent_src) as client:
        session = MoltskinBrowserSession(client, pace=not args.fast)
        res = site_cli.run_site_action(
            session,
            args.platform,
            args.action,
            query=query,
            profile=args.profile or "",
            limit=args.limit,
            kernel=args.kernel or "",
            proxy=args.proxy or "",
            wait_seconds=args.timeout,
        )
    print(site_cli.format_site_output(res, fmt))
    return 0


def _cmd_install_skills(args: argparse.Namespace) -> int:
    targets = [t.strip().lower() for t in args.targets.split(",") if t.strip()] if args.targets else None
    result = install_skills(targets=targets, install_bin=not args.no_bin)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="moltskin-browser",
        description="Code-driven batch browser CLI for Claude Code, Codex, Antigravity & Cursor.",
    )
    parser.add_argument("--base-url", default=None, help="Override Moltskin Core API URL")
    parser.add_argument("--token", default=None, help="Override Moltskin API token")
    parser.add_argument("--agent", default=None, help="Override caller agent badge (antigravity|claude|codex|cursor|cli)")
    sub = parser.add_subparsers(dest="command", required=True)

    p_status = sub.add_parser("status", help="Check Moltskin daemon, kernels and running profiles")
    p_status.set_defaults(func=_cmd_status)

    p_help = sub.add_parser("help", help="Print the compact batch helper API reference")
    p_help.add_argument("topic", nargs="?", default="", help="Optional topic (profiles|tabs|inspect|interact|util)")
    p_help.set_defaults(func=lambda a: (print(format_api_help(a.topic)), 0)[1])

    p_run = sub.add_parser("run", help="Execute a batch browser script from stdin, -c, or -f")
    p_run.add_argument("--profile", "-p", default="", help="Profile name or ID to select/launch before running")
    p_run.add_argument("--kernel", default="", help="Chromium kernel version when auto-creating a profile (e.g. 159.0.8154.59)")
    p_run.add_argument("--proxy", default="", help="Proxy URL when auto-creating a profile")
    p_run.add_argument("--fast", action="store_true", help="Disable randomized inter-action human pacing (local QA only)")
    p_run.add_argument("-c", "--code", default=None, help="Inline Python snippet")
    p_run.add_argument("-f", "--file", default="", help="Path to Python script file")
    p_run.set_defaults(func=_cmd_run)

    p_site = sub.add_parser(
        "site",
        help="12-platform structured CLI (youtube|x|tiktok|instagram|linkedin|bilibili|douyin|xhs|amazon|reddit|github|hn|list)",
    )
    p_site.add_argument("platform", help="Platform key/alias (youtube|x|tiktok|ig|linkedin|bili|dy|xhs|amazon|reddit|github|hn) or 'list'")
    p_site.add_argument("action", nargs="?", default="", help="Platform action (e.g. search|trending|transcript|comments|product|thread|profile|note|hot|video|jobs|repo|top)")
    p_site.add_argument("query", nargs="*", help="Optional search query, URL, handle, ASIN, or BV ID")
    p_site.add_argument("--profile", "-p", default="", help="Profile name or ID (auto-selects matching profile if omitted)")
    p_site.add_argument("--limit", "-n", type=int, default=8, help="Max structured items to return (default 8)")
    p_site.add_argument("--format", "-f", choices=("json", "md", "table"), default="json", help="Output format: json (default), md, or table")
    p_site.add_argument("--timeout", type=float, default=10.0, help="Max seconds to wait for results (default 10)")
    p_site.add_argument("--kernel", default="", help="Chromium kernel version when auto-creating a profile")
    p_site.add_argument("--proxy", default="", help="Proxy URL when auto-creating a profile")
    p_site.add_argument("--fast", action="store_true", help="Disable randomized inter-action human pacing")
    p_site.set_defaults(func=_cmd_site)

    p_inst = sub.add_parser("install-skills", help="Install moltskin-browser skill for Claude Code, Codex, Antigravity & Cursor")
    p_inst.add_argument("--targets", default="", help="Comma-separated subset: claude,codex,antigravity,cursor")
    p_inst.add_argument("--no-bin", action="store_true", help="Skip installing ~/.local/bin/moltskin-browser wrapper")
    p_inst.set_defaults(func=_cmd_install_skills)

    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except (BrowserCLIError, MoltskinError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

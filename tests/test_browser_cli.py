"""Tests for moltskin.browser_cli (external agent heredoc runtime & skill installer)."""

from __future__ import annotations

import base64
import io
from pathlib import Path
from typing import Any

import pytest

from moltskin.browser_cli import (
    BrowserCLIError,
    MoltskinBrowserSession,
    detect_agent_skills,
    execute_steps,
    format_api_help,
    install_skills,
    run_script,
)
from moltskin.client import MoltskinError


class _FakeClient:
    def __init__(self) -> None:
        self.base_url = "http://127.0.0.1:8765"
        self.profiles: dict[str, dict[str, Any]] = {
            "p1": {
                "id": "p1",
                "name": "research-us",
                "running": True,
                "proxy_id": "",
                "fingerprint": {"chromium_kernel_version": "159.0.8154.59"},
            }
        }
        self.pages: dict[str, list[dict[str, Any]]] = {
            "p1": [
                {"target_id": "tab-1", "url": "https://example.com/", "title": "Example Domain"},
            ]
        }
        self.calls: list[tuple[str, Any]] = []
        self.fail_click_times = 0

    def list_profiles(self) -> list[dict[str, Any]]:
        return list(self.profiles.values())

    def create_profile(self, **kwargs: Any) -> dict[str, Any]:
        pid = f"p{len(self.profiles) + 1}"
        p = {
            "id": pid,
            "name": kwargs.get("name", pid),
            "running": False,
            "proxy_id": "",
            "fingerprint": {"chromium_kernel_version": kwargs.get("chromium_kernel_version", "")},
        }
        self.profiles[pid] = p
        self.pages[pid] = [{"target_id": f"tab-{pid}-1", "url": "about:blank", "title": ""}]
        self.calls.append(("create_profile", kwargs))
        return p

    def status(self, profile_id: str) -> dict[str, Any]:
        return {"running": bool(self.profiles[profile_id]["running"])}

    def launch(self, profile_id: str, *, background: bool = False) -> dict[str, Any]:
        self.profiles[profile_id]["running"] = True
        self.last_launch_background = background
        self.calls.append(("launch", profile_id))
        return {"running": True}

    def stop(self, profile_id: str) -> dict[str, Any]:
        self.profiles[profile_id]["running"] = False
        self.calls.append(("stop", profile_id))
        return {"running": False}

    def list_pages(self, profile_id: str) -> list[dict[str, Any]]:
        return list(self.pages.get(profile_id, []))

    def new_page(self, profile_id: str, url: str = "about:blank") -> dict[str, Any]:
        tid = f"tab-{len(self.pages.get(profile_id, [])) + 1}"
        tab = {"target_id": tid, "url": url, "title": ""}
        self.pages.setdefault(profile_id, []).append(tab)
        self.calls.append(("new_page", (profile_id, url)))
        return tab

    def close_page(self, profile_id: str, target_id: str) -> dict[str, Any]:
        self.pages[profile_id] = [t for t in self.pages.get(profile_id, []) if t["target_id"] != target_id]
        return {"closed": target_id}

    def navigate(self, profile_id: str, url: str, **kwargs: Any) -> dict[str, Any]:
        tid = kwargs.get("target_id") or self.pages[profile_id][0]["target_id"]
        for t in self.pages[profile_id]:
            if t["target_id"] == tid:
                t["url"] = url
        self.calls.append(("navigate", (profile_id, tid, url)))
        return {"target_id": tid, "url": url, "title": "Loaded"}

    def snapshot(self, profile_id: str, **kwargs: Any) -> dict[str, Any]:
        tid = kwargs.get("target_id") or self.pages[profile_id][0]["target_id"]
        return {
            "target_id": tid,
            "url": "https://example.com/",
            "title": "Example Domain",
            "elements": [
                {"selector": "a#more", "tag": "a", "role": "link", "label": "More information", "href": "https://iana.org"},
                {"selector": "input[name='q']", "tag": "input", "type": "text", "role": "textbox", "label": "Search"},
                {"selector": "button.go", "tag": "button", "role": "button", "label": "Submit"},
            ],
            "text": "Example Domain\nThis domain is for use in illustrative examples.",
        }

    def click(self, profile_id: str, selector: str | None = None, **kwargs: Any) -> dict[str, Any]:
        self.calls.append(("click", selector))
        if self.fail_click_times > 0:
            self.fail_click_times -= 1
            raise MoltskinError("ELEMENT_NOT_FOUND", "Element temporarily detached", status=422)
        return {"ok": True, "selector": selector}

    def fill(self, profile_id: str, selector: str, value: str, **kwargs: Any) -> dict[str, Any]:
        self.calls.append(("fill", (selector, value)))
        return {"ok": True, "selector": selector, "value": value}

    def press_key(self, profile_id: str, key: str, **kwargs: Any) -> dict[str, Any]:
        self.calls.append(("press", key))
        return {"ok": True}

    def evaluate(self, profile_id: str, expression: str, **kwargs: Any) -> Any:
        self.calls.append(("evaluate", (expression, kwargs.get("isolated"))))
        return "ok"

    def screenshot(self, profile_id: str, **kwargs: Any) -> dict[str, Any]:
        png_bytes = b"\x89PNG\r\n\x1a\nFAKE"
        return {"data_base64": base64.b64encode(png_bytes).decode("ascii")}


def test_use_profile_existing_and_autocreate() -> None:
    client = _FakeClient()
    sess = MoltskinBrowserSession(client)  # type: ignore[arg-type]

    p = sess.use_profile("research-us")
    assert p["id"] == "p1"
    assert sess.active_profile_id == "p1"

    p2 = sess.use_profile("shop-eu", kernel="158.0.8127.88", proxy="socks5://127.0.0.1:1080")
    assert p2["id"] == "p2"
    assert ("launch", "p2") in client.calls
    assert client.last_launch_background is True

    with pytest.raises(BrowserCLIError) as exc_info:
        sess.use_profile("nonexistent", create=False)
    assert exc_info.value.code == "PROFILE_NOT_FOUND"
    assert exc_info.value.transient is False


def test_open_or_reuse_tab_idempotency() -> None:
    client = _FakeClient()
    sess = MoltskinBrowserSession(client, profile_id="p1")  # type: ignore[arg-type]

    res = sess.open_or_reuse_tab("https://example.com/")
    assert res["target_id"] == "tab-1"
    assert res.get("reused") is True

    res2 = sess.open_or_reuse_tab("https://github.com/yushui2022/Moltskin-Browser")
    assert res2["target_id"] == "tab-2"
    assert len(client.pages["p1"]) == 2


def test_snapshot_refs_and_locators_with_retry(tmp_path: Path) -> None:
    client = _FakeClient()
    client.fail_click_times = 1
    buf = io.StringIO()
    sess = MoltskinBrowserSession(client, profile_id="p1", pace=False, output_stream=buf)  # type: ignore[arg-type]

    shot_path = tmp_path / "shot.png"
    script = f"""
text = snapshot_text()
log(text)
click("@1")
fill("loc=role:textbox:Search", "moltskin")
click("loc=text:Submit")
saved = screenshot({str(shot_path)!r})
log("SAVED", saved)
"""
    run_script(script, sess)

    out = buf.getvalue()
    assert "@1 a[link]" in out
    assert "@2 input[textbox](text)" in out
    assert shot_path.exists()
    assert shot_path.read_bytes().startswith(b"\x89PNG")
    # First click failed transiently and retried automatically
    assert client.calls.count(("click", "a#more")) == 2
    assert ("fill", ("input[name='q']", "moltskin")) in client.calls
    assert ("click", "button.go") in client.calls

    # Unknown ref fails fast as permanent error
    with pytest.raises(BrowserCLIError) as exc_info:
        sess.click("@99")
    assert exc_info.value.code == "INVALID_REF"
    assert exc_info.value.transient is False


def test_api_help_and_install_skills(tmp_path: Path) -> None:
    assert "open_or_reuse_tab" in format_api_help()
    assert "[profiles]" in format_api_help("profiles")

    (tmp_path / ".cursor").mkdir()
    res = install_skills(home=tmp_path, install_bin=True)
    for agent in ("claude", "codex", "antigravity", "cursor"):
        dest = Path(res["installed"][agent])
        assert dest.is_symlink()
        assert (dest / "SKILL.md").exists()
    bin_path = Path(res["bin"])
    assert bin_path.exists()
    assert "moltskin.browser_cli" in bin_path.read_text(encoding="utf-8")


def test_stealth_defaults_isolated_js_and_pacing(monkeypatch: pytest.MonkeyPatch) -> None:
    client = _FakeClient()
    sleeps: list[float] = []
    monkeypatch.setattr("moltskin.browser_cli.time.sleep", lambda s: sleeps.append(s))

    sess = MoltskinBrowserSession(client, profile_id="p1", pace=True)  # type: ignore[arg-type]
    sess.js("document.title")
    sess.js("window.__app", isolated=False)
    assert ("evaluate", ("document.title", True)) in client.calls
    assert ("evaluate", ("window.__app", False)) in client.calls

    sess.snapshot_text()
    sess.click("@1")
    sess.press("Enter")
    # Second sequential interaction triggers randomized human pacing (0.25..0.72s)
    assert len(sleeps) == 1
    assert 0.2 <= sleeps[0] <= 0.75

    sleeps.clear()
    sess.set_pace(False)
    sess.click("@1")
    sess.press("Enter")
    assert sleeps == []


def test_wait_for_human_auto_resume_and_detect_skills(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = _FakeClient()
    snaps = [
        {"target_id": "tab-1", "url": "https://app.example.com/2fa", "elements": [], "text": "Enter OTP"},
        {"target_id": "tab-1", "url": "https://app.example.com/dashboard", "elements": [], "text": "Welcome"},
    ]
    monkeypatch.setattr(client, "snapshot", lambda *_a, **_kw: snaps.pop(0))
    monkeypatch.setattr("moltskin.browser_cli._notify_desktop", lambda *_a: None)
    monkeypatch.setattr("moltskin.browser_cli.time.sleep", lambda _s: None)

    buf = io.StringIO()
    sess = MoltskinBrowserSession(client, profile_id="p1", pace=False, output_stream=buf)  # type: ignore[arg-type]
    res = sess.wait_for_human("请完成 2FA 验证", url_contains="/dashboard", timeout=10.0, poll_interval=0.1)
    assert res["resumed"] is True
    assert "/dashboard" in res["url"]
    assert "[HANDOFF]" in buf.getvalue()
    assert "[HANDOFF_RESUMED]" in buf.getvalue()

    (tmp_path / ".claude").mkdir()
    before = detect_agent_skills(home=tmp_path)
    claude_before = next(a for a in before["agents"] if a["id"] == "claude")
    assert claude_before["detected"] is True
    assert claude_before["installed"] is False

    install_skills(targets=["claude"], home=tmp_path, install_bin=True)
    after = detect_agent_skills(home=tmp_path)
    claude_after = next(a for a in after["agents"] if a["id"] == "claude")
    assert claude_after["installed"] is True
    assert after["bin_installed"] is True


def test_execute_steps_whitelist_and_agent_gate() -> None:
    from moltskin.services.core import agent as agent_mod

    client = _FakeClient()
    sess = MoltskinBrowserSession(client, profile_id="p1", pace=False)  # type: ignore[arg-type]

    rep = execute_steps(
        sess,
        [
            {"action": "open_or_reuse_tab", "url": "https://example.com/"},
            {"action": "snapshot_text"},
            {"action": "click", "target": "@1"},
            {"action": "fill", "target": "loc=role:textbox:Search", "value": "moltskin"},
            {"action": "press", "key": "Enter"},
        ],
    )
    assert rep["ok"] is True
    assert rep["steps_executed"] == 5
    assert "@1 a[link]" in rep["last_snapshot"]

    with pytest.raises(BrowserCLIError) as exc_info:
        execute_steps(sess, [{"action": "exec_shell", "cmd": "rm -rf /"}])
    assert exc_info.value.code == "DISALLOWED_ACTION"

    # Built-in Agent approval gate classifies publish/submit steps properly
    assert agent_mod._is_high_impact_or_publish(
        "run_browser_steps",
        {"profile_id": "p1", "steps": [{"action": "snapshot_text"}, {"action": "click", "target": "@1"}]},
    ) is False
    assert agent_mod._is_high_impact_or_publish(
        "run_browser_steps",
        {"profile_id": "p1", "steps": [{"action": "press", "key": "Enter"}]},
    ) is True
    assert agent_mod._is_high_impact_or_publish(
        "run_browser_steps",
        {"profile_id": "p1", "steps": [{"action": "click", "target": "button.publish", "purpose": "publish_or_submit"}]},
    ) is True


def test_detect_caller_agent_and_memory_governor_tracking(monkeypatch: pytest.MonkeyPatch) -> None:
    from moltskin.client import detect_caller_agent
    from moltskin.services.core import memory_governor

    for var in (
        "MOLTSKIN_AGENT_CLIENT",
        "ANTIGRAVITY_AGENT",
        "GEMINI_CLI",
        "CLAUDECODE",
        "CLAUDE_CODE_ENTRYPOINT",
        "CODEX_CI",
        "CODEX_SANDBOX",
        "OPENAI_CODEX",
        "CURSOR_AGENT",
        "CURSOR_TRACE_ID",
    ):
        monkeypatch.delenv(var, raising=False)

    assert detect_caller_agent() == ""
    assert detect_caller_agent("codex") == "codex"
    monkeypatch.setenv("ANTIGRAVITY_AGENT", "1")
    assert detect_caller_agent() == "antigravity"
    monkeypatch.delenv("ANTIGRAVITY_AGENT")
    monkeypatch.setenv("CLAUDECODE", "1")
    assert detect_caller_agent() == "claude"

    pid = "pf_test_badge"
    memory_governor.clear_agent_control(pid)
    assert memory_governor.get_agent_control(pid) is None
    memory_governor.record_agent_control(pid, "antigravity", "pages/snapshot")
    ctrl = memory_governor.get_agent_control(pid)
    assert ctrl is not None
    assert ctrl["agent"] == "antigravity"
    assert ctrl["active"] is True
    assert ctrl["last_action"] == "pages/snapshot"
    memory_governor.clear_agent_control(pid)
    assert memory_governor.get_agent_control(pid) is None





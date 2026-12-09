"""Errors from running a scraper endpoint and the AI dock model menu must be translated in every UI language.

The run endpoint shows backend messages as they arrive, so the panel needs them in the Chinese
source wording the i18n dictionaries translate. The CLI keeps its English messages.
"""

from __future__ import annotations

import ast
from pathlib import Path
import re

from fastapi.testclient import TestClient
import pytest

from i18n_check import HAN_RE, leaks, requires_node
from moltskin import site_cli
from moltskin.services.core import agent_providers, db, launcher, main, scraper_ops
from moltskin.services.core.security import get_token

CORE_DIR = Path(__file__).resolve().parents[1] / "moltskin" / "services" / "core"

# Each fast-path check that rejects a query before any network request, with a query it rejects.
INVALID_QUERIES = [
    ("youtube", "thumbnails", "abc"),
    ("youtube", "channel_rss", "abc"),
    ("youtube", "playlist_rss", "abc"),
    ("instagram", "shortcode_to_id", "a!b"),
    ("instagram", "id_to_shortcode", "abc"),
    ("hn", "item", "abc"),
    ("github", "repo", "solo"),
    ("github", "issues", "solo"),
    ("github", "releases", "solo"),
    ("github", "contributors", "solo"),
    ("github", "user", "https://github.com/"),
]

# What the dock shows around the model menu; provider names and model labels come from the backend.
MODEL_MENU_UI = [
    "选择模型", "更多模型接口", "+ 配置其他模型 API…", "安全执行模式", "操作账号与最终发布前均需人工审批",
    "审批模式", "自动模式", "Solo模式",
    "审批模式：操作账号与最终发布前均需人工确认，可在卡片中直接改稿。",
    "自动模式：开窗与写草稿自动执行，仅在最终发布前请你确认。",
    "Solo模式：全程自主并发操控，实时画面同步回传，可随时中断。",
    "已连接 · sk-a…1234", "未配置",
]


@pytest.fixture
def offline_runs(data_dir, monkeypatch):
    """Validation must reject these before any network request or browser launch."""
    db.init_db()

    def no_network(*_args, **_kwargs):
        raise AssertionError("the query should be rejected before any network request")

    def no_browser(*_args, **_kwargs):
        raise AssertionError("the query should be rejected before a browser window is used")

    monkeypatch.setattr(site_cli, "_http_get_json", no_network)
    monkeypatch.setattr(scraper_ops._DirectSiteSession, "use_profile", no_browser)


def run_error(platform: str, action: str, query: str) -> str:
    with pytest.raises(ValueError) as exc_info:
        scraper_ops.execute_site_cli_action({"platform": platform, "action": action, "query": query})
    return str(exc_info.value)


def raised_messages(path: Path) -> list[str]:
    """Chinese messages raised as LaunchError, CDPError, ValueError or KeyError, with sample values."""
    found = []
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if not (isinstance(node, ast.Raise) and isinstance(node.exc, ast.Call)):
            continue
        name = getattr(node.exc.func, "id", None) or getattr(node.exc.func, "attr", None)
        position = {"LaunchError": 1, "CDPError": 1, "ValueError": 0, "KeyError": 0}.get(name)
        if position is None or len(node.exc.args) <= position:
            continue
        arg = node.exc.args[position]
        if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
            text = arg.value
        elif isinstance(arg, ast.JoinedStr):
            text = "".join(part.value if isinstance(part, ast.Constant) else "abc" for part in arg.values)
        else:
            continue
        if HAN_RE.search(text):
            found.append(text)
    return found


def test_site_cli_keeps_english_messages_for_the_cli():
    with pytest.raises(site_cli.SiteQueryError) as exc_info:
        site_cli.run_site_action(None, "hn", "item", query="")
    assert exc_info.value.code == "QUERY_REQUIRED"
    assert str(exc_info.value) == "'item' on hn requires a target query / URL / handle."


@requires_node
def test_every_run_input_error_is_shown_in_the_panel_language(offline_runs):
    messages = [run_error(platform, action, query) for platform, action, query in INVALID_QUERIES]
    assert messages[5] == "「帖子与评论」的参数格式不正确，请填写Hacker News 帖子 ID 或帖子链接"
    directory = scraper_ops.get_site_cli_directory()
    for site in directory["sites"]:
        for meta in site["actions_meta"]:
            if meta["requires_query"]:
                messages.append(run_error(site["platform"], meta["key"], ""))
    messages.append(run_error("myspace", "feed", ""))
    messages.append(run_error("hn", "teleport", ""))
    assert "未知平台：myspace" in messages
    assert "hn 不支持接口：teleport" in messages
    assert all(HAN_RE.search(message) for message in messages)  # panel wording, not the CLI's English
    found = leaks(sorted(set(messages)))
    assert found == {}, {lang: items[:5] for lang, items in found.items()}


@requires_node
def test_errors_a_run_can_raise_while_opening_a_window_are_translated():
    messages = []
    for name in ("launcher.py", "memory_governor.py", "cloud_autosync.py", "cdp.py", "cdp_common.py", "scraper_ops.py"):
        messages += raised_messages(CORE_DIR / name)
    assert len(messages) > 80
    found = leaks(sorted(set(messages)))
    assert found == {}, {lang: items[:5] for lang, items in found.items()}


def test_run_endpoint_returns_launch_errors_and_unquoted_not_found_messages(data_dir, monkeypatch):
    db.init_db()
    with TestClient(main.app, headers={"Authorization": f"Bearer {get_token()}"}) as api:
        def busy(_payload):
            raise launcher.LaunchError("PROFILE_BUSY", "环境正在同步数据，请稍后重试")

        monkeypatch.setattr(scraper_ops, "execute_site_cli_action", busy)
        resp = api.post("/api/v1/scraper-ops/site-cli/run", json={"platform": "hn", "action": "top"})
        assert resp.status_code == 409
        assert resp.json()["error"] == {"code": "PROFILE_BUSY", "message": "环境正在同步数据，请稍后重试"}

        def missing(_payload):
            raise KeyError("未找到指纹窗口：cli-hn")

        monkeypatch.setattr(scraper_ops, "execute_site_cli_action", missing)
        resp = api.post("/api/v1/scraper-ops/site-cli/run", json={"platform": "hn", "action": "top"})
        assert resp.status_code == 404
        assert resp.json()["error"]["message"] == "未找到指纹窗口：cli-hn"


@requires_node
def test_model_menu_providers_and_models_are_translated_in_every_language():
    shown = list(MODEL_MENU_UI)
    for provider in agent_providers.AGENT_PROVIDERS.values():
        name = provider["name"]
        shown += [name, f"{name} · 已配", f"{name} · 未配置", provider["key_placeholder"]]
        shown += [model["label"] for model in provider["models"]]
    shown = sorted({text for text in shown if HAN_RE.search(text)})
    assert any(re.search("已配$", text) for text in shown)
    found = leaks(shown)
    assert found == {}, {lang: items[:5] for lang, items in found.items()}

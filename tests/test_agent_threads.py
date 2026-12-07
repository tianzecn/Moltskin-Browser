"""Tests for Side Agent conversation thread summaries, smart titles, rename, and pinning."""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from moltskin.services.core import agent as side_agent
from moltskin.services.core import db, main
from moltskin.services.core.security import get_token


@pytest.fixture
def api(data_dir):
    db.init_db()
    with TestClient(
        main.app,
        headers={"Authorization": f"Bearer {get_token()}"},
        raise_server_exceptions=True,
    ) as client:
        yield client


def test_agent_threads_smart_summary_rename_and_pin(api):
    with db.session() as conn:
        # 1. Aborted 1-char ghost thread -> should be filtered out from list
        conn.execute(
            """
            INSERT INTO agent_threads(id, title, scope_profiles, messages_json, ui_events_json, created_at, updated_at)
            VALUES (?, ?, '[]', ?, ?, '2026-12-01T01:00:00+00:00', '2026-12-01T01:00:00+00:00')
            """,
            (
                "ag_ghost",
                "新对话",
                json.dumps([{"role": "user", "content": "t"}]),
                json.dumps([{"type": "user", "text": "t", "pinned": []}]),
            ),
        )
        # 2. Spoken filler prompt + markdown table reply
        conn.execute(
            """
            INSERT INTO agent_threads(id, title, scope_profiles, messages_json, ui_events_json, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, '2026-11-30T10:00:00+00:00', '2026-11-30T10:00:00+00:00')
            """,
            (
                "ag_spoken",
                "嗯，4个窗口呢，就是都给我打开另一个检测指纹是否合理的网站，然后…",
                json.dumps(["pf_1", "pf_2"]),
                json.dumps([]),
                json.dumps(
                    [
                        {
                            "type": "user",
                            "text": "嗯，4个窗口呢，就是都给我打开另一个检测指纹是否合理的网站，然后点击里面的测试的模块，最后告诉我结果怎么样",
                            "pinned": ["pf_1", "pf_2", "pf_3"],
                        },
                        {
                            "type": "bot_text",
                            "text": "## 检测结果汇总\n\n| 窗口 | 状态 |\n|---|---|\n| #1 | 正常 |",
                        },
                    ]
                ),
            ),
        )
        # 3. Newer thread
        conn.execute(
            """
            INSERT INTO agent_threads(id, title, scope_profiles, messages_json, ui_events_json, created_at, updated_at)
            VALUES (?, ?, '[]', '[]', ?, '2026-12-01T02:00:00+00:00', '2026-12-01T02:00:00+00:00')
            """,
            (
                "ag_newer",
                "新对话",
                json.dumps(
                    [
                        {"type": "user", "text": "你好", "pinned": []},
                        {"type": "user", "text": "给我打开tiktok的官网", "pinned": []},
                        {"type": "bot_text", "text": "已为您在窗口中打开 TikTok 官网。"},
                    ]
                ),
            ),
        )

    res = api.get("/api/v1/agent/threads")
    assert res.status_code == 200
    items = res.json()["data"]
    ids = [it["id"] for it in items]
    assert "ag_ghost" not in ids
    assert ids == ["ag_newer", "ag_spoken"]

    newer = items[0]
    assert newer["title"] == "打开tiktok的官网"
    assert newer["turn_count"] == 2
    assert newer["preview"] == "已为您在窗口中打开 TikTok 官网。"

    spoken = items[1]
    assert not spoken["title"].startswith("嗯，")
    assert "测试的模块" in spoken["title"]
    assert spoken["preview"] == "检测结果汇总"
    assert spoken["scope_profiles"] == ["pf_1", "pf_2", "pf_3"]

    # Pin older thread -> moves to top while preserving updated_at
    pin_res = api.patch("/api/v1/agent/threads/ag_spoken", json={"pinned": True})
    assert pin_res.status_code == 200
    assert pin_res.json()["data"]["pinned"] is True

    # Rename thread -> marks title_custom and survives subsequent session persist
    ren_res = api.patch("/api/v1/agent/threads/ag_spoken", json={"title": "CreepJS 四窗口基准验收"})
    assert ren_res.status_code == 200
    assert ren_res.json()["data"]["title"] == "CreepJS 四窗口基准验收"
    assert ren_res.json()["data"]["title_custom"] is True

    sess = side_agent.orchestrator.get_or_create_session("ag_spoken")
    side_agent.orchestrator._persist_session(sess)

    after = api.get("/api/v1/agent/threads").json()["data"]
    assert [it["id"] for it in after] == ["ag_spoken", "ag_newer"]
    assert after[0]["title"] == "CreepJS 四窗口基准验收"
    assert after[0]["pinned"] is True


def test_preview_merges_label_only_heading_with_body():
    from moltskin.services.core.agent import _clean_markdown_snippet

    got = _clean_markdown_snippet("**当前进度与阻塞点:**\n\n已在 TikTok 窗口完成养号，等待验证码")
    assert got == "当前进度与阻塞点：已在 TikTok 窗口完成养号，等待验证码"
    assert _clean_markdown_snippet("当前进度：\n") == ""

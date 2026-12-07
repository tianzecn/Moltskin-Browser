"""Offline unit tests for Moltskin's 12-platform CLI (`moltskin/site_cli.py`)."""

from __future__ import annotations

import json
import pytest

from moltskin import site_cli


def test_site_directory_has_14_platforms_and_211_actions():
    directory = site_cli.list_site_directory()
    assert directory["platforms_count"] == 14
    assert directory["actions_count"] == 211
    keys = {s["platform"] for s in directory["builtin_sites"]}
    assert keys == {
        "youtube", "x", "tiktok", "instagram", "linkedin", "bilibili",
        "douyin", "xhs", "amazon", "reddit", "github", "hn", "threads", "facebook",
    }
    ext_names = {e["name"] for e in directory["external_official_clis"]}
    assert {"douyin-open-cli", "gh"} <= ext_names


def test_platform_aliases_resolve_cleanly():
    assert site_cli.resolve_platform("yt") == "youtube"
    assert site_cli.resolve_platform("twitter") == "x"
    assert site_cli.resolve_platform("ig") == "instagram"
    assert site_cli.resolve_platform("bili") == "bilibili"
    assert site_cli.resolve_platform("dy") == "douyin"
    assert site_cli.resolve_platform("xiaohongshu") == "xhs"
    assert site_cli.resolve_platform("amz") == "amazon"
    assert site_cli.resolve_platform("li") == "linkedin"
    assert site_cli.resolve_platform("gh") == "github"


@pytest.mark.parametrize(
    ("platform", "action", "query", "expected_sub"),
    [
        ("youtube", "search", "AI agent", "youtube.com/results?search_query=AI+agent"),
        ("youtube", "channel", "@JeffSu", "youtube.com/@JeffSu/videos"),
        ("youtube", "transcript", "FwOTs4UxQS4", "youtube.com/watch?v=FwOTs4UxQS4"),
        ("x", "search", "moltskin", "x.com/search?q=moltskin"),
        ("x", "profile", "@elonmusk", "x.com/elonmusk"),
        ("tiktok", "profile", "@tiktok", "tiktok.com/@tiktok"),
        ("ig", "profile", "@instagram", "instagram.com/instagram/"),
        ("linkedin", "jobs", "AI Engineer", "linkedin.com/jobs/search/?keywords=AI+Engineer"),
        ("bili", "user", "946974", "space.bilibili.com/946974/video"),
        ("bili", "video", "BV1ypkyzWEus", "bilibili.com/video/BV1ypkyzWEus"),
        ("dy", "hot", "", "douyin.com/hot"),
        ("xhs", "search", "效率工具", "xiaohongshu.com/search_result?keyword="),
        ("amazon", "product", "B09B8V1LZ3", "amazon.com/dp/B09B8V1LZ3"),
        ("reddit", "hot", "LocalLLaMA", "reddit.com/r/LocalLLaMA/hot/"),
        ("github", "trending", "", "github.com/trending"),
        ("hn", "top", "", "news.ycombinator.com/"),
    ],
)
def test_build_site_url_all_platforms(platform: str, action: str, query: str, expected_sub: str):
    url = site_cli.build_site_url(platform, action, query)
    assert expected_sub in url


def test_format_site_output_json_md_table():
    sample = {
        "platform": "youtube",
        "action": "search",
        "query": "AI agent",
        "mode": "isolated_browser",
        "elapsed_ms": 96,
        "count": 1,
        "items": [{"title": "AI Agents Explained", "author": "Jeff Su", "url": "https://youtu.be/abc"}],
    }
    as_json = json.loads(site_cli.format_site_output(sample, "json"))
    assert as_json["count"] == 1

    as_md = site_cli.format_site_output(sample, "md")
    assert "| # |" in as_md and "AI Agents Explained" in as_md

    as_table = site_cli.format_site_output(sample, "table")
    assert "[youtube search] AI agent (96ms · isolated_browser)" in as_table
    assert "AI Agents Explained" in as_table

    dir_md = site_cli.format_site_output(site_cli.list_site_directory(), "md")
    assert "14 Platforms · 211 Actions" in dir_md


def test_run_site_action_validation_errors():
    class _DummySession:
        pass

    with pytest.raises(ValueError, match="Unknown platform"):
        site_cli.run_site_action(_DummySession(), "unknown_site", "search", query="x")

    with pytest.raises(ValueError, match="Unsupported action"):
        site_cli.run_site_action(_DummySession(), "youtube", "nonexistent", query="x")

    with pytest.raises(ValueError, match="requires a target"):
        site_cli.run_site_action(_DummySession(), "amazon", "product", query="")


def test_tier1_fast_path_skipped_when_default_profile_has_proxy(monkeypatch):
    """Fail-closed OPSEC: never bypass a proxy-bound default profile via direct urllib."""
    fast_called = {"count": 0}

    def _fake_fast(*_a, **_kw):
        fast_called["count"] += 1
        return {"platform": "hn", "action": "top", "mode": "fast_api", "items": [{"title": "Direct"}]}

    monkeypatch.setattr(site_cli, "_try_direct_fast_path", _fake_fast)

    class _ProxiedSession:
        def __init__(self):
            self.used_profile = ""

        def list_profiles(self):
            return [{"id": "p_hn", "name": "agent-hn", "proxy_id": "px_us_1"}]

        def use_profile(self, name, **_kw):
            self.used_profile = name
            return {"id": "p_hn", "name": name}

        def open_or_reuse_tab(self, url, **_kw):
            return {"target_id": "t1", "url": url, "reused": False, "navigated": True, "previous_url": ""}

        def js(self, _expr, **_kw):
            return {
                "result": {
                    "url": "https://news.ycombinator.com/",
                    "title": "Hacker News",
                    "items": [{"title": "Via Proxy Browser"}],
                }
            }

    sess = _ProxiedSession()
    res = site_cli.run_site_action(sess, "hn", "top", limit=5)
    assert fast_called["count"] == 0
    assert res["mode"] == "isolated_browser"
    assert sess.used_profile == "agent-hn"
    assert res["items"][0]["title"] == "Via Proxy Browser"


def test_tier2_tab_reuse_skips_stale_previous_dom_before_navigation_commits():
    """Reusing an existing search tab must ignore stale DOM until location leaves previous_url."""
    old_url = "https://www.youtube.com/results?search_query=old+topic"
    new_url = "https://www.youtube.com/results?search_query=moltskin"

    class _ReusedTabSession:
        def __init__(self):
            self.polls = 0

        def list_profiles(self):
            return [{"id": "p_yt", "name": "YouTube · 频道主号"}]

        def use_profile(self, name, **_kw):
            return {"id": "p_yt", "name": name}

        def open_or_reuse_tab(self, url, **_kw):
            return {
                "target_id": "t_yt",
                "url": url,
                "reused": True,
                "navigated": True,
                "previous_url": old_url,
            }

        def js(self, _expr, **_kw):
            self.polls += 1
            if self.polls == 1:
                # Stale DOM from previous search before navigation commits
                return {"result": {"url": old_url, "title": "old topic - YouTube", "items": [{"title": "Stale Result"}]}}
            if self.polls == 2:
                # Blank transition state
                return {"result": {"url": "about:blank", "title": "", "items": [{"title": "Blank"}]}}
            return {"result": {"url": new_url, "title": "moltskin - YouTube", "items": [{"title": "Fresh Moltskin Result"}]}}

    sess = _ReusedTabSession()
    res = site_cli.run_site_action(sess, "youtube", "search", query="moltskin", wait_seconds=3.0)
    assert sess.polls == 3
    assert res["url"] == new_url
    assert res["items"] == [{"title": "Fresh Moltskin Result"}]


def test_chromium_patch_orthogonality_and_geolocation_ownership():
    """Each upstream Chromium file is touched by at most 1 patch; geolocation lives in 0007."""
    from pathlib import Path
    import re

    patch_dir = Path(__file__).resolve().parents[1] / "chromium" / "patches"
    patches = sorted(patch_dir.glob("*.patch"))
    assert len(patches) == 10

    file_owners: dict[str, str] = {}
    for p in patches:
        text = p.read_text(encoding="utf-8")
        for m in re.finditer(r"^diff --git a/(.+?) b/(.+?)$", text, flags=re.MULTILINE):
            path = m.group(2)
            assert path not in file_owners, f"{path} touched by both {file_owners[path]} and {p.name}"
            file_owners[path] = p.name

    assert file_owners["content/browser/web_contents/web_contents_impl.cc"] == "0007-webrtc-geolocation-and-network.patch"
    assert file_owners["services/device/geolocation/geolocation_impl.cc"] == "0007-webrtc-geolocation-and-network.patch"
    assert file_owners["content/child/runtime_features.cc"] == "0010-cdp-and-automation-stealth.patch"
    p07_text = (patch_dir / "0007-webrtc-geolocation-and-network.patch").read_text(encoding="utf-8")
    assert "current_result_->get_position()->timestamp = base::Time::Now();" in p07_text


def test_site_cli_passive_network_intercept_douyin_and_bilibili():
    """Passive CDP Network JSON interception returns rich exact integers with mode='network_intercept'."""
    class _NetInterceptSession:
        def __init__(self, captures):
            self._captures = captures
            self.dom_called = 0

        def list_profiles(self):
            return [{"id": "p1", "name": "cli-douyin"}]

        def use_profile(self, name, **_kw):
            return {"id": "p1", "name": name}

        def capture_network_json(self, url, patterns, **_kw):
            return {"target_id": "t1", "url": url, "captures": self._captures}

        def open_or_reuse_tab(self, url, **_kw):
            raise AssertionError("Should not re-navigate when network capture succeeds")

        def js(self, _expr, **_kw):
            self.dom_called += 1
            return {"result": {"items": []}}

    # 1. Douyin profile: user/profile/other + aweme/post
    dy_sess = _NetInterceptSession([
        {
            "url": "https://www.douyin.com/aweme/v1/web/user/profile/other/?sec_user_id=abc",
            "data": {
                "user": {
                    "nickname": "数码测评师",
                    "unique_id": "tech_demo",
                    "follower_count": 128450,
                    "following_count": 42,
                    "total_favorited": 3910200,
                    "aweme_count": 88,
                    "signature": "真实测评",
                }
            },
        },
        {
            "url": "https://www.douyin.com/aweme/v1/web/aweme/post/?sec_user_id=abc",
            "data": {
                "aweme_list": [
                    {
                        "aweme_id": "73000123456",
                        "desc": "实测 USB-C 扩展坞",
                        "statistics": {"digg_count": 12483, "comment_count": 412, "play_count": 983412},
                    }
                ]
            },
        },
    ])
    dy_res = site_cli.run_site_action(dy_sess, "douyin", "profile", query="https://www.douyin.com/user/abc", limit=5)
    assert dy_res["mode"] == "network_intercept"
    assert dy_sess.dom_called == 0
    assert dy_res["profile_meta"]["followers"] == 128450
    assert dy_res["items"][0]["likes"] == 12483
    assert dy_res["items"][0]["url"] == "https://www.douyin.com/video/73000123456"

    # 2. Bilibili comments: extracts exact author, text, and like counts
    bili_sess = _NetInterceptSession([
        {
            "url": "https://api.bilibili.com/x/v2/reply/wbi/main?oid=123",
            "data": {
                "data": {
                    "replies": [
                        {
                            "member": {"uname": "热评用户A"},
                            "content": {"message": "非常实用的工具"},
                            "like": 1520,
                            "rcount": 34,
                        }
                    ]
                }
            },
        }
    ])
    bili_res = site_cli.run_site_action(bili_sess, "bilibili", "comments", query="BV1ypkyzWEus", limit=5)
    assert bili_res["mode"] == "network_intercept"
    assert bili_res["items"][0]["author"] == "热评用户A"
    assert bili_res["items"][0]["likes"] == 1520


def test_site_cli_passive_network_falls_back_to_dom_without_double_navigate():
    """When passive Network capture yields 0 matching JSONs, fall back to DOM without re-navigating."""
    class _FallbackSession:
        def __init__(self):
            self.nav_calls = 0
            self.dom_calls = 0

        def list_profiles(self):
            return [{"id": "p_yt", "name": "YouTube · 频道主号"}]

        def use_profile(self, name, **_kw):
            return {"id": "p_yt", "name": name}

        def capture_network_json(self, url, patterns, **_kw):
            return {"target_id": "t1", "url": url, "captures": []}

        def open_or_reuse_tab(self, url, **_kw):
            self.nav_calls += 1
            return {"target_id": "t1", "url": url}

        def js(self, _expr, **_kw):
            self.dom_calls += 1
            return {
                "result": {
                    "url": "https://www.youtube.com/results?search_query=ai",
                    "title": "ai - YouTube",
                    "items": [{"title": "SSR Fallback Video", "url": "https://www.youtube.com/watch?v=123"}],
                }
            }

    sess = _FallbackSession()
    res = site_cli.run_site_action(sess, "douyin", "search", query="ai", wait_seconds=2.0)
    assert sess.nav_calls == 0
    assert sess.dom_calls == 1
    assert res["mode"] == "isolated_browser"
    assert res["items"][0]["title"] == "SSR Fallback Video"


def test_window_fetch_allowlist_proxy_safe_and_circuit_breaker(monkeypatch):
    """Option 1: allowlisted unsigned endpoints run in isolated world and trip breaker on 429/403."""
    site_cli._window_fetch_last_at.clear()
    site_cli._window_fetch_cooldown_until.clear()
    monkeypatch.setattr(site_cli, "_WINDOW_FETCH_MIN_INTERVAL_SEC", 0.0)

    assert site_cli._is_allowed_window_fetch_url("https://www.reddit.com/r/LocalLLaMA/hot.json")
    assert site_cli._is_allowed_window_fetch_url("https://api.bilibili.com/x/web-interface/popular")
    assert not site_cli._is_allowed_window_fetch_url("https://www.douyin.com/aweme/v1/web/aweme/post/")
    assert not site_cli._is_allowed_window_fetch_url("http://www.reddit.com/r/LocalLLaMA/hot.json")

    class _WindowFetchSession:
        def __init__(self, reply):
            self._reply = reply
            self.isolated_flags = []

        def list_profiles(self):
            return [{"id": "p_rd", "name": "Reddit · 社区口碑号", "proxy_id": "px_1"}]

        def use_profile(self, name, **_kw):
            return {"id": "p_rd", "name": name}

        def open_or_reuse_tab(self, url, **_kw):
            return {"target_id": "t_rd", "url": url}

        def js(self, _expr, *, isolated=False, **_kw):
            self.isolated_flags.append(isolated)
            return {"result": self._reply}

    # 1. Success path returns mode='window_fetch' strictly inside isolated world
    ok_sess = _WindowFetchSession({
        "ok": True,
        "payloads": [{
            "data": {
                "children": [{
                    "data": {
                        "title": "Local LLM Benchmark",
                        "author": "dev_user",
                        "subreddit_name_prefixed": "r/LocalLLaMA",
                        "score": 842,
                        "num_comments": 95,
                        "permalink": "/r/LocalLLaMA/comments/abc/local_llm/",
                    }
                }]
            }
        }],
    })
    res = site_cli.run_site_action(ok_sess, "reddit", "hot", query="LocalLLaMA", limit=5)
    assert res["mode"] == "window_fetch"
    assert ok_sess.isolated_flags == [True]
    assert res["items"][0]["title"] == "Local LLM Benchmark"
    assert res["items"][0]["points"] == 842

    # 2. HTTP 429 trips circuit breaker and returns login_required=True cleanly
    rl_sess = _WindowFetchSession({"blocked_status": 429, "url": "https://www.reddit.com/r/LocalLLaMA/hot.json"})
    res_429 = site_cli.run_site_action(rl_sess, "reddit", "hot", query="LocalLLaMA", limit=5)
    assert res_429["mode"] == "window_fetch"
    assert res_429["login_required"] is True
    assert "429" in res_429["hint"]
    assert "reddit:p_rd" in site_cli._window_fetch_cooldown_until

    # Clean up global breaker state for subsequent tests
    site_cli._window_fetch_last_at.clear()
    site_cli._window_fetch_cooldown_until.clear()

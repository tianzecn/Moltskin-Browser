"""所属模块：新增窗口选择模块、各模块只看到自己的窗口、旧窗口自动归类。"""

from __future__ import annotations
from moltskin.services.core.web_templates import render_index_html

import pytest
from fastapi.testclient import TestClient

from moltskin.services.core import db, main
from moltskin.services.core.security import get_token


@pytest.fixture
def api(data_dir):
    db.init_db()
    with TestClient(main.app, headers={"Authorization": f"Bearer {get_token()}"}) as client:
        yield client


def _make(api, name, **extra):
    r = api.post("/api/v1/profiles", json={"name": name, "headless": True, **extra})
    r.raise_for_status()
    return r.json()["data"]


def test_module_is_saved_returned_filterable_and_validated(api):
    a = _make(api, "社媒甲", module="social")
    b = _make(api, "采集乙", module="scraper")
    c = _make(api, "未选丙")
    d = _make(api, "双模块丁", modules=["scraper", "social"])
    assert (a["module"], b["module"], c["module"], d["module"]) == ("social", "scraper", "", "social,scraper")
    assert (a["modules"], b["modules"], c["modules"], d["modules"]) == (["social"], ["scraper"], [], ["social", "scraper"])

    items = {p["name"]: p["modules"] for p in api.get("/api/v1/profiles?page_size=200").json()["data"]["items"]}
    assert items == {"社媒甲": ["social"], "采集乙": ["scraper"], "未选丙": [], "双模块丁": ["social", "scraper"]}

    assert api.post("/api/v1/profiles", json={"name": "坏模块", "headless": True, "module": "nope"}).status_code == 422
    assert api.post("/api/v1/profiles", json={"name": "坏多选", "headless": True, "modules": ["social", "nope"]}).status_code == 422

    # module-only PATCH must persist (both single string and multi-select list)
    patched = api.patch(f"/api/v1/profiles/{c['id']}", json={"modules": ["ecommerce", "scraper"]}).json()["data"]
    assert patched["module"] == "ecommerce,scraper"
    assert patched["modules"] == ["ecommerce", "scraper"]
    assert api.get(f"/api/v1/profiles/{c['id']}").json()["data"]["modules"] == ["ecommerce", "scraper"]
    assert api.patch(f"/api/v1/profiles/{c['id']}", json={"module": "bogus"}).status_code == 422


def test_batch_module_move_and_duplicate_keeps_module(api):
    a = _make(api, "批量一", module="social")
    b = _make(api, "批量二", module="social")
    res = api.post("/api/v1/profiles/batch", json={"action": "module", "ids": [a["id"], b["id"]], "modules": ["ai_web", "scraper"]}).json()["data"]
    assert res["ok"] == 2 and res["failed"] == 0
    assert {api.get(f"/api/v1/profiles/{p['id']}").json()["data"]["module"] for p in (a, b)} == {"ai_web,scraper"}
    assert api.post("/api/v1/profiles/batch", json={"action": "module", "ids": [a["id"]], "module": "zzz"}).status_code == 422

    dup = api.post(f"/api/v1/profiles/{a['id']}/duplicate").json()["data"]
    assert dup["modules"] == ["ai_web", "scraper"]


def test_existing_windows_are_classified_once_and_choices_survive(api):
    # simulate windows created before the field existed: rows without a profile_modules entry
    shop = _make(api, "旧店铺", social_platform="amazon")
    _make(api, "旧AI窗", social_platform="chatgpt")
    _make(api, "旧社媒", social_platform="tiktok", account_username="@u")
    plain = _make(api, "旧普通")
    _make(api, "cli-bilibili")
    with db.session() as conn:
        conn.execute("DELETE FROM profile_modules")
        conn.execute("UPDATE profiles SET store_guard_enabled=1 WHERE id=?", (shop["id"],))
        assert db.ensure_profile_modules(conn) == 5
        # the user later changes one: a second pass must not overwrite it
        conn.execute("UPDATE profile_modules SET module='scraper' WHERE profile_id=?", (plain["id"],))
        assert db.ensure_profile_modules(conn) == 0

    mods = {p["name"]: p["module"] for p in api.get("/api/v1/profiles?page_size=200").json()["data"]["items"]}
    assert mods == {"旧店铺": "ecommerce", "旧AI窗": "ai_web", "旧社媒": "social", "旧普通": "scraper", "cli-bilibili": "scraper"}


def test_collect_window_only_lists_scraper_module_windows(api):
    s = _make(api, "采集窗", module="scraper")
    both = _make(api, "社媒兼采集", modules=["social", "scraper"])
    _make(api, "社媒窗", module="social")
    _make(api, "无模块窗")
    cands = api.get("/api/v1/scraper-ops/collect-window").json()["data"]["candidates"]
    assert [c["id"] for c in cands] == [s["id"], both["id"]]
    # the seq shown matches the global window numbering (4 windows, scraper ones are #1 and #2)
    assert [c["seq"] for c in cands] == [1, 2]
    made = api.put("/api/v1/scraper-ops/collect-window", json={"create_shared": True}).json()["data"]
    shared = next(c for c in made["candidates"] if c["name"] == "数据采集")
    assert api.get(f"/api/v1/profiles/{shared['id']}").json()["data"]["modules"] == ["scraper"]


def test_default_collect_window_seed_creates_clean_allowed_window(api):
    with db.session() as conn:
        pid = db.ensure_default_collect_window(conn, force=True)
        assert pid
        # second pass without force is a no-op
        assert db.ensure_default_collect_window(conn) is None

    prof = api.get(f"/api/v1/profiles/{pid}").json()["data"]
    assert prof["name"] == "数据采集"
    assert prof["modules"] == ["scraper"]
    assert prof["social_platform"] == ""
    assert prof["account_username"] == ""

    cw = api.get("/api/v1/scraper-ops/collect-window").json()["data"]
    assert cw["selected"] is not None and cw["selected"]["id"] == pid
    cand = next(c for c in cw["candidates"] if c["id"] == pid)
    assert cand["policy"] == "allow"
    assert cand["ops_account"] is False
    assert cand["is_default_clean"] is True


def test_profile_reorder_persists_full_and_subset_order(api):
    a = _make(api, "窗口A", module="social")
    b = _make(api, "窗口B", module="scraper")
    c = _make(api, "窗口C", module="social")
    d = _make(api, "窗口D", module="scraper")

    # Full reorder: move D to the front
    r1 = api.post("/api/v1/profiles/reorder", json={"ids": [d["id"], a["id"], b["id"], c["id"]]})
    assert r1.status_code == 200
    assert r1.json()["data"]["order"] == [d["id"], a["id"], b["id"], c["id"]]

    # Partial subset reorder (e.g. only social windows A and C swapped): D and B stay in slots 0 and 2
    r2 = api.post("/api/v1/profiles/reorder", json={"ids": [c["id"], a["id"]]})
    assert r2.status_code == 200
    assert r2.json()["data"]["order"] == [d["id"], c["id"], b["id"], a["id"]]

    # Persisted sort_order values reflect final order 1..4
    orders = {
        p["id"]: p["sort_order"]
        for p in api.get("/api/v1/profiles?page_size=200").json()["data"]["items"]
    }
    assert orders == {d["id"]: 1, c["id"]: 2, b["id"]: 3, a["id"]: 4}


def test_custom_website_url_persists_in_platform_accounts(api):
    prof = _make(
        api,
        "自定义站点窗",
        module="social",
        social_platform="custom",
        platform_credentials=[
            {"platform": "custom", "site_url": "app.example.com/login", "username": "alice@example.com"}
        ],
    )
    assert prof["platform_accounts"]["custom"]["site_url"] == "https://app.example.com/login"
    assert prof["platform_accounts"]["custom"]["username"] == "alice@example.com"

    # PATCH with updated custom URL persists
    updated = api.patch(
        f"/api/v1/profiles/{prof['id']}",
        json={
            "social_platform": "custom",
            "platform_credentials": [
                {"platform": "custom", "site_url": "https://portal.demo.io", "username": "alice@example.com"}
            ],
        },
    ).json()["data"]
    assert updated["platform_accounts"]["custom"]["site_url"] == "https://portal.demo.io"


def test_default_module_presets_seed_without_duplicating_existing_platforms(api):
    # Pre-create one TikTok social window and one Amazon ecommerce window
    _make(api, "我的 TikTok", module="social", social_platform="tiktok")
    _make(api, "我的 Amazon", module="ecommerce", social_platform="amazon")

    with db.session() as conn:
        inserted = db.ensure_default_module_presets(conn, force=True)
        # 10 social (minus 1 existing tiktok) + 6 ai_web + 4 ecommerce (minus 1 existing amazon) = 18
        assert inserted == 18
        # Second pass without force is a no-op
        assert db.ensure_default_module_presets(conn) == 0

    items = api.get("/api/v1/profiles?page_size=200").json()["data"]["items"]
    by_mod = {m: [p for p in items if m in p["modules"]] for m in ("social", "ai_web", "ecommerce")}
    assert len(by_mod["social"]) == 10
    assert len(by_mod["ai_web"]) == 6
    assert len(by_mod["ecommerce"]) == 4
    # Ecommerce preset windows have store_guard_enabled=True
    ecom_presets = [p for p in by_mod["ecommerce"] if p["name"] != "我的 Amazon"]
    assert all(p["store_guard_enabled"] is True for p in ecom_presets)


def test_collect_window_default_policy_promotes_and_switches_exclusively(api):
    a = _make(api, "采集窗A", module="scraper")
    b = _make(api, "采集窗B", module="scraper")

    r1 = api.put("/api/v1/scraper-ops/collect-window", json={"profile_id": a["id"], "policy": "default"}).json()["data"]
    assert r1["selected"]["id"] == a["id"]
    cands1 = {c["id"]: c for c in r1["candidates"]}
    assert cands1[a["id"]]["is_default"] is True and cands1[a["id"]]["policy"] == "allow"
    assert cands1[b["id"]]["is_default"] is False

    # Promote B to default -> B becomes selected/is_default, A remains allow but not default
    r2 = api.put("/api/v1/scraper-ops/collect-window", json={"profile_id": b["id"], "policy": "default"}).json()["data"]
    assert r2["selected"]["id"] == b["id"]
    cands2 = {c["id"]: c for c in r2["candidates"]}
    assert cands2[b["id"]]["is_default"] is True and cands2[b["id"]]["policy"] == "allow"
    assert cands2[a["id"]]["is_default"] is False and cands2[a["id"]]["policy"] == "allow"


def test_check_profile_version_accepts_3part_beta_versions(tmp_path):
    from moltskin.services.core import chromium

    # Legacy 3-segment beta version (e.g. 158.0.1-beta.41) upgrading to 159.0.8154.59 must succeed
    chromium.check_profile_version(tmp_path, "159.0.8154.59", "158.0.1-beta.41")
    # Downgrade from newer 3-segment beta version must still be blocked
    with pytest.raises(ValueError, match="已使用 Chromium 160.0.1-beta.1"):
        chromium.check_profile_version(tmp_path, "159.0.8154.59", "160.0.1-beta.1")
    # Garbage version string must still be rejected
    with pytest.raises(ValueError, match="数据版本格式异常"):
        chromium.check_profile_version(tmp_path, "159.0.8154.59", "not-a-version")


def test_system_update_check_detects_newer_github_release(api, monkeypatch):
    from moltskin.services.routers import system_settings

    system_settings._UPDATE_CACHE["ts"] = 0.0
    system_settings._UPDATE_CACHE["data"] = None
    monkeypatch.setattr(
        system_settings,
        "_fetch_github_releases",
        lambda: [
            {"tag_name": "chromium-kernels", "draft": False, "html_url": "https://example.com/kernels", "assets": []},
            {
                "tag_name": "v9.9.0",
                "name": "Moltskin v9.9.0",
                "draft": False,
                "html_url": "https://github.com/yushui2022/Moltskin-Browser/releases/tag/v9.9.0",
                "body": "新特性：支持一键更新",
                "assets": [
                    {"name": "Moltskin-9.9.0-arm64.dmg", "browser_download_url": "https://example.com/Moltskin-9.9.0-arm64.dmg"},
                ],
            },
        ],
    )
    res = api.get("/api/v1/system/update-check?force=1").json()["data"]
    assert res["has_update"] is True
    assert res["latest_version"] == "9.9.0"
    assert "v9.9.0" in res["release_url"]


def test_module_ui_wiring_in_static_assets():
    from moltskin.services.core import config

    html = render_index_html()
    assert 'id="fModule"' in html and 'id="bModule"' in html and 'id="fGroup"' not in html
    assert 'id="chooseMulti"' in html
    assert 'id="page-groups"' not in html and 'href="#/groups"' not in html
    js = (config.WEB_DIR / "js" / "profiles.js").read_text(encoding="utf-8")
    core_js = (config.WEB_DIR / "js" / "core.js").read_text(encoding="utf-8")
    assert "请至少选择 1 个所属模块" in js and "profileModulesOf" in core_js and "defaultNewWindowModule" in core_js

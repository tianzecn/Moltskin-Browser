"""Pages opened inside profile windows follow the panel's interface language.

The start page (workbench.html) and the runtime probe (runtime.html) run in a profile's own browser,
whose localStorage never sees the panel's language choice. The panel saves the language to the server,
the server marks those pages with it, and web/i18n.js translates them with the panel dictionaries.
"""

from __future__ import annotations

import html
import re
import subprocess

from fastapi.testclient import TestClient

from i18n_check import WEB_DIR, leaks, requires_node
from moltskin.services.core import db
from moltskin.services.core.main import app
from moltskin.services.core.security import get_token, workbench_signature

# Text the two pages render from script, with example values in place of the interpolated ones.
SCRIPT_SAMPLES = [
    "可读取测试像素", "读取值与测试色不同", "已阻止读取", "Canvas 2D 不可用", "WebGL 不可用", "调试扩展不可用",
    "扩展未提供型号", "文本已选中，可手动复制。", "请求未提供",
    "当前出口 1.2.3.4 与锁定白名单 5.6.7.8 不一致！", "当前出口 1.2.3.4 与店铺锁定的固定 IP 完全一致",
    "当前出口 1.2.3.4（建议在面板锁定此固定 IP）", "出口国家 (JP) 与目标站点 (US) 不一致", "出口位于 US，与 US 站匹配",
    "AS16509 Amazon.com, Inc. · 云主机机房段易触发亚马逊/TikTok 二审",
    "浏览器时区 (Asia/Tokyo) ≠ 代理时区 (America/New_York)", "WebRTC 锁代理 · 时区 America/New_York · 语言 en-US",
    "确认无误 · 进入 Amazon 卖家后台 ↗", "此工作台链接无效或会话已结束，请从当前环境重新打开。",
    "x86 · 64 位", "arm · 32 位", "191 个 · Samantha [en-US]",
]


def static_text(name: str) -> list[str]:
    """Chinese text nodes, labelled attributes and the title of a page, as written in its HTML."""
    source = (WEB_DIR / name).read_text(encoding="utf-8")
    body = re.sub(r"<(script|style)\b[^>]*>[\s\S]*?</\1>", "", source, flags=re.I)
    found = {html.unescape(re.sub(r"\s+", " ", m)).strip() for m in re.findall(r">([^<>]+)<", body)}
    found |= {html.unescape(m).strip() for m in re.findall(r'(?:placeholder|title|aria-label)\s*=\s*"([^"]+)"', body)}
    found |= set(re.findall(r"<title>([^<]+)</title>", source))
    return sorted(text for text in found if re.search(r"[一-鿿]", text))


def put_lang(client: TestClient, lang: str):
    return client.put("/api/v1/settings", json={"ui_lang": lang}, headers={"Authorization": "Bearer " + get_token()})


def test_panel_language_is_saved_and_checked(data_dir):
    with TestClient(app) as client:
        assert put_lang(client, "de").raise_for_status().json()["data"]["ui_lang"] == "de"
        rejected = put_lang(client, "xx")
        assert rejected.status_code == 422 and rejected.json()["error"]["code"] == "INVALID_UI_LANG"
        assert db.get_setting("ui_lang") == "de"


def test_panel_keeps_the_server_copy_of_its_language_current():
    source = (WEB_DIR / "js" / "core.js").read_text(encoding="utf-8")
    assert 'JSON.stringify({ ui_lang: lang })' in source
    assert 'window.addEventListener("moltskin:langchange", saveUiLang)' in source


def test_runtime_page_is_marked_with_the_panel_language(data_dir):
    with TestClient(app) as client:
        page = client.get("/runtime.html").raise_for_status()
        assert '<html lang="zh-CN" dir="ltr" data-ui-lang="zh-CN">' in page.text
        put_lang(client, "ar").raise_for_status()
        page = client.get("/runtime.html").raise_for_status()
        assert '<html lang="ar" dir="rtl" data-ui-lang="ar">' in page.text
        assert '<script src="/i18n.js" defer></script>' in page.text
        policy = page.headers["content-security-policy"]
        assert "script-src 'self' 'unsafe-inline'" in policy and "connect-src 'self'" in policy
        # what the page loads is served without the manager token
        assert client.get("/i18n.js").status_code == 200 and client.get("/i18n/ar.json").status_code == 200
        assert client.get("/js/i18n-patterns.js").status_code == 200


def test_start_page_and_its_expired_link_page_are_marked_with_the_panel_language(data_dir):
    with TestClient(app) as client:
        put_lang(client, "ja").raise_for_status()
        headers = {"Authorization": "Bearer " + get_token()}
        profile = client.post("/api/v1/profiles", json={"name": "QA", "engine": "chromium"}, headers=headers).raise_for_status().json()["data"]
        sid = "ss_0123456789ab"
        with db.session() as conn:
            conn.execute("UPDATE profiles SET last_session_id=? WHERE id=?", (sid, profile["id"]))
            conn.execute("INSERT INTO sessions(id,profile_id,state,started_at,browser_version) VALUES (?,?,?,?,?)",
                         (sid, profile["id"], "running", db.now(), "159.0"))
        page = client.get(f"/workbench/{sid}/{workbench_signature(sid)}").raise_for_status()
        assert '<html lang="ja" dir="ltr" data-ui-lang="ja">' in page.text
        assert '<script src="/i18n.js" defer></script>' in page.text
        assert "script-src 'self' 'unsafe-inline'" in page.headers["content-security-policy"]
        expired = client.get(f"/workbench/ss_ffffffffffff/{'0' * 64}")
        assert expired.status_code == 404
        assert '<html lang="ja" dir="ltr" data-ui-lang="ja">' in expired.text and "/i18n.js" in expired.text


@requires_node
def test_the_page_language_wins_over_the_profile_local_choice():
    script = r"""
const fs = require("fs"), vm = require("vm"), path = require("path");
const web = process.argv[1];
const sandbox = {
  window: { addEventListener(){}, dispatchEvent(){} },
  document: { readyState: "loading",
    documentElement: { getAttribute(k){ return k === "data-ui-lang" ? "ja" : null; }, setAttribute(){}, removeAttribute(){} },
    body: null, createTreeWalker(){ return { nextNode(){ return null; } }; },
    addEventListener(){}, querySelector(){ return null; }, querySelectorAll(){ return []; } },
  localStorage: { getItem(){ return "en"; }, setItem(){} },
  CustomEvent: function(){}, NodeFilter: {}, queueMicrotask, fetch: async () => ({ ok: false }), setTimeout, Intl,
};
sandbox.window.window = sandbox.window; sandbox.window.document = sandbox.document;
vm.createContext(sandbox);
vm.runInContext(fs.readFileSync(path.join(web, "i18n.js"), "utf8"), sandbox);
process.stdout.write(sandbox.window.MoltskinI18n.getLang());
"""
    out = subprocess.run(["node", "-e", script, str(WEB_DIR)], capture_output=True, text=True, check=True).stdout
    assert out == "ja"


@requires_node
def test_profile_window_pages_are_translated_in_every_language():
    texts = static_text("runtime.html") + static_text("workbench.html") + SCRIPT_SAMPLES
    assert len(texts) > 100
    assert leaks(texts) == {}


def test_profile_window_pages_format_names_and_dates_in_the_page_language():
    for name in ("runtime.html", "workbench.html"):
        script = "".join(re.findall(r"<script>([\s\S]*?)</script>", (WEB_DIR / name).read_text(encoding="utf-8")))
        assert 'const PAGE_LANG = document.documentElement.lang || "zh-CN";' in script
        assert not re.search(r"""(?:DisplayNames|DateTimeFormat|toLocale\w*String)\(\s*\[?["']zh""", script), name
        assert 'join("、")' not in script, name

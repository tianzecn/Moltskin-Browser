"""The scraper API market and the sidebar update check must be fully translated in every UI language.

The endpoint catalog comes from the backend, so every title, description, placeholder and category
it serves is checked automatically: adding an endpoint without translations fails here.
"""

from __future__ import annotations

import json
from pathlib import Path
import re
import shutil
import subprocess

import pytest

from moltskin.services.core import db, scraper_ops

WEB_DIR = Path(__file__).resolve().parents[1] / "web"
HAN_RE = re.compile(r"[一-鿿]")
SIMP_ONLY_RE = re.compile(
    r"[们这没为进开关设浏览账态页缓唤驻软户绑检测选择删编辑复粘贴导录码钥盘执创暂无败错误试联网级统计详预规则权调]"
)
LANGS = ("zh-TW", "en", "ja", "ko", "ru", "uk", "pt", "vi", "th", "hi", "de", "es", "fr", "it", "pl", "tr", "id", "fa", "ar")
# Example search terms for Chinese platforms stay as typed there (longest first, so 数码测评 goes before 数码).
KEEP_TERMS = ("数码测评", "独立开发", "影视飓风", "效率工具", "桌面好物", "数码", "效率")

MARKET_UI = [
    # Cards, filters and the empty state
    "免登录", "建议登录", "需登录", "公共直连", "指纹窗口", "调试", "运行中", "已有结果", "失败", "全部",
    "没有匹配的接口", "换个关键词，或者", "清除全部筛选", "最近调用", "清空",
    "本机上次实测耗时", "真机实测参考耗时", "点击调试，或拖入右侧 AI 对话直接调用",
    # Debug drawer
    "返回字段", "输入参数…", "该接口无需参数，直接点击「运行」", "query 参数", "query 参数（无需填写）", "必填", "可选", "示例",
    "未指定（运行时选择）", "运行中 · 秒级复用", "待命窗口",
    "该接口默认走公共接口直连；若默认窗口绑定了代理会自动改走窗口以防 IP 泄露",
    "在终端运行（需本机 Moltskin 服务已启动）", "本机 HTTP 接口 · 将 $MOLTSKIN_TOKEN 替换为面板访问 Token",
    "请先填写 query 参数", "回车也可运行", "重新运行", "运行",
    # Results
    "还没有运行", "填写 query 参数后按回车或点击「运行」，响应会显示在这里", "已用时", "优先走公共接口直连",
    "复用隔离指纹窗口提取页面数据", "可以关闭抽屉继续浏览其他接口，完成后会提示", "调用失败", "未知错误", "重试", "检查指纹窗口",
    "API 直连", "隔离世界白名单 fetch 直连（走窗口代理与 Cookie，零页面渲染）",
    "CDP Network 旁路截获原始 JSON（零逆向、零 DOM 解析）", "隔离指纹窗口 DOM 提取",
    "已休眠", "需登录验证", "已存入", "复制全部字幕", "复制链接", "接口响应结果", "标题 / 作者", "核心指标",
    "没有提取到数据", "换个参数，或先在对应指纹窗口登录 / 预热该平台后再试",
    "播放", "赞", "热度", "今日", "评论", "弹幕", "价格", "评分", "评价", "地点", "时间", "时长",
    "账号名称", "账号标识", "订阅 / 粉丝", "粉丝数", "关注数", "获赞总数", "作品数", "帖子数", "笔记数", "主页简介", "简介",
    # Toasts
    "这个接口需要在浏览器窗口里运行：请先在左侧「采集窗口」里指定窗口，或在下方「执行窗口」里选择一个",
    "已复制链接", "已复制完整字幕", "已复制调用代码", "存入结果库失败", "加载采集接口目录失败",
    # Rendered with values
    "14 平台", "27 公共直连", "115 免登录", "2 条", "3 段", "实测 96 ms", "运行中 1.2s", "条目 #3",
    "正在调用 /site/youtube/search · AI agent", "字幕 · 3 段 · en",
    "⚡ 窗口直连 · cli-youtube", "⚡ 旁路 JSON · cli-youtube", "窗口 · cli-youtube",
    "视频关键词搜索 完成：2 条 · 120 ms", "视频关键词搜索 完成：120 ms", "视频关键词搜索 失败：timeout",
    "视频关键词搜索 · AI agent", "已识别链接 → 视频关键词搜索", "已复制 3 条链接",
    "已存入「YouTube 搜索」2 条，可在结果库导出 CSV / Markdown", "采集窗口（cli-youtube）", "cli-youtube · 已绑代理",
    "该平台触发了登录墙或验证。请到「管理指纹窗口」打开「cli-youtube」手动登录一次，之后即可免登录复用。",
    "YouTube · 搜索", "抖音 (Douyin) · 热榜趋势", "小红书 (Xiaohongshu) · 用户主页", "Bilibili (B站) · 作品详情",
    # Sidebar update check and the settings update card
    "检查更新", "检查中…", "发现新版本", "检查更新失败", "前往下载更新", "已是最新版本",
    "发现新版本 v1.2.0", "当前已是最新版本（v1.0.1）", "当前已是最新版本 v1.0.1",
    "发现新版本 v1.2.0（48 MB）。升级仅替换客户端程序，全部浏览器窗口、Cookie 登录态与本地配置 100% 保留。",
    "发现新版本 v1.2.0。升级仅替换客户端程序，全部浏览器窗口、Cookie 登录态与本地配置 100% 保留。",
    "当前运行版本已是最新发行版；所有窗口指纹、Cookie 登录态与代理数据均独立存储于本地数据目录。",
]

NODE = r"""
const fs = require("fs"), vm = require("vm"), path = require("path");
const web = process.argv[1];
const { inputs, langs } = JSON.parse(fs.readFileSync(0, "utf8"));
const sandbox = {
  window: { addEventListener(){}, dispatchEvent(){} },
  document: { readyState: "loading",
    documentElement: { getAttribute(){ return null; }, setAttribute(){}, removeAttribute(){} },
    body: { getAttribute(){ return null; }, setAttribute(){}, querySelectorAll(){ return []; } },
    createTreeWalker(){ return { nextNode(){ return null; } }; },
    addEventListener(){}, querySelector(){ return null; }, querySelectorAll(){ return []; } },
  localStorage: { getItem(){ return "en"; }, setItem(){} },
  CustomEvent: function(){}, NodeFilter: {}, queueMicrotask, fetch: async () => ({ ok: false }), setTimeout, Intl,
};
sandbox.window.window = sandbox.window;
sandbox.window.document = sandbox.document;
sandbox.window.localStorage = sandbox.localStorage;
vm.createContext(sandbox);
vm.runInContext(fs.readFileSync(path.join(web, "js", "i18n-patterns.js"), "utf8"), sandbox);
vm.runInContext(fs.readFileSync(path.join(web, "i18n.js"), "utf8"), sandbox);
const i18n = sandbox.window.MoltskinI18n;
const out = {};
for (const lang of langs) {
  i18n._registerDict(lang, JSON.parse(fs.readFileSync(path.join(web, "i18n", `${lang}.json`), "utf8")));
  out[lang] = inputs.map((s) => i18n.t(s, lang));
}
process.stdout.write(JSON.stringify(out));
"""


def translate(inputs: list[str]) -> dict[str, list[str]]:
    proc = subprocess.run(
        ["node", "-e", NODE, str(WEB_DIR)],
        input=json.dumps({"inputs": inputs, "langs": LANGS}, ensure_ascii=False),
        text=True, capture_output=True, check=True,
    )
    return json.loads(proc.stdout)


def catalog_strings() -> list[str]:
    """Every catalog text the market shows: site names, categories, and each endpoint's texts."""
    directory = scraper_ops.get_site_cli_directory()
    shown: set[str] = {category["label"] for category in directory["categories"]}
    for site in directory["sites"]:
        shown.add(site["label"])
        shown.add(re.sub(r"\s*\(.*\)$", "", site["label"]))  # cards and filters drop the part in parentheses
        for meta in site["actions_meta"]:
            shown.update(meta.get(key) or "" for key in ("title", "label", "description", "placeholder", "category_label"))
    return sorted(text for text in shown if HAN_RE.search(text))


def leaks(inputs: list[str]) -> dict[str, list[tuple[str, str]]]:
    found: dict[str, list[tuple[str, str]]] = {}
    for lang, outputs in translate(inputs).items():
        known = json.loads((WEB_DIR / "i18n" / f"{lang}.json").read_text(encoding="utf-8"))["static"]
        for src, out in zip(inputs, outputs):
            rest = out
            for term in KEEP_TERMS:
                rest = rest.replace(term, "")
            if lang in ("zh-TW", "ja"):
                # Many strings read the same there (商品, 字幕, a rendered "3 段"), so an unchanged plain
                # string is a leak only when the dictionary has no entry for it.
                plain = " · " not in src and not re.search(r"\d", src)
                bad = bool(SIMP_ONLY_RE.search(rest)) or (plain and out == src and src not in known)
            else:
                bad = bool(HAN_RE.search(rest))
            if bad:
                found.setdefault(lang, []).append((src, out))
    return found


pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node is required to evaluate web/i18n.js")


def test_every_catalog_endpoint_is_translated_in_every_language(data_dir):
    db.init_db()
    strings = catalog_strings()
    assert len(strings) > 500  # titles, descriptions and placeholders of all 211 endpoints
    found = leaks(strings)
    assert found == {}, {lang: items[:5] for lang, items in found.items()}


def test_market_and_sidebar_ui_text_is_translated_in_every_language():
    found = leaks(MARKET_UI)
    assert found == {}, {lang: items[:5] for lang, items in found.items()}


def test_chinese_example_search_terms_stay_as_typed():
    placeholder = "输入 B 站搜索词，例如 独立开发"
    outputs = translate([placeholder])
    assert outputs["en"][0] != placeholder
    assert all("独立开发" in outputs[lang][0] for lang in LANGS)

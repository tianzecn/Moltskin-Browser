"""The scraper API market and the sidebar update check must be fully translated in every UI language.

The endpoint catalog comes from the backend, so every title, description, placeholder and category
it serves is checked automatically: adding an endpoint without translations fails here.
"""

from __future__ import annotations

import re

from i18n_check import HAN_RE, LANGS, leaks, requires_node, translate
from moltskin.services.core import db, scraper_ops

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


pytestmark = requires_node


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

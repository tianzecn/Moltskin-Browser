"""Chinese text written into the panel scripts must reach every language translated.

The samples are the strings as the panel renders them (with example values in place of the
interpolated ones), taken from toasts, menus, dialogs, tooltips and table cells in web/js.
"""

from __future__ import annotations

import json
import re

from i18n_check import WEB_DIR, leaks, requires_node, translate

SAMPLES = [
    # ws-ecommerce.js store row subtitle
    "Amazon · US 站 · America/New_York · 打开前先测 IP · 3 Cookie",
    # profiles.js pagination button label
    "第 3 页",
    # cloud-sync.js upload all and same-named profiles
    "上传全部本机环境", "开始上传", "云端已有同名环境", "用云端取代本机", "两个都保留", "用云端取代",
    "这些本机环境和云端的环境同名。它们是不同的环境，各有自己的 Cookie 和登录状态，请逐个选择保留哪一份。",
    "需要时可以在回收站恢复它和它的浏览数据。",
    "把这台电脑上还没上传的 21 个环境加密上传到个人空间，同一账号的其他设备会自动下载它们。",
    "另有 3 个环境和云端的环境同名，这次不会上传，请在下方逐个选择。", "上传中 3/21…", "已上传 18 个环境",
    "2 个环境正在使用，关闭后再上传：TikTok Main、Amazon US", "1 个环境上传失败：Shop A",
    "本机的「TikTok Main」会移入回收站，改用云端的同名环境。", "本机的「TikTok Main」已移入回收站",
    "另一台设备上传过同一个环境", "这个环境已经和云端同步，不需要分开",
    "全部用云端取代", "全部保留", "全部取代", "这 21 个本机环境会移入回收站，改用云端的同名环境。",
    "这 21 个本机环境会作为独立的环境上传，云端的同名环境也会保留。", "处理中 3/21…", "已用云端取代 20 个环境", "已保留 21 个环境",
    "1 个环境正在使用，关闭后再处理：TikTok · 短视频主号", "2 个环境处理失败：Shop A、Amazon US",
    # agent.js
    "已保存窗口记忆", "移除接口", "3 轮", "取消置顶", "置顶对话", "展开其余 3 段", "没有找到「抖音」相关的对话", "清除搜索", "截图 2/3 · 未记录逐窗页面读取状态",
    "接口：youtube.search · 关键词：AI agent · 窗口：Main", "页面现场截图 · 触发登录或验证码限制（点击查看大图）", "页面现场截图 · 采集完成时的页面画面（点击查看大图）",
    "页面现场截图 · 本次未解析到列表数据，可直接查看页面实际状态（点击查看大图）", "点击放大查看完整截图", "采集页面现场截图", "仅预览前 10 条（共 58 条），导出文件包含全部数据",
    "暂无表格行，请切换 JSON 或现场截图查看", "复制 JSON", "导出：", "本次调用", "表格预览", "现场截图", "已截断，请点击下方 JSON 按钮导出完整文件", "已复制 JSON 到剪贴板",
    "复制失败，请使用导出 JSON 按钮", "页面截图", "未定位：价格", "页面读取 3/4 · 截图 4/4 · 指定文本全部定位 2/4 窗", "3 个窗口操作完成", "将新建",
    "绑定了社媒账号，不建议用于采集", "运营号", "选择采集窗口", "继续 (3)", "使用窗口：Main", "已选定 3 个窗口", "确认并发操控 3 个浏览器窗口", "120 字",
    "请帮我调用已拖入的采集接口（YouTube 搜索）并整理结果", "已引用窗口「Main」到 AI 对话", "已拖入采集接口「YouTube 搜索」",
    # core.js
    "未选择", "正在自动重连 (2/5)…", "重连中 (2/5)…", "点击复制账号：alice", "已加密保存", "查看明文密码", "隐藏密码", "点击查看绑定窗口：Main",
    "同平台 IP 关联风险：该代理与 Shop A 共用同一出口 IP，跨境电商店铺同 IP 登录容易触发关联风控。", "已清理 3 个已关闭窗口缓存，释放 120 MB（登录态已完整保留）",
    "已同步 3 条凭证（跳过 1 条重复）", "已填入：alice",
    # profiles.js
    "上下拖动可调整序号", "修改所属模块", "点击设置所属模块（支持多选）", "点击设置所属模块", "第 2 页", "20 条/页", "所属模块：社媒运营", "清除所属模块筛选", "标签：VIP", "全部模块",
    "Cookie Robot 自动养号", "仿真人工输入文本", "查看详情", "重新生成自洽画像", "内嵌实时操控（点击/输入/扫码）", "后台静默打开并内嵌操控", "一键仿真填入账密/2FA",
    "复制 2FA 动态码", "休眠省内存（保留标签页）", "导入配置（JSON）", "将重新生成一份随机指纹，Cookie 和登录状态保持不变。", "将选中的 3 个环境移入回收站？你可以恢复环境及其浏览数据。",
    "将「Main」移入回收站？你可以恢复环境及其浏览数据。", "Chromium · 移入于 2026-12-09 10:30", "8 GB（已保存）", "请至少选择 1 个所属模块", "设置所属模块（可多选）",
    "勾选目标模块（共 3 个窗口）", "勾选目标模块 · Main", "请至少勾选 1 个所属模块", "已设为「社媒运营」", "窗口序号已更新", "调整序号失败",
    # proxies.js
    "查看窗口 #3 · Main", "查看全部 5 个窗口", "没有匹配「US」的分组", "删除分组「US」？组内环境会变成未分组。", "删除「US-1」？请先解绑正在使用它的浏览器环境。", "删除「US-1」？",
    "同平台多窗口共用此代理：Shop A、Shop B", "原属：US", "可导入 3 条", "无效 3 条", "重复 3 条", "修改第 3 行", "第 3 行",
    # settings.js
    "凭证 #3", "12 项", "会话 #3", "请先关闭使用该内核的窗口", "已为本机外部 AI Agent 安装 moltskin-browser Skill", "已安装 Claude Code, Codex Skill",
    "发现新版本 v1.0.3（85 MB）。升级仅替换客户端程序，全部浏览器窗口、Cookie 登录态与本地配置 100% 保留。", "恢复会用备份里的数据库替换当前数据，当前数据库会自动留一份 .bak 副本。",
    "确定继续？", "已全局停用", "已启用", "删除「uBlock」？已分配该扩展的环境将不再加载它。", "目标环境　Main（p_123）", "TikTok 新号破冷启动（14 天）",
    "TikTok 新号破冷启动（14 天 · 自定义）", "批量打开完成：成功 3，失败 1", "批量打开完成：成功 3", "批量关闭完成：成功 3，失败 1", "批量关闭完成：成功 3",
    # social-suite.js
    "内置中控", "操控中 3m", "操控中", "Claude Code 正在操控该窗口 · 最近动作: click", "Claude Code 最近操控过该窗口（3 分钟前）",
    "TikTok · alice（点击管理该平台账密）", "TikTok · 未填账号（点击管理该平台账密）", "alice（点击管理账密）", "2/3 平台密码待输入", "企业邮箱登录链接",
    "请先在下方填写自定义网站链接", "请先勾选至少一个平台", "已将 3 个网址添加到启动页", "宫格自动平铺（Grid）", "横向并排对齐", "瀑布流层叠排列",
    # workspaces.js
    "账号窗口、定时发帖日历、自动养号与竞品监听", "已将「社媒运营」设为默认展示工作台", "已休眠释放内存", "已休眠释放内存（保留 3 个标签页）", "已无损休眠 3 个闲置窗口，释放约 900 MB 内存",
    "2026 年 12 月", "+3 项排期", "09:30 · ±15m 随机偏移", "共 5 条待排期素材", "已错峰排入 5 条社媒素材任务", "命中词：discount", "→ 归属 #3 Main",
    "3 篇/周 · 均播 12K", "爆款异动 · 120K 播", "14 天周期 · 每次 30 分钟", "TikTok · 30 分钟/次", "第 3 / 14 天",
    # ws-ai-web.js
    "点击修复真机画像与 WebRTC 锁代理", "出口 IP 已偏离锁定值 1.2.3.4，点击解除锁定", "锁定当前出口 IP，漂移时阻止启动", "采集权限", "「数据采集」设为允许完全使用",
    "恢复默认「数据采集」窗口", "尚未使用", "打开 3 次", "默认采集窗口", "优先调用", "默认免登录", "优先在此窗口直接调用数据采集，不再询问", "无需账号密码 · AI 助手与采集接口优先直接调用",
    "其他可选窗口", "共 5 个窗口 · 允许 3 · 拒绝 1", "暂无其他采集窗口；可点右上角「新建采集窗口」添加更多备用窗口", "还没有可用窗口，点右上角新建采集窗口", "加载采集窗口失败", "保存失败",
    "「数据采集」窗口已设为允许完全使用", "这是绑定了社媒账号的运营号窗口。设为允许后，助手采集时会直接使用它已登录的账号，不再询问，可能增加账号风控风险。确定吗？", "共 5 个账号窗口", "共 3 个账号窗口 / 5",
    "没有匹配的账号窗口", "还没有绑定社媒账号的窗口。点右上角「新建账号窗口」，在「社媒与账号」里选择平台并填写账号",
    # ws-ecommerce.js
    "店铺「Shop A」已标记为法人主账号。", "确认当前独享代理环境无误并继续打开窗口吗？", "#3 Shop A（当前 12 条 Cookie）", "已存 12 条 Cookie · 内置 4 个卖家后台书签",
    "WebRTC 锁代理 · 时区 America/New_York", "Amazon · US 站 · 检测通过前不会连接卖家后台，防止代理掉线暴露本机 IP", "目标站点 US 站", "Amazon · US 站",
    "Amazon · US 站 · 检测时间 12:30:00", "3 图", "移入回收站", "点击放大查看完整截图", "CreepJS 自检截图", "点击复制实时 6 位 2FA 验证码",
    "点击复制实时 6 位 2FA 验证码（账号：alice）", "检测到与同平台其他店铺共用同一个代理 IP，已禁止打开", "当前出口 IP 与锁定的固定 IP 不一致，点击解除重新校准",
    "已锁定固定出口 IP 1.2.3.4，点击解除", "上次检测识别为云服务器机房 IP (AWS)，高风控平台建议使用静态住宅宽带", "⛔ 与现有店铺撞 IP：Shop A",
    "地区：US · California · 时区：America/New_York · 延迟：120 ms",
    # ws-scraper.js
    "留空自动命名，如：Google 关键词搜索获客", "抓取 #3 Main", "已抓 12 条结果 · 查看导出 →", "已抓 12 条结果（3 个邮箱） · 查看导出 →", "3 个窗口轮流抓 · 每 5 页换号",
    "已存 12 条", "Example Domain · 邮箱", "Main · 已绑代理", "YouTube 搜索 完成：12 条 · 830 ms", "支持关键词搜索、热榜、频道作品与订阅数、双语字幕提取与热门评论",
    "支持短视频搜索、趋势热榜、达人主页粉丝量与近期作品提取", "支持实时推文搜索、全球趋势榜、大 V 主页推文与完整回复串", "支持达人主页粉丝/帖子数与简介、单帖详情及话题探索",
    "支持种草笔记搜索、发现页热榜、博主主页粉丝与笔记详情提取", "支持抖音视频搜索、实时热榜、达人主页粉丝获赞与作品列表", "支持视频搜索、全站热门、UP 主主页粉丝投稿、单视频数据与热评",
    "支持选品关键词搜索（价格/星级/评论数）与 ASIN 商品详情抓取", "支持 B2B 行业动态搜索、全球职位搜索与人物/企业主页提取", "支持社区口碑痛点搜索与指定 Subreddit 热门讨论抓取",
    "支持开源仓库 Star/Fork 详情、关键词搜索与 Trending 趋势榜", "支持 Threads 用户主页与帖子、回复转发、关键词搜索与账号发现",
    "支持公共主页动态、视频与 Reels、帖子搜索、小组发现与 Marketplace 商品", "支持 Hacker News 首页技术热榜与历史高赞讨论极速检索", "搜视频：AI agent",
    "查频道作品：@JeffSu", "提字幕：FwOTs4UxQS4", "查达人：@tiktok", "看 TikTok 热榜", "搜推文：AI browser agent", "查主页：@OpenAI",
    "探话题：#minimalistdesk", "搜笔记：桌面好物", "看发现页热榜", "看抖音实时热榜", "搜视频：效率工具", "看 B 站全站热门", "查 UP 主投稿：946974",
    "查视频：BV1ypkyzWEus", "搜商品：usb c hub", "查 ASIN：B09B8V1LZ3", "搜职位：AI Engineer", "搜动态：B2B SaaS", "看热帖：r/LocalLLaMA",
    "搜讨论：anti detect browser", "查本仓库：Moltskin-Browser", "看 GitHub Trending", "搜帖子：AI agent", "看 HN 首页热榜",
    "搜技术帖：chromium",
]

# Templates that matched the tail of ordinary words ("回收站" became "回收 site", "截图" became "截 images").
REMOVED_TEMPLATES = ("${X}图", "${X}站", "${X}${X}站 · ${X}${X}${X}", "批量${X}完成：成功 ${X}${X}")


@requires_node
def test_panel_script_text_is_translated_in_every_language():
    assert leaks(SAMPLES) == {}


@requires_node
def test_words_ending_like_a_counter_are_not_mangled():
    out = dict(zip(["移入回收站", "点击放大查看完整截图", "3 图", "US 站"], translate(["移入回收站", "点击放大查看完整截图", "3 图", "US 站"])["en"]))
    assert "site" not in out["移入回收站"].lower() and "images" not in out["点击放大查看完整截图"].lower()
    assert out["3 图"] != "3 图" and out["US 站"] != "US 站"


def test_no_template_is_a_slot_followed_by_a_single_character():
    for path in sorted((WEB_DIR / "i18n").glob("*.json")):
        keys = [key for key, _ in json.loads(path.read_text(encoding="utf-8"))["tpl"]]
        assert not [key for key in keys if key in REMOVED_TEMPLATES or re.fullmatch(r"\$\{X\}[一-鿿]", key)], path.name


def test_confirm_dialogs_keep_names_inside_one_sentence():
    """A <b> around the name splits the sentence into pieces that cannot be translated in order."""
    for path in sorted((WEB_DIR / "js").glob("*.js")):
        assert "「<b>" not in path.read_text(encoding="utf-8"), path.name


def test_truncation_note_is_outside_the_untranslated_json_block():
    source = (WEB_DIR / "js" / "agent.js").read_text(encoding="utf-8")
    pre = re.search(r'<pre class="agent-data-json">(.*?)</pre>', source).group(1)
    assert "已截断" not in pre and "已截断，请点击下方 JSON 按钮导出完整文件" in source

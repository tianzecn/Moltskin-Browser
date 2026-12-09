"""Messages the server sends to the panel (errors, AI chat cards, sample profiles, scraper labels) are translated.

The panel translates every text node it shows, so a server message reaches the user in the interface language only
when the dictionaries have it. Each entry below is the text as the server writes it; samples fill template slots with
realistic values. The source check keeps the list tied to the code: a reworded message fails here until it is translated.
"""

from __future__ import annotations

import ast
import json
import re
from pathlib import Path

from i18n_check import WEB_DIR, leaks, requires_node

ROOT = Path(__file__).resolve().parents[1]

# Text shown exactly as the server writes it.
MESSAGES = [
    "Shopee · 店铺运营模版",
    "AI 采集窗口",
    "Amazon · 卖家中心模版",
    "Amazon 独立店铺防关联环境模版（建议绑定固定住宅 IP）",
    "ChatGPT 独立指纹与会话稳定环境",
    "Claude 独立指纹与防降智稳定环境",
    "ClientRects 噪声种子无效",
    "DeepSeek · 对话稳定窗",
    "DeepSeek 网页版独立会话环境",
    "Google Gemini 独立登录与工作环境",
    "Grok · 实时洞察窗",
    "Grok 实时热点与对话环境",
    "Moltskin 数据表",
    "Perplexity AI 调研与资料检索环境",
    "Perplexity · 检索研究窗",
    "Shopee 跨境店铺独立登录环境模版",
    "Shopify · 独立站后台模版",
    "Shopify 独立站后台管理与投放环境模版",
    "TikTok Shop · 卖家中心模版",
    "TikTok Shop 独立店铺运营环境模版",
    "不支持的导出格式，仅支持 xlsx / csv / json / md",
    "不支持的画像系统类型，可选 auto / mobile / macos / windows / linux / android / ios",
    "不支持的界面语言",
    "不是 Moltskin 同步数据",
    "你在这个团队里不能添加环境",
    "加载技能手册",
    "原生同宿主画像（TLS/HTTP2、GPU 着色器、字体度量、默认朗读声音与真机硬件规格一致）",
    "同步数据不完整",
    "同步数据已损坏或不完整",
    "同步数据格式不正确",
    "向浏览器发送调试指令超时",
    "团队不存在，或你已不在这个团队",
    "团队里的环境不能移到其他团队",
    "安全拦截：当前连接的是云端 LLM 接口，为防止 2FA 动态码外泄至云端上下文，已禁用向模型返回明文 TOTP。请改用 autofill_login 在本地域名校验后直接填入。",
    "安全拦截：该窗口未绑定任何目标平台或启动域名，无法自动校验目标登录页，请先绑定平台或手动登录。",
    "密钥或密码不正确，或数据已损坏",
    "密钥数据不完整",
    "密钥数据不正确",
    "对方的公钥格式不正确",
    "店铺模版",
    "快照中的密码保险箱条目格式不正确",
    "快照中的扩展列表格式不正确",
    "快照中的环境配置格式不正确",
    "快照中的账号凭证无法读取",
    "快照中的账号凭证格式不正确",
    "快照包含的文件过多",
    "快照包含重复的文件",
    "快照格式版本不受支持",
    "快照缺少环境配置或 Cookie 清单",
    "快照解压后过大",
    "恢复码格式不正确",
    "数据导出",
    "新窗口",
    "无法解开这个团队的密钥",
    "无法解开这个空间的密钥",
    "未找到该技能",
    "本地调试端口握手超时",
    "检索",
    "检索采集接口",
    "独立站",
    "生成表格失败：数据为空",
    "由 AI 助手自动生成的独立指纹窗口",
    "直播回放",
    "禁止跨站 Origin 访问本地服务",
    "移动端 Chromium 同源画像（BoringSSL JA3/JA4 与 HTTP/2 帧特征和 Android Chrome 原生一致）",
    "移动端 iOS 兼容模拟（底层 TLS 握手仍为 Chromium BoringSSL 而非 WebKit SecureTransport，高风控站点建议优先选用 Android 画像）",
    "等待浏览器调试响应超时",
    "触发登录墙/限流，已停止",
    "跨系统兼容模拟（已启用跨平台字体过滤与亚像素 ClientRects 防关联微扰，高风控平台建议使用同系统原生画像）",
    "输入 Subreddit 名称（可留空看全站 r/popular），例如 LocalLLaMA",
    "输入关键词、账号 @handle 或目标链接",
    "这个环境已经和另一个空间同步",
    "这个环境已经在这个团队里",
    "这个空间不存在，或你已不在这个团队",
    "这是团队分配给你的「仅使用」环境，只能打开浏览器，不能修改、导出、复制或删除",
    "这是团队分配给你的「仅使用」环境，只能自动填入账号密码，不能查看",
    "连接本地浏览器调试端口超时",
    "采集前请选择要使用的窗口（选定后本次对话内不再询问）：",
    "采集失败：接口不存在",
    "防封稳定",
    "需要先选择采集窗口",
    "非法的 Host 请求头",
    "默认免登录采集窗口，无需账号密码，可直接用于公开网页与接口数据采集",
    "默认采集",
]

# (what the user sees, the server source with ${X} for each interpolated value)
FILLED = [
    ("快照中的扩展路径不合法：../evil", "快照中的扩展路径不合法：${X}"),
    ("快照包含不允许恢复的文件：Default/Login Data", "快照包含不允许恢复的文件：${X}"),
    ("快照包含不安全的路径：../../etc/passwd", "快照包含不安全的路径：${X}"),
    ("快照包含未知内容：extra/file.bin", "快照包含未知内容：${X}"),
    ("快照包含非普通文件：Default/link", "快照包含非普通文件：${X}"),
    ("快照无法解开：Bad CRC-32 for file 'profile.json'", "快照无法解开：${X}"),
    ("快照缺少扩展「uBlock Origin」的文件", "快照缺少扩展「${X}」的文件"),
    ("无法读取快照中的文件：Default/Cookies", "无法读取快照中的文件：${X}"),
    ("所属模块只能包含 social, ecommerce, scraper, ai_web，无效值：shop", "所属模块只能包含 ${X}，无效值：${X}"),
    ("无法连接 GitHub 检查更新：timed out", "无法连接 GitHub 检查更新：${X}"),
    ("安全拦截：当前页面域名（evil.example）不在该窗口绑定的平台或允许域名白名单内，已拒绝自动填表以防钓鱼泄密。", "安全拦截：当前页面域名（${X}）不在该窗口绑定的平台或允许域名白名单内，已拒绝自动填表以防钓鱼泄密。"),
    ("运行采集 · bilibili/search", "运行采集 · ${X}/${X}"),
    ("共 12 条 · 支持 Excel / CSV / JSON / MD", "共 ${X} 条 · 支持 Excel / CSV / JSON / MD"),
    ("生成数据表 · Moltskin 数据表", "生成数据表 · ${X}"),
    ("新建独立指纹窗口 · AI 采集窗口", "新建独立指纹窗口 · ${X}"),
    ("模块：scraper", "模块：${X}"),
    ("匹配 12 个采集接口，返回 8 个", "匹配 ${X} 个采集接口，返回 ${X} 个"),
    ("新建「数据采集」窗口", "新建「${X}」窗口"),
    ("已拦截：数据采集 拒绝作为采集窗口", "已拦截：${X} 拒绝作为采集窗口"),
    ("已拦截：TikTok Main 是运营号窗口", "已拦截：${X} 是运营号窗口"),
    ("采集失败：timeout", "采集失败：${X}"),
    ("采集完成：24 条 · browser · 5321ms", "采集完成：${X} 条 · ${X} · ${X}ms"),
    ("已加载技能「scraper」", "已加载技能「${X}」"),
    ("已生成可导出数据表：12 条（支持 Excel / CSV / JSON / MD）", "已生成可导出数据表：${X} 条（支持 Excel / CSV / JSON / MD）"),
    ("已创建新窗口：#12 AI 采集窗口（scraper）", "已创建新窗口：#${X} ${X}（${X}）"),
    ("已创建新窗口：AI 采集窗口", "已创建新窗口：${X}"),
    ("批量执行网页动作 · #3 TikTok", "批量执行网页动作 · ${X}"),
    ("click → type → click → wait 等 6 步", "${X} 等 ${X} 步"),
    ("click → type（2 步）", "${X}（${X} 步）"),
    ("已批量执行 6 步网页动作", "已批量执行 ${X} 步网页动作"),
    ("CLI 多平台采集 · Bilibili", "CLI 多平台采集 · ${X}"),
    ("视频 BV1xx411c7mD", "视频 ${X}"),
    ("笔记 6630f1e2000000001e00a1b2", "笔记 ${X}"),
    ("触发平台限流或访问校验（HTTP 429），已自动冷却熔断 300s，请在可见指纹窗口手动验证。", "触发平台限流或访问校验（HTTP ${X}），已自动冷却熔断 ${X}s，请在可见指纹窗口手动验证。"),
    ("该窗口刚被平台限流，熔断冷却中（剩余约 120s），已跳过请求。请稍后重试，或在可见窗口手动验证。", "该窗口刚被平台限流，熔断冷却中（剩余约 ${X}s），已跳过请求。请稍后重试，或在可见窗口手动验证。"),
]


def server_strings() -> set[str]:
    """Every string literal in the server code, f-string values written as ${X}."""
    found = set()
    for path in (ROOT / "moltskin").rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.JoinedStr):
                found.add("".join(v.value if isinstance(v, ast.Constant) else "${X}" for v in node.values))
            elif isinstance(node, ast.Constant) and isinstance(node.value, str):
                found.add(node.value)
    return found


def test_listed_messages_are_still_written_by_the_server():
    strings = server_strings()
    missing = [text for text in MESSAGES if text not in strings]
    # the step-count suffix is its own f-string, appended to the list of actions
    missing += [source for _, source in FILLED if source not in strings and source.removeprefix("${X}") not in strings]
    assert missing == []


def test_samples_match_their_server_source():
    for shown, source in FILLED:
        pattern = "^" + re.escape(source).replace(re.escape("${X}"), "(.+?)") + "$"
        assert re.match(pattern, shown), (shown, source)


@requires_node
def test_server_messages_are_translated_in_every_language():
    assert leaks(MESSAGES + [shown for shown, _ in FILLED]) == {}


def test_german_calls_a_workspace_a_workspace():
    """空间 is a sync workspace (personal or team); German "Speicher" means storage and only fits capacity and heap text."""
    static = json.loads((WEB_DIR / "i18n" / "de.json").read_text(encoding="utf-8"))["static"]
    wrong = {key: value for key, value in static.items()
             if "空间" in key and not any(word in key for word in ("堆", "容量")) and "Speicher" in value}
    assert wrong == {}

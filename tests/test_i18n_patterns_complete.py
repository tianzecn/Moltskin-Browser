"""Every runtime translation pattern speaks every interface language.

web/js/i18n-patterns.js translates text shapes (counts, dates, "<platform> · <label>") with one function per
language. A language without its own function falls back to the English one, so an Arabic or Polish panel showed
English text that no Chinese-leak check notices.
"""

from __future__ import annotations

import json
import subprocess

from i18n_check import LANGS, WEB_DIR, leaks, requires_node, translate

# One realistic text for each pattern that once lacked languages.
SAMPLES = [
    "共 1,280 条记录",
    "3 窗口",
    "5 国出口 · 230ms",
    "TikTok · 登录账号 / 邮箱 / 手机",
    "TikTok · 登录密码（Fernet 本地加密保存）",
    "TikTok · 2FA 密钥（Base32 或 otpauth:// 链接）",
    "已休眠 · 4页",
    "ChatGPT · 防封稳定窗",
    "Amazon · US 店",
    "TikTok 密码待输入",
    "昨天 14:32",
    "闲置 3m",
    "4 个标签页",
    "共 6 个采集任务",
    "共 3 家店铺",
    "共 5 个分组",
    "共 12 个纳管环境",
    "共 48 条线索",
    "共 25 条结果",
    "共 9 段对话",
    "共 4 条计划（启用 2 条）",
    "6 个可用（已打开 2 个）",
    "已打开窗口 (3)",
    "25 条结果 · 7 个邮箱",
    "3 个采集任务",
    "4 家在营店铺",
    "运行中 2",
    "净变化 +1.2K",
    "8 核",
    "42 个进程",
    "打开 5 次",
    "每 15 分钟",
    "2026 年 12 月",
    "检测时间 刚刚",
    "JP 站",
    "快速新建：Google 关键词搜索获客",
    "一键新建 ChatGPT 防封窗口",
    "一键新建 Amazon 店铺窗口（默认打开前先测 IP）",
    "点击更换代理：直连",
    "选择 ChatGPT · 防封稳定窗",
    "3 家 2FA · 12 条 Cookie",
]


@requires_node
def test_every_pattern_has_every_language():
    script = r"""
const fs = require("fs"), vm = require("vm"), path = require("path");
const sandbox = { window: {} };
vm.createContext(sandbox);
vm.runInContext(fs.readFileSync(path.join(process.argv[1], "js", "i18n-patterns.js"), "utf8"), sandbox);
const langs = JSON.parse(process.argv[2]);
process.stdout.write(JSON.stringify(sandbox.window.__MOLTSKIN_I18N_PATTERNS
  .map((p, i) => [String(p.re), langs.filter((l) => typeof p[l] !== "function")])
  .filter(([, missing]) => missing.length)));
"""
    langs = [lang for lang in LANGS if lang != "zh-CN"]
    out = subprocess.run(["node", "-e", script, str(WEB_DIR), json.dumps(langs)], capture_output=True, text=True, check=True)
    assert json.loads(out.stdout) == []


@requires_node
def test_pattern_samples_are_translated_in_every_language():
    assert leaks(SAMPLES) == {}


@requires_node
def test_select_label_translates_the_whole_window_name():
    shown = translate(["选择 ChatGPT · 防封稳定窗"])
    assert shown["en"] == ["Select ChatGPT · Stable Window"]
    assert all("ChatGPT" in out[0] for out in shown.values())

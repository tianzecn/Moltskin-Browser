"""The settings page kernel card must be translated in every UI language.

Channel names and descriptions come from chromium/kernels_catalog.json, and install or uninstall
errors from kernel_manager, so both are checked from their source: a new catalog entry or error
message without translations fails here.
"""

from __future__ import annotations

import ast
from pathlib import Path
import re

from i18n_check import HAN_RE, leaks, requires_node, translate
from moltskin.services.core import db, kernel_manager

ROOT = Path(__file__).resolve().parents[1]

SKILL_CARD_INTRO = (
    "安装 moltskin-browser Skill 后，Claude Code、Codex、Antigravity、Cursor 可通过隔离世界与拟人节奏直接驱动多环境浏览器，"
    "与内置 AI 中控互不冲突。"
)

KERNEL_CARD_UI = [
    "浏览器内核", "刷新", "默认内置最新 Stable 内核，可按需安装其他里程碑版本；下载自动校验 SHA-256，安装后可在环境设置中切换。",
    "暂无可用内核信息", "默认", "已内置", "校验中…", "解压中…", "处理中…", "下载安装", "请先关闭使用该内核的窗口",
    "已安装", "卸载", "待发布", "卸载内核",
    # Rendered with values
    "31 项原生能力", "约 187 MB", "3 个环境使用", "下载中 42%", "开始下载安装 Chromium 158.0.8127.88",
    "确认卸载扩展内核 Chromium 158.0.8127.88？不会删除任何浏览器环境数据。", "已卸载 Chromium 158.0.8127.88",
    # The external agent card below it
    "外部 AI Agent 接入", "一键安装 Skill", "暂无可检测的外部 Agent", "已接入", "安装", SKILL_CARD_INTRO,
    "已检测到本机配置目录", "未检测到配置目录（点击安装会自动创建）",
]


def source_messages(path: Path) -> list[str]:
    """Chinese string constants and f-strings in a module, with sample values for the placeholders."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    fstring_parts = {id(part) for node in ast.walk(tree) if isinstance(node, ast.JoinedStr) for part in node.values}
    found = []
    for node in ast.walk(tree):
        if id(node) in fstring_parts:
            continue
        if isinstance(node, ast.JoinedStr):
            text = "".join(part.value if isinstance(part, ast.Constant) else "abc" for part in node.values)
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            text = node.value
        else:
            continue
        if HAN_RE.search(text):
            found.append(text)
    return found


@requires_node
def test_kernel_catalog_channels_and_descriptions_are_translated(data_dir):
    db.init_db()
    kernels = kernel_manager.list_kernels()["kernels"]
    assert len(kernels) >= 3
    shown = []
    for kernel in kernels:
        shown += [kernel["channel_label_zh"], kernel["description_zh"], f"{kernel['description_zh']} · 31 项原生能力"]
    found = leaks(shown)
    assert found == {}, {lang: items[:5] for lang, items in found.items()}

    # English must match the catalog's own English, not a guess such as "企业扩展稳定版 (ES)" read as Spain.
    english = translate([k["channel_label_zh"] for k in kernels] + [k["description_zh"] for k in kernels])["en"]
    assert english == [k["channel_label"] for k in kernels] + [k["description"] for k in kernels]


@requires_node
def test_kernel_card_text_is_translated_in_every_language():
    found = leaks(KERNEL_CARD_UI)
    assert found == {}, {lang: items[:5] for lang, items in found.items()}


@requires_node
def test_every_kernel_manager_message_is_translated_in_every_language():
    messages = source_messages(ROOT / "moltskin" / "services" / "core" / "kernel_manager.py")
    assert len(messages) >= 18
    found = leaks(sorted(set(messages)))
    assert found == {}, {lang: items[:5] for lang, items in found.items()}


@requires_node
def test_real_install_and_uninstall_errors_reach_the_card_translated(data_dir, tmp_path):
    db.init_db()
    archive = tmp_path / "kernel.tar.gz"
    archive.write_bytes(b"not a real kernel")
    failed = kernel_manager.start_install("156.0.8078.129", download_url=archive.as_uri(), sha256="0" * 64, sync=True)
    assert failed["state"] == "failed"
    errors = [failed["error"]]
    for version in ("not-a-version", "1.2.3.4"):
        try:
            kernel_manager.uninstall_kernel(version)
        except kernel_manager.KernelError as exc:
            errors.append(str(exc))
    assert len(errors) == 3 and all(HAN_RE.search(error) for error in errors)
    found = leaks(errors)
    assert found == {}, {lang: items[:5] for lang, items in found.items()}


def test_kernel_card_uses_the_source_text_and_the_panel_dialog():
    settings_js = (ROOT / "web" / "js" / "settings.js").read_text(encoding="utf-8")
    assert "__moltskinLang" not in settings_js  # never set, so English users saw Chinese
    assert not re.search(r"(?<![\w.])confirm\(", settings_js)  # native dialogs are not translated
    # The description and the counts are separate text nodes; joined, "${X} 项原生能力" swallowed the description.
    assert 'metaParts.join(" · ")' not in settings_js
    # One text node, so each language can order the sentence its own way.
    assert SKILL_CARD_INTRO in (ROOT / "web" / "partials" / "pages" / "settings.html").read_text(encoding="utf-8")


@requires_node
def test_kernel_card_is_not_left_in_english_in_other_languages():
    """Some dictionaries had English copied in for these strings; a leftover-Chinese check cannot see that."""
    texts = [text for text in KERNEL_CARD_UI if re.search(r"[一-鿿]{2}", text)]
    outputs = translate(texts)
    same_word = {("id", "默认")}  # "Default" is also the Indonesian word
    english_left = {
        lang: [src for src, out, en in zip(texts, outputs[lang], outputs["en"]) if out == en and (lang, src) not in same_word]
        for lang in outputs if lang != "en"
    }
    assert {lang: srcs for lang, srcs in english_left.items() if srcs} == {}

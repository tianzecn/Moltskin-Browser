"""Evaluate web/i18n.js in node and report Chinese left untranslated, for the UI translation tests."""

from __future__ import annotations

import json
from pathlib import Path
import re
import shutil
import subprocess

import pytest

WEB_DIR = Path(__file__).resolve().parents[1] / "web"
HAN_RE = re.compile(r"[一-鿿]")
SIMP_ONLY_RE = re.compile(
    r"[们这没为进开关设浏览账态页缓唤驻软户绑检测选择删编辑复粘贴导录码钥盘执创暂无败错误试联网级统计详预规则权调]"
)
LANGS = ("zh-TW", "en", "ja", "ko", "ru", "uk", "pt", "vi", "th", "hi", "de", "es", "fr", "it", "pl", "tr", "id", "fa", "ar")
# Example search terms for Chinese platforms stay as typed there (longest first, so 数码测评 goes before 数码).
KEEP_TERMS = ("数码测评", "独立开发", "影视飓风", "效率工具", "桌面好物", "数码", "效率")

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
// which inputs a runtime pattern (web/js/i18n-patterns.js) translates, per language
const patterns = sandbox.window.__MOLTSKIN_I18N_PATTERNS;
const patterned = {};
for (const lang of langs) patterned[lang] = inputs.map((s) => patterns.some((p) => p.re.test(s.trim()) && typeof p[lang] === "function"));
process.stdout.write(JSON.stringify({ out, patterned }));
"""


def _run(inputs: list[str]) -> dict:
    proc = subprocess.run(
        ["node", "-e", NODE, str(WEB_DIR)],
        input=json.dumps({"inputs": inputs, "langs": LANGS}, ensure_ascii=False),
        text=True, capture_output=True, check=True,
    )
    return json.loads(proc.stdout)


def translate(inputs: list[str]) -> dict[str, list[str]]:
    return _run(inputs)["out"]


def leaks(inputs: list[str]) -> dict[str, list[tuple[str, str]]]:
    found: dict[str, list[tuple[str, str]]] = {}
    run = _run(inputs)
    for lang, outputs in run["out"].items():
        dictionary = json.loads((WEB_DIR / "i18n" / f"{lang}.json").read_text(encoding="utf-8"))
        known = dictionary["static"]
        templates = [re.compile("^" + re.escape(zh).replace(re.escape("${X}"), ".+?") + "$") for zh, _ in dictionary["tpl"]]
        for src, out, patterned in zip(inputs, outputs, run["patterned"][lang]):
            rest = out
            for term in KEEP_TERMS:
                rest = rest.replace(term, "")
            if lang in ("zh-TW", "ja"):
                # Many strings read the same there (商品, 字幕, a rendered "3 段"), so an unchanged plain
                # string is a leak only when no dictionary entry, template or runtime pattern covers it.
                plain = " · " not in src and not re.search(r"\d", src)
                covered = patterned or src in known or any(template.match(src) for template in templates)
                bad = bool(SIMP_ONLY_RE.search(rest)) or (plain and out == src and not covered)
            else:
                bad = bool(HAN_RE.search(rest))
            if bad:
                found.setdefault(lang, []).append((src, out))
    return found



requires_node = pytest.mark.skipif(shutil.which("node") is None, reason="node is required to evaluate web/i18n.js")

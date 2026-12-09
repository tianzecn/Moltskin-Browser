"""Non-English dictionaries must not fall back to the English text.

Some dictionaries were filled with the English translation instead of their own. An entry may still
read the same as English when that is right for the language (brand and product names, technical
identifiers, words such as German "Status"); those are listed in i18n_same_as_english.json, so every
new copy of the English text needs a deliberate decision.
"""

from __future__ import annotations

import json
from pathlib import Path
import re

WEB_I18N = Path(__file__).resolve().parents[1] / "web" / "i18n"
ALLOWLIST = Path(__file__).resolve().parent / "i18n_same_as_english.json"
LANGS = ("zh-TW", "ja", "ko", "ru", "uk", "pt", "vi", "th", "hi", "de", "es", "fr", "it", "pl", "tr", "id", "fa", "ar")
WORD_RE = re.compile(r"[A-Za-z]{3}")


def load(lang: str) -> tuple[dict[str, str], dict[str, str]]:
    data = json.loads((WEB_I18N / f"{lang}.json").read_text(encoding="utf-8"))
    return data["static"], dict(data["tpl"])


def english_copies(lang: str) -> dict[str, set[str]]:
    en_static, en_tpl = load("en")
    static, tpl = load(lang)
    return {
        "static": {key for key, value in static.items() if value == en_static.get(key) and WORD_RE.search(value)},
        "tpl": {key for key, value in tpl.items() if value == en_tpl.get(key) and WORD_RE.search(value)},
    }


def test_no_dictionary_copies_the_english_translation():
    allowed = json.loads(ALLOWLIST.read_text(encoding="utf-8"))
    unexpected = {}
    for lang in LANGS:
        for kind, keys in english_copies(lang).items():
            extra = sorted(keys - set(allowed.get(lang, {}).get(kind, [])))
            if extra:
                unexpected[f"{lang}/{kind}"] = extra[:8]
    assert unexpected == {}, unexpected


def test_allowlist_only_lists_entries_that_still_read_as_english():
    allowed = json.loads(ALLOWLIST.read_text(encoding="utf-8"))
    assert set(allowed) <= set(LANGS)
    stale = {}
    for lang, kinds in allowed.items():
        copies = english_copies(lang)
        for kind, keys in kinds.items():
            gone = sorted(set(keys) - copies[kind])
            if gone:
                stale[f"{lang}/{kind}"] = gone[:8]
    assert stale == {}, stale


def test_non_latin_languages_keep_english_only_for_names_and_identifiers():
    """In these scripts an ordinary English word is never the right translation."""
    allowed = json.loads(ALLOWLIST.read_text(encoding="utf-8"))
    en_static, en_tpl = load("en")
    ordinary = re.compile(r"\b(?:the|and|for|with|your|this|will|from|after|before|when|click|open|close|save|delete)\b", re.I)
    found = {}
    for lang in ("ru", "uk", "th", "hi", "fa", "ar", "ko", "ja", "zh-TW"):
        for kind, keys in allowed.get(lang, {}).items():
            english = en_static if kind == "static" else en_tpl
            hits = [key for key in keys if ordinary.search(english[key])]
            if hits:
                found[f"{lang}/{kind}"] = hits[:8]
    assert found == {}, found

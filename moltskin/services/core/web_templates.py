"""Lightweight zero-build HTML partial assembler for the local Control Panel.

Allows ``web/index.html`` to stay a small, readable shell that composes
domain-scoped partials under ``web/partials/`` via ``<!-- @include path -->``
directives — zero frontend build step, zero runtime overhead, and identical
HTML output for browsers, CSP, and tests.
"""

from __future__ import annotations

import os
from pathlib import Path
import re

from . import config

_INCLUDE_RE = re.compile(r"<!--\s*@include\s+([A-Za-z0-9_./-]+)\s*-->")


def render_index_html(web_dir: Path | None = None) -> str:
    """Assemble ``web/index.html`` by recursively expanding local ``@include`` directives."""
    root = (web_dir or config.WEB_DIR).resolve()
    raw = (root / "index.html").read_text(encoding="utf-8")

    def _expand(text: str, depth: int = 0) -> str:
        if depth > 5:
            raise ValueError("HTML @include nesting depth exceeded")

        def _replace(match: re.Match[str]) -> str:
            rel = match.group(1)
            target = (root / rel).resolve()
            if not str(target).startswith(str(root) + os.sep) or not target.is_file():
                raise FileNotFoundError(f"Invalid HTML partial include: {rel}")
            return _expand(target.read_text(encoding="utf-8"), depth + 1)

        return _INCLUDE_RE.sub(_replace, text)

    return _expand(raw)

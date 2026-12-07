"""Shared protocol constants, DOM JS scripts, and key/button tables for sync & async CDP."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

_WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
_cursor_listeners: list[Any] = []


def register_cursor_listener(fn: Any) -> None:
    if fn not in _cursor_listeners:
        _cursor_listeners.append(fn)


def _emit_cursor(
    profile_dir: str | Path,
    x: float,
    y: float,
    vw: float = 1280.0,
    vh: float = 800.0,
    *,
    pressed: bool = False,
) -> None:
    if not _cursor_listeners:
        return
    p_str = str(profile_dir)
    for fn in list(_cursor_listeners):
        try:
            fn(p_str, float(x), float(y), float(vw), float(vh), bool(pressed))
        except Exception:
            pass


class CDPError(RuntimeError):
    def __init__(self, code: str, message: str, status: int = 422):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status



_SNAPSHOT_JS = """
(() => {
  const isVisible = (el) => {
    const style = window.getComputedStyle(el);
    if (!style || style.display === 'none' || style.visibility === 'hidden' || Number(style.opacity) === 0) {
      return false;
    }
    const r = el.getBoundingClientRect();
    return r.width > 1 && r.height > 1;
  };
  const cssPath = (el) => {
    if (el.id && /^[A-Za-z_][A-Za-z0-9_\\-:.]*$/.test(el.id)) {
      const byId = '#' + CSS.escape(el.id);
      if (document.querySelectorAll(byId).length === 1) return byId;
    }
    for (const attr of ['data-testid', 'name', 'aria-label', 'placeholder']) {
      const v = el.getAttribute(attr);
      if (v && v.length <= 64) {
        const candidate = `${el.tagName.toLowerCase()}[${attr}="${CSS.escape(v)}"]`;
        try {
          if (document.querySelectorAll(candidate).length === 1) return candidate;
        } catch (_) {}
      }
    }
    const parts = [];
    let cur = el;
    while (cur && cur.nodeType === 1 && cur !== document.documentElement) {
      let tag = cur.tagName.toLowerCase();
      if (cur.id && /^[A-Za-z_][A-Za-z0-9_\\-:.]*$/.test(cur.id)) {
        parts.unshift('#' + CSS.escape(cur.id));
        break;
      }
      const parent = cur.parentElement;
      if (parent) {
        const siblings = Array.from(parent.children).filter((c) => c.tagName === cur.tagName);
        if (siblings.length > 1) {
          tag += `:nth-of-type(${siblings.indexOf(cur) + 1})`;
        }
      }
      parts.unshift(tag);
      cur = parent;
    }
    return parts.join(' > ');
  };
  const query = [
    'a[href]', 'button', 'input:not([type="hidden"])', 'textarea', 'select',
    '[role="button"]', '[role="link"]', '[role="textbox"]', '[role="checkbox"]',
    '[role="radio"]', '[role="combobox"]', '[role="tab"]', '[contenteditable="true"]'
  ].join(',');
  const nodes = Array.from(document.querySelectorAll(query));
  const elements = [];
  for (const el of nodes) {
    if (elements.length >= __MAX_ELEMENTS__) break;
    if (!isVisible(el)) continue;
    const r = el.getBoundingClientRect();
    const tag = el.tagName.toLowerCase();
    const type = (el.getAttribute('type') || '').toLowerCase();
    const label = (
      el.getAttribute('aria-label') ||
      el.innerText ||
      el.textContent ||
      el.getAttribute('placeholder') ||
      el.getAttribute('title') ||
      ''
    ).replace(/\\s+/g, ' ').trim().slice(0, 120);
    const item = {
      selector: cssPath(el),
      tag,
      role: el.getAttribute('role') || '',
      label,
      rect: {
        x: Math.round(r.x),
        y: Math.round(r.y),
        width: Math.round(r.width),
        height: Math.round(r.height),
      },
    };
    if (type) item.type = type;
    if ('disabled' in el && el.disabled) item.disabled = true;
    if (tag === 'a') item.href = el.getAttribute('href') || '';
    if (tag === 'input' || tag === 'textarea' || tag === 'select') {
      const rawValue = String(el.value || '');
      const valueCap = tag === 'textarea' ? 1200 : 240;
      item.value = type === 'password' ? '***' : (rawValue.length > valueCap ? rawValue.slice(0, valueCap) + '…' : rawValue);
      if (type !== 'password' && rawValue.length > valueCap) item.value_length = rawValue.length;
      if (type === 'checkbox' || type === 'radio') item.checked = Boolean(el.checked);
    } else if (el.isContentEditable) {
      const rawEditable = String(el.innerText || '').trim();
      item.value = rawEditable.length > 1200 ? rawEditable.slice(0, 1200) + '…' : rawEditable;
      if (rawEditable.length > 1200) item.value_length = rawEditable.length;
    }
    elements.push(item);
  }
  const bodyText = __INCLUDE_TEXT__
    ? ((document.body && document.body.innerText) || '').replace(/\\n{3,}/g, '\\n\\n').trim()
    : '';
  // Offsets are UTF-16 positions in the normalized document text. Never split a surrogate pair.
  const boundary = (index) => {
    const unit = bodyText.charCodeAt(index);
    const prev = bodyText.charCodeAt(index - 1);
    return unit >= 0xdc00 && unit <= 0xdfff && prev >= 0xd800 && prev <= 0xdbff ? index - 1 : index;
  };
  const start = boundary(Math.min(__TEXT_OFFSET__, bodyText.length));
  const end = boundary(Math.min(start + 4000, bodyText.length));
  const labels = __REQUESTED_FIELDS__;
  const matches = [];
  if (labels.length) {
    const folded = bodyText.toLowerCase();
    // Unicode lowercasing can expand letters (e.g. İ). Keep excerpts in the original text.
    const sourceIndex = (pos) => {
      if (bodyText.length === folded.length) return pos;
      let source = 0, normalized = 0;
      for (const ch of bodyText) {
        if (normalized >= pos) break;
        normalized += ch.toLowerCase().length;
        source += ch.length;
      }
      return source;
    };
    for (const label of labels) {
      const needle = label.toLowerCase();
      const pos = folded.indexOf(needle);
      let excerpt = null;
      if (pos !== -1) {
        const from = boundary(Math.max(0, sourceIndex(pos) - 32));
        const to = boundary(Math.min(bodyText.length, sourceIndex(pos + needle.length) + 128));
        excerpt = bodyText.slice(from, to);
      }
      matches.push({label, excerpt});
    }
  }
  return {
    url: location.href,
    title: document.title || '',
    ready_state: document.readyState,
    viewport: {
      width: window.innerWidth,
      height: window.innerHeight,
      scroll_x: Math.round(window.scrollX),
      scroll_y: Math.round(window.scrollY),
    },
    text: bodyText.slice(start, end),
    text_offset: start,
    next_text_offset: end < bodyText.length ? end : null,
    ...(labels.length ? {field_matches: matches} : {}),
    elements,
  };
})()
"""


def _find_element_iife(selector: str) -> str:
    sel_json = json.dumps(selector)
    return f"""(() => {{
      const raw = {sel_json};
      if (raw.startsWith('text=')) {{
        const needle = raw.slice(5).trim().toLowerCase();
        const candidates = Array.from(document.querySelectorAll(
          'a,button,label,input,textarea,select,[role="button"],[role="link"],[role="tab"],[role="menuitem"],span,div,li,p,h1,h2,h3'
        ));
        return candidates.find((n) => (n.innerText || n.textContent || '').replace(/\\s+/g, ' ').trim().toLowerCase().includes(needle)) || null;
      }}
      return document.querySelector(raw);
    }})()"""


def _locate_selector_js(
    selector: str,
    *,
    scroll_into_view: bool = True,
    jitter: bool = False,
) -> str:
    scroll_stmt = (
        "el.scrollIntoView({ block: 'center', inline: 'center', behavior: 'instant' });"
        if scroll_into_view
        else ""
    )
    jitter_flag = "true" if jitter else "false"
    return f"""
(() => {{
  const el = {_find_element_iife(selector)};
  if (!el) return null;
  {scroll_stmt}
  const r = el.getBoundingClientRect();
  if (r.width <= 0 || r.height <= 0) return {{ hidden: true }};
  const tag = el.tagName.toLowerCase();
  const type = (el.getAttribute('type') || '').toLowerCase();
  let cx = r.left + r.width / 2;
  let cy = r.top + r.height / 2;
  if ({jitter_flag} && r.width > 4 && r.height > 4) {{
    const gauss = () => {{
      let u = 0, v = 0;
      while (u === 0) u = Math.random();
      while (v === 0) v = Math.random();
      return Math.sqrt(-2.0 * Math.log(u)) * Math.cos(2.0 * Math.PI * v);
    }};
    const padX = Math.max(1.5, Math.min(r.width * 0.16, r.width * 0.4));
    const padY = Math.max(1.5, Math.min(r.height * 0.18, r.height * 0.4));
    const isText = (tag === 'input' || tag === 'textarea')
      && !['submit','button','checkbox','radio','range','color','file'].includes(type)
      && r.width >= 110;
    const meanRx = isText ? 0.36 : (0.46 + Math.random() * 0.08);
    const meanRy = 0.47 + Math.random() * 0.07;
    const sigX = r.width * (isText ? 0.11 : 0.14);
    const sigY = r.height * 0.14;
    for (let attempt = 0; attempt < 4; attempt++) {{
      const tx = Math.max(r.left + padX, Math.min(r.right - padX, r.left + r.width * meanRx + gauss() * sigX));
      const ty = Math.max(r.top + padY, Math.min(r.bottom - padY, r.top + r.height * meanRy + gauss() * sigY));
      const hit = document.elementFromPoint(tx, ty);
      if (!hit || hit === el || el.contains(hit) || hit.contains(el)) {{
        cx = Math.round(tx * 10) / 10;
        cy = Math.round(ty * 10) / 10;
        break;
      }}
    }}
  }}
  let hasValue = false;
  if ('value' in el) hasValue = String(el.value || '').length > 0;
  else if (el.isContentEditable) hasValue = String(el.textContent || '').length > 0;
  return {{
    x: cx,
    y: cy,
    left: r.left,
    top: r.top,
    width: r.width,
    height: r.height,
    viewport_w: window.innerWidth || 1280,
    viewport_h: window.innerHeight || 800,
    tag,
    type,
    has_value: hasValue,
  }};
}})()
"""



def normalize_snapshot_fields(fields: list[str] | None) -> list[str]:
    if fields is None:
        return []
    if not isinstance(fields, list) or len(fields) > 12:
        raise CDPError("INVALID_SNAPSHOT_FIELDS", "requested_fields 最多可包含 12 个标签")
    normalized = {}
    for field in fields:
        if not isinstance(field, str) or not 1 <= len(field.strip()) <= 80:
            raise CDPError("INVALID_SNAPSHOT_FIELDS", "每个标签须为 1 至 80 个字符的文本")
        label = field.strip()
        normalized.setdefault(label.lower(), label)
    return list(normalized.values())



def _button_mask(button: str) -> tuple[str, int]:
    if button == "right":
        return "right", 2
    if button == "middle":
        return "middle", 4
    return "left", 1



_KEY_DEFS: dict[str, tuple[int, str, str]] = {
    "Enter": (13, "Enter", "Enter"),
    "Tab": (9, "Tab", "Tab"),
    "Escape": (27, "Escape", "Escape"),
    "Backspace": (8, "Backspace", "Backspace"),
    "Delete": (46, "Delete", "Delete"),
    "ArrowUp": (38, "ArrowUp", "ArrowUp"),
    "ArrowDown": (40, "ArrowDown", "ArrowDown"),
    "ArrowLeft": (37, "ArrowLeft", "ArrowLeft"),
    "ArrowRight": (39, "ArrowRight", "ArrowRight"),
    "Space": (32, " ", "Space"),
}



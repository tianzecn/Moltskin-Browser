"""Stealth loopback CDP client for running Moltskin Chromium sessions.

Connects strictly to 127.0.0.1 via the profile's DevToolsActivePort file.
Never enables Runtime.enable, Debugger.enable, or Console.enable, avoiding
all console/getter/executionContextCreated automation detection vectors.
DOM inspection runs inside a dedicated isolated world via Page.createIsolatedWorld,
and user actions dispatch trusted browser-level Input events (event.isTrusted === true).
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
from pathlib import Path
import socket
import struct
import time
from typing import Any

from . import humanize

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


def read_devtools_endpoint(profile_dir: str | Path, timeout: float = 5.0) -> tuple[int, str]:
    """Read (port, ws_path) from <profile_dir>/DevToolsActivePort."""
    port_file = Path(profile_dir) / "DevToolsActivePort"
    deadline = time.monotonic() + max(0.05, timeout)
    while True:
        if port_file.is_file() and not port_file.is_symlink():
            try:
                lines = port_file.read_text(encoding="utf-8", errors="replace").splitlines()
            except OSError:
                lines = []
            if len(lines) >= 2 and lines[0].strip().isdigit():
                port = int(lines[0].strip())
                ws_path = lines[1].strip()
                if 1 <= port <= 65535 and ws_path.startswith("/"):
                    return port, ws_path
        if time.monotonic() >= deadline:
            raise CDPError(
                "CDP_UNAVAILABLE",
                "当前环境未开启或尚未就绪本地调试通道，请确认此 Chromium 环境正在运行",
                409,
            )
        time.sleep(0.05)


class _LoopbackWebSocket:
    """Minimal RFC 6455 WebSocket client bound strictly to 127.0.0.1."""

    def __init__(self, port: int, path: str, timeout: float = 30.0):
        self._sock = socket.create_connection(("127.0.0.1", port), timeout=timeout)
        self._sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        self._sock.settimeout(timeout)
        self._buf = bytearray()
        self._handshake(port, path)

    def _handshake(self, port: int, path: str) -> None:
        raw_key = base64.b64encode(os.urandom(16)).decode("ascii")
        req = (
            f"GET {path} HTTP/1.1\r\n"
            f"Host: 127.0.0.1:{port}\r\n"
            f"Upgrade: websocket\r\n"
            f"Connection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {raw_key}\r\n"
            f"Sec-WebSocket-Version: 13\r\n\r\n"
        )
        self._sock.sendall(req.encode("latin-1"))
        while b"\r\n\r\n" not in self._buf:
            chunk = self._sock.recv(16384)
            if not chunk:
                self.close()
                raise CDPError("CDP_HANDSHAKE_FAILED", "本地调试端口握手中断", 502)
            self._buf.extend(chunk)
            if len(self._buf) > 65536:
                self.close()
                raise CDPError("CDP_HANDSHAKE_FAILED", "本地调试端口响应异常", 502)
        idx = self._buf.index(b"\r\n\r\n")
        head = bytes(self._buf[:idx]).decode("latin-1")
        del self._buf[: idx + 4]
        lines = head.split("\r\n")
        if not lines or " 101 " not in lines[0]:
            self.close()
            raise CDPError("CDP_HANDSHAKE_FAILED", f"本地调试端口拒绝连接：{lines[0]}", 502)
        expected_accept = base64.b64encode(
            hashlib.sha1((raw_key + _WS_GUID).encode("ascii")).digest()
        ).decode("ascii")
        headers = {}
        for line in lines[1:]:
            k, _, v = line.partition(":")
            headers[k.strip().lower()] = v.strip()
        if headers.get("sec-websocket-accept") != expected_accept:
            self.close()
            raise CDPError("CDP_HANDSHAKE_FAILED", "WebSocket 握手校验失败", 502)

    def _read_exact(self, n: int) -> bytes:
        while len(self._buf) < n:
            chunk = self._sock.recv(max(65536, n - len(self._buf)))
            if not chunk:
                raise CDPError("CDP_CLOSED", "浏览器调试连接已关闭", 409)
            self._buf.extend(chunk)
        out = bytes(self._buf[:n])
        del self._buf[:n]
        return out

    def _send_frame(self, opcode: int, payload: bytes) -> None:
        mask_key = os.urandom(4)
        header = bytearray([0x80 | (opcode & 0x0F)])
        length = len(payload)
        if length < 126:
            header.append(0x80 | length)
        elif length < 65536:
            header.append(0x80 | 126)
            header.extend(struct.pack("!H", length))
        else:
            header.append(0x80 | 127)
            header.extend(struct.pack("!Q", length))
        header.extend(mask_key)
        masked = bytes(b ^ mask_key[i & 3] for i, b in enumerate(payload))
        self._sock.sendall(bytes(header) + masked)

    def send_json(self, payload: dict[str, Any]) -> None:
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self._send_frame(0x1, raw)

    def recv_json(self) -> dict[str, Any]:
        fragments = bytearray()
        while True:
            b0, b1 = self._read_exact(2)
            fin = bool(b0 & 0x80)
            opcode = b0 & 0x0F
            masked = bool(b1 & 0x80)
            length = b1 & 0x7F
            if length == 126:
                length = struct.unpack("!H", self._read_exact(2))[0]
            elif length == 127:
                length = struct.unpack("!Q", self._read_exact(8))[0]
            mask_key = self._read_exact(4) if masked else b""
            data = self._read_exact(length) if length else b""
            if masked:
                data = bytes(b ^ mask_key[i & 3] for i, b in enumerate(data))

            if opcode == 0x8:  # Close
                raise CDPError("CDP_CLOSED", "浏览器调试连接已关闭", 409)
            if opcode == 0x9:  # Ping -> Pong
                self._send_frame(0xA, data)
                continue
            if opcode == 0xA:  # Pong
                continue
            if opcode in (0x0, 0x1, 0x2):
                fragments.extend(data)
                if fin:
                    return json.loads(fragments.decode("utf-8"))

    def close(self) -> None:
        try:
            self._sock.close()
        except OSError:
            pass


class CDPBrowserSession:
    """Short-lived synchronous CDP session against a local Chromium profile."""

    def __init__(self, profile_dir: str | Path, timeout: float = 30.0):
        self.profile_dir = Path(profile_dir)
        self.timeout = timeout
        port, ws_path = read_devtools_endpoint(self.profile_dir, timeout=min(timeout, 5.0))
        try:
            self._ws = _LoopbackWebSocket(port, ws_path, timeout=timeout)
        except OSError as exc:
            raise CDPError("CDP_CONNECT_FAILED", f"无法连接本地浏览器调试端口：{exc}", 409) from exc
        self._next_id = 0

    def __enter__(self) -> "CDPBrowserSession":
        return self

    def __exit__(self, *_args: Any) -> None:
        self.close()

    def close(self) -> None:
        self._ws.close()

    def send_async(
        self,
        method: str,
        params: dict[str, Any] | None = None,
        *,
        session_id: str | None = None,
    ) -> int:
        """Queue a CDP command in FIFO order without blocking on per-frame compositor ACK."""
        if method in ("Runtime.enable", "Debugger.enable", "Console.enable"):
            raise CDPError("CDP_FORBIDDEN_METHOD", f"反检测安全策略禁止调用 {method}", 422)
        self._next_id += 1
        call_id = self._next_id
        msg: dict[str, Any] = {"id": call_id, "method": method}
        if params:
            msg["params"] = params
        if session_id:
            msg["sessionId"] = session_id
        self._ws.send_json(msg)
        return call_id

    def call(
        self,
        method: str,
        params: dict[str, Any] | None = None,
        *,
        session_id: str | None = None,
    ) -> dict[str, Any]:
        call_id = self.send_async(method, params, session_id=session_id)
        while True:
            incoming = self._ws.recv_json()
            if incoming.get("id") != call_id:
                continue
            if "error" in incoming:
                err = incoming["error"] or {}
                raise CDPError(
                    "CDP_COMMAND_ERROR",
                    f"{method} 调用失败：{err.get('message', err)}",
                    422,
                )
            return incoming.get("result") or {}

    def page_targets(self) -> list[dict[str, Any]]:
        infos = self.call("Target.getTargets").get("targetInfos") or []
        pages = []
        for info in infos:
            if info.get("type") != "page":
                continue
            url = str(info.get("url") or "")
            if url.startswith("devtools://") or url.startswith("chrome-extension://"):
                continue
            pages.append(
                {
                    "target_id": info["targetId"],
                    "title": info.get("title") or "",
                    "url": url,
                    "attached": bool(info.get("attached")),
                }
            )
        return pages

    def resolve_page_target(self, target_id: str = "", *, create_if_empty: bool = True) -> dict[str, Any]:
        pages = self.page_targets()
        if target_id:
            for p in pages:
                if p["target_id"] == target_id:
                    return p
            raise CDPError("TARGET_NOT_FOUND", f"未找到标签页 {target_id}", 404)
        if pages:
            # Prefer a non-workbench, non-internal user page if available; otherwise return the first tab.
            for p in pages:
                if (
                    "/workbench/" not in p["url"]
                    and p["url"] != "about:blank"
                    and not p["url"].startswith("chrome://")
                ):
                    return p
            return pages[0]
        if not create_if_empty:
            raise CDPError("NO_PAGE_TARGET", "当前浏览器窗口没有打开的网页标签页", 404)
        created = self.call("Target.createTarget", {"url": "about:blank", "background": True})
        new_id = created["targetId"]
        return {"target_id": new_id, "title": "", "url": "about:blank", "attached": False}

    def attach_page(self, target_id: str = "") -> tuple[str, dict[str, Any]]:
        target = self.resolve_page_target(target_id)
        attached = self.call(
            "Target.attachToTarget",
            {"targetId": target["target_id"], "flatten": True},
        )
        return attached["sessionId"], target

    def eval_isolated(
        self,
        session_id: str,
        expression: str,
        *,
        await_promise: bool = True,
    ) -> Any:
        tree = self.call("Page.getFrameTree", session_id=session_id)
        frame_id = tree["frameTree"]["frame"]["id"]
        world = self.call(
            "Page.createIsolatedWorld",
            {
                "frameId": frame_id,
                "worldName": "moltskin_isolated",
                "grantUniveralAccess": True,
            },
            session_id=session_id,
        )
        ctx_id = world["executionContextId"]
        return self._evaluate_in_context(
            session_id, expression, context_id=ctx_id, await_promise=await_promise
        )

    def eval_main(
        self,
        session_id: str,
        expression: str,
        *,
        await_promise: bool = True,
    ) -> Any:
        # Runtime.evaluate without contextId uses Blink's ensureDefaultContextInGroup
        # directly WITHOUT requiring Runtime.enable!
        return self._evaluate_in_context(
            session_id, expression, context_id=None, await_promise=await_promise
        )

    def _evaluate_in_context(
        self,
        session_id: str,
        expression: str,
        *,
        context_id: int | None,
        await_promise: bool,
    ) -> Any:
        params: dict[str, Any] = {
            "expression": expression,
            "returnByValue": True,
            "awaitPromise": await_promise,
            "userGesture": True,
        }
        if context_id is not None:
            params["contextId"] = context_id
        res = self.call("Runtime.evaluate", params, session_id=session_id)
        if "exceptionDetails" in res:
            details = res["exceptionDetails"] or {}
            exc_obj = details.get("exception") or {}
            desc = exc_obj.get("description") or details.get("text") or "JS 执行异常"
            raise CDPError("EVALUATE_ERROR", str(desc), 422)
        remote = res.get("result") or {}
        if remote.get("subtype") == "null":
            return None
        if "value" in remote:
            return remote["value"]
        if remote.get("type") == "undefined":
            return None
        return remote.get("description")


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


def list_pages(profile_dir: str | Path, timeout: float = 30.0) -> list[dict[str, Any]]:
    with CDPBrowserSession(profile_dir, timeout=timeout) as cdp:
        return cdp.page_targets()


def new_page(profile_dir: str | Path, url: str = "about:blank") -> dict[str, Any]:
    with CDPBrowserSession(profile_dir) as cdp:
        created = cdp.call("Target.createTarget", {"url": url or "about:blank"})
        return {"target_id": created["targetId"], "url": url or "about:blank"}


def close_browser(profile_dir: str | Path, timeout: float = 5.0) -> bool:
    """Ask the browser to exit through CDP.

    Headless Chromium has no window that could receive WM_CLOSE, so CDP
    ``Browser.close`` is the only graceful shutdown path there. It also flushes
    Cookies and LocalStorage for windowed profiles.
    """
    try:
        with CDPBrowserSession(profile_dir, timeout=timeout) as session:
            session.send_async("Browser.close")
            try:
                session._ws.recv_json()
            except (CDPError, OSError):
                # The browser usually closes the socket without a reply.
                pass
        return True
    except (CDPError, OSError):
        return False


def close_page(profile_dir: str | Path, target_id: str) -> dict[str, Any]:
    with CDPBrowserSession(profile_dir) as cdp:
        res = cdp.call("Target.closeTarget", {"targetId": target_id})
        return {"target_id": target_id, "closed": bool(res.get("success", True))}


def navigate(
    profile_dir: str | Path,
    url: str,
    *,
    target_id: str = "",
    wait_until: str = "load",
    timeout: float = 30.0,
) -> dict[str, Any]:
    if not isinstance(url, str) or not url.strip():
        raise CDPError("INVALID_URL", "导航地址不能为空", 422)
    if wait_until not in ("none", "domcontentloaded", "load"):
        raise CDPError("INVALID_WAIT_UNTIL", "wait_until 须为 none、domcontentloaded 或 load", 422)
    clean_url = url.strip()
    with CDPBrowserSession(profile_dir, timeout=timeout) as cdp:
        sid, target = cdp.attach_page(target_id)
        prev_loader = (
            cdp.call("Page.getFrameTree", session_id=sid)
            .get("frameTree", {})
            .get("frame", {})
            .get("loaderId")
        )
        nav = cdp.call("Page.navigate", {"url": clean_url}, session_id=sid)
        if nav.get("errorText"):
            raise CDPError("NAVIGATION_FAILED", f"页面加载失败：{nav['errorText']}", 502)
        expected_loader = nav.get("loaderId")
        if wait_until != "none":
            deadline = time.monotonic() + timeout
            desired = ("interactive", "complete") if wait_until == "domcontentloaded" else ("complete",)
            while time.monotonic() < deadline:
                try:
                    if expected_loader and expected_loader != prev_loader:
                        cur_loader = (
                            cdp.call("Page.getFrameTree", session_id=sid)
                            .get("frameTree", {})
                            .get("frame", {})
                            .get("loaderId")
                        )
                        if cur_loader != expected_loader:
                            time.sleep(0.05)
                            continue
                    info = cdp.eval_isolated(
                        sid,
                        "({url: location.href, title: document.title || '', state: document.readyState})",
                    )
                    if isinstance(info, dict) and info.get("state") in desired and (
                        info.get("url") != "about:blank" or clean_url == "about:blank"
                    ):
                        return {
                            "target_id": target["target_id"],
                            "url": info["url"],
                            "title": info["title"],
                            "ready_state": info["state"],
                        }
                except CDPError:
                    pass
                time.sleep(0.06)
        info = cdp.eval_isolated(
            sid,
            "({url: location.href, title: document.title || '', state: document.readyState})",
        ) or {}
        return {
            "target_id": target["target_id"],
            "url": info.get("url", clean_url),
            "title": info.get("title", ""),
            "ready_state": info.get("state", ""),
        }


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


def snapshot(
    profile_dir: str | Path,
    *,
    target_id: str = "",
    max_elements: int = 120,
    include_text: bool = True,
    text_offset: int = 0,
    requested_fields: list[str] | None = None,
) -> dict[str, Any]:
    cap = max(1, min(int(max_elements), 500))
    if type(text_offset) is not int or not 0 <= text_offset <= 2**53 - 1:
        raise CDPError("INVALID_TEXT_OFFSET", "text_offset 必须为非负安全整数")
    fields = normalize_snapshot_fields(requested_fields)
    if fields and not include_text:
        raise CDPError("INVALID_SNAPSHOT_FIELDS", "核对正文字段需要开启 include_text")
    script = _SNAPSHOT_JS.replace("__MAX_ELEMENTS__", str(cap)).replace(
        "__INCLUDE_TEXT__", "true" if include_text else "false"
    ).replace("__TEXT_OFFSET__", str(text_offset)).replace("__REQUESTED_FIELDS__", json.dumps(fields))
    with CDPBrowserSession(profile_dir) as cdp:
        sid, target = cdp.attach_page(target_id)
        data = cdp.eval_isolated(sid, script)
        if not isinstance(data, dict) or not isinstance(data.get("text"), str) or not data.get("url"):
            raise CDPError("SNAPSHOT_UNAVAILABLE", "页面未返回正文快照和 URL")
        return {"target_id": target["target_id"], **data}


def _move_cursor(
    cdp: CDPBrowserSession,
    sid: str,
    target_id: str,
    end_x: float,
    end_y: float,
    *,
    humanized: bool = True,
    speed: float = 1.0,
    target_width: float = 36.0,
    viewport_w: float = 1280.0,
    viewport_h: float = 800.0,
    buttons: int = 0,
    button_name: str = "none",
) -> int:
    """Move cursor to `(end_x, end_y)`, optionally streaming a humanized Bézier/Fitts trajectory."""
    profile_key = str(cdp.profile_dir)
    if not humanized:
        cdp.call(
            "Input.dispatchMouseEvent",
            {"type": "mouseMoved", "x": end_x, "y": end_y, "button": button_name, "buttons": buttons},
            session_id=sid,
        )
        humanize.update_cursor(profile_key, target_id, end_x, end_y)
        _emit_cursor(profile_key, end_x, end_y, viewport_w, viewport_h, pressed=(buttons != 0))
        return 1

    start_x, start_y = humanize.get_or_seed_cursor(profile_key, target_id, viewport_w, viewport_h)
    samples = humanize.generate_mouse_trajectory(
        (start_x, start_y),
        (end_x, end_y),
        target_width=target_width,
        speed=speed,
        allow_overshoot=(buttons == 0),
    )
    # Stream intermediate trajectory frames at real HID cadence without stalling on
    # occluded/background tab 1Hz compositor ACKs, then flush & sync on the final frame.
    cdp.send_async(
        "Input.dispatchMouseEvent",
        {"type": "mouseMoved", "x": start_x, "y": start_y, "button": button_name, "buttons": buttons},
        session_id=sid,
    )
    _emit_cursor(profile_key, start_x, start_y, viewport_w, viewport_h, pressed=(buttons != 0))
    last_idx = len(samples) - 1
    for idx, sample in enumerate(samples):
        if sample.dt > 0:
            time.sleep(sample.dt)
        params = {"type": "mouseMoved", "x": sample.x, "y": sample.y, "button": button_name, "buttons": buttons}
        if idx < last_idx:
            cdp.send_async("Input.dispatchMouseEvent", params, session_id=sid)
        else:
            cdp.call("Input.dispatchMouseEvent", params, session_id=sid)
        _emit_cursor(profile_key, sample.x, sample.y, viewport_w, viewport_h, pressed=(buttons != 0))
    humanize.update_cursor(profile_key, target_id, end_x, end_y)
    return len(samples) + 1


def _button_mask(button: str) -> tuple[str, int]:
    if button == "right":
        return "right", 2
    if button == "middle":
        return "middle", 4
    return "left", 1


def _dispatch_click(
    cdp: CDPBrowserSession,
    sid: str,
    target_id: str,
    x: float,
    y: float,
    *,
    button: str = "left",
    click_count: int = 1,
    humanized: bool = True,
    speed: float = 1.0,
    target_width: float = 36.0,
    viewport_w: float = 1280.0,
    viewport_h: float = 800.0,
) -> int:
    btn, mask = _button_mask(button)
    moves = _move_cursor(
        cdp,
        sid,
        target_id,
        x,
        y,
        humanized=humanized,
        speed=speed,
        target_width=target_width,
        viewport_w=viewport_w,
        viewport_h=viewport_h,
    )
    clicks = max(1, min(int(click_count), 3))
    if not humanized:
        cdp.call(
            "Input.dispatchMouseEvent",
            {"type": "mousePressed", "x": x, "y": y, "button": btn, "buttons": mask, "clickCount": clicks},
            session_id=sid,
        )
        cdp.call(
            "Input.dispatchMouseEvent",
            {"type": "mouseReleased", "x": x, "y": y, "button": btn, "buttons": 0, "clickCount": clicks},
            session_id=sid,
        )
        return moves

    timings = humanize.sample_click_timings(speed=speed)
    time.sleep(timings["pre_press_sec"])
    cur_x, cur_y = x, y
    for idx in range(1, clicks + 1):
        _emit_cursor(cdp.profile_dir, cur_x, cur_y, viewport_w, viewport_h, pressed=True)
        cdp.call(
            "Input.dispatchMouseEvent",
            {"type": "mousePressed", "x": cur_x, "y": cur_y, "button": btn, "buttons": mask, "clickCount": idx},
            session_id=sid,
        )
        if idx == 1 and (timings["slip_dx"] or timings["slip_dy"]):
            time.sleep(timings["hold_sec"] * 0.45)
            cur_x = round(cur_x + timings["slip_dx"], 1)
            cur_y = round(cur_y + timings["slip_dy"], 1)
            cdp.call(
                "Input.dispatchMouseEvent",
                {"type": "mouseMoved", "x": cur_x, "y": cur_y, "button": btn, "buttons": mask},
                session_id=sid,
            )
            _emit_cursor(cdp.profile_dir, cur_x, cur_y, viewport_w, viewport_h, pressed=True)
            moves += 1
            time.sleep(timings["hold_sec"] * 0.55)
        else:
            time.sleep(timings["hold_sec"])
        cdp.call(
            "Input.dispatchMouseEvent",
            {"type": "mouseReleased", "x": cur_x, "y": cur_y, "button": btn, "buttons": 0, "clickCount": idx},
            session_id=sid,
        )
        _emit_cursor(cdp.profile_dir, cur_x, cur_y, viewport_w, viewport_h, pressed=False)
        if idx < clicks:
            time.sleep(timings["inter_click_sec"])
    humanize.update_cursor(str(cdp.profile_dir), target_id, cur_x, cur_y)
    return moves


def click(
    profile_dir: str | Path,
    selector: str | None = None,
    *,
    x: float | None = None,
    y: float | None = None,
    target_id: str = "",
    button: str = "left",
    click_count: int = 1,
    humanize_input: bool = True,
    speed: float = 1.0,
) -> dict[str, Any]:
    with CDPBrowserSession(profile_dir) as cdp:
        sid, target = cdp.attach_page(target_id)
        tw, vw, vh = 36.0, 1280.0, 800.0
        if selector:
            pos = cdp.eval_isolated(sid, _locate_selector_js(selector, jitter=humanize_input))
            if pos is None:
                raise CDPError("ELEMENT_NOT_FOUND", f"未找到匹配元素：{selector}", 404)
            if pos.get("hidden"):
                raise CDPError("ELEMENT_HIDDEN", f"目标元素不可见：{selector}", 422)
            cx, cy = float(pos["x"]), float(pos["y"])
            tw = min(float(pos.get("width") or 36.0), float(pos.get("height") or 36.0))
            vw = float(pos.get("viewport_w") or 1280.0)
            vh = float(pos.get("viewport_h") or 800.0)
        elif x is not None and y is not None:
            cx, cy = float(x), float(y)
        else:
            raise CDPError("MISSING_TARGET", "click 需要提供 selector 或 (x, y) 坐标", 422)
        moves = _dispatch_click(
            cdp,
            sid,
            target["target_id"],
            cx,
            cy,
            button=button,
            click_count=max(1, int(click_count)),
            humanized=humanize_input,
            speed=speed,
            target_width=tw,
            viewport_w=vw,
            viewport_h=vh,
        )
        return {
            "target_id": target["target_id"],
            "clicked": True,
            "x": round(cx, 1),
            "y": round(cy, 1),
            "humanized": humanize_input,
            "trajectory_steps": moves,
        }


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


def _dispatch_key(
    cdp: CDPBrowserSession,
    sid: str,
    key: str,
    *,
    humanized: bool = True,
    speed: float = 1.0,
) -> None:
    dwell = (0.048 / max(0.25, min(float(speed or 1.0), 4.0))) if humanized else 0.0
    if key in _KEY_DEFS:
        vk, k_val, code = _KEY_DEFS[key]
        down_params: dict[str, Any] = {
            "type": "rawKeyDown",
            "windowsVirtualKeyCode": vk,
            "key": k_val,
            "code": code,
        }
        if key == "Enter":
            down_params["text"] = "\r"
            down_params["unmodifiedText"] = "\r"
        elif key == "Space":
            down_params["text"] = " "
            down_params["unmodifiedText"] = " "
        cdp.call("Input.dispatchKeyEvent", down_params, session_id=sid)
        if dwell > 0:
            time.sleep(dwell)
        cdp.call(
            "Input.dispatchKeyEvent",
            {
                "type": "keyUp",
                "windowsVirtualKeyCode": vk,
                "key": k_val,
                "code": code,
            },
            session_id=sid,
        )
    elif len(key) == 1:
        vk = ord(key.upper())
        cdp.call(
            "Input.dispatchKeyEvent",
            {"type": "keyDown", "text": key, "unmodifiedText": key, "key": key, "windowsVirtualKeyCode": vk},
            session_id=sid,
        )
        if dwell > 0:
            time.sleep(dwell)
        cdp.call(
            "Input.dispatchKeyEvent",
            {"type": "keyUp", "key": key, "windowsVirtualKeyCode": vk},
            session_id=sid,
        )
    else:
        raise CDPError("UNSUPPORTED_KEY", f"不支持的按键名称：{key}", 422)


def _trusted_clear_focused(cdp: CDPBrowserSession, sid: str, *, humanized: bool = True) -> None:
    """Clear the focused input/textarea/contenteditable using trusted hardware key commands."""
    cdp.call(
        "Input.dispatchKeyEvent",
        {
            "type": "rawKeyDown",
            "windowsVirtualKeyCode": 65,
            "key": "a",
            "code": "KeyA",
            "commands": ["selectAll"],
        },
        session_id=sid,
    )
    cdp.call(
        "Input.dispatchKeyEvent",
        {"type": "keyUp", "windowsVirtualKeyCode": 65, "key": "a", "code": "KeyA"},
        session_id=sid,
    )
    if humanized:
        time.sleep(0.025)
    _dispatch_key(cdp, sid, "Backspace", humanized=humanized)


def _dispatch_typing_plan(cdp: CDPBrowserSession, sid: str, value: str, *, speed: float = 1.0) -> int:
    plan = humanize.generate_typing_plan(str(value), speed=speed)
    for step in plan:
        if step.flight_sec > 0:
            time.sleep(step.flight_sec)
        if step.kind == "key":
            modifiers = 8 if step.shift else 0
            if step.shift:
                cdp.call(
                    "Input.dispatchKeyEvent",
                    {
                        "type": "rawKeyDown",
                        "windowsVirtualKeyCode": 16,
                        "key": "Shift",
                        "code": "ShiftLeft",
                        "modifiers": 8,
                    },
                    session_id=sid,
                )
            down_type = "rawKeyDown" if step.key in ("Enter", "Tab") else "keyDown"
            down_params: dict[str, Any] = {
                "type": down_type,
                "windowsVirtualKeyCode": step.vk,
                "key": step.key,
                "code": step.code,
                "modifiers": modifiers,
            }
            if step.key != "Tab":
                down_params["text"] = step.text
                down_params["unmodifiedText"] = step.text.lower() if step.shift and step.text.isalpha() else step.text
            cdp.call("Input.dispatchKeyEvent", down_params, session_id=sid)
            if step.dwell_sec > 0:
                time.sleep(step.dwell_sec)
            cdp.call(
                "Input.dispatchKeyEvent",
                {
                    "type": "keyUp",
                    "windowsVirtualKeyCode": step.vk,
                    "key": step.key,
                    "code": step.code,
                    "modifiers": modifiers,
                },
                session_id=sid,
            )
            if step.shift:
                cdp.call(
                    "Input.dispatchKeyEvent",
                    {
                        "type": "keyUp",
                        "windowsVirtualKeyCode": 16,
                        "key": "Shift",
                        "code": "ShiftLeft",
                        "modifiers": 0,
                    },
                    session_id=sid,
                )
        else:
            cdp.call("Input.insertText", {"text": step.text}, session_id=sid)
    return len(plan)


def fill(
    profile_dir: str | Path,
    selector: str,
    value: str,
    *,
    target_id: str = "",
    clear: bool = True,
    submit: bool = False,
    humanize_input: bool = True,
    speed: float = 1.0,
) -> dict[str, Any]:
    if not selector:
        raise CDPError("MISSING_SELECTOR", "fill 需要提供 selector", 422)
    with CDPBrowserSession(profile_dir) as cdp:
        sid, target = cdp.attach_page(target_id)
        pos = cdp.eval_isolated(sid, _locate_selector_js(selector, jitter=humanize_input))
        if pos is None:
            raise CDPError("ELEMENT_NOT_FOUND", f"未找到输入框：{selector}", 404)
        if pos.get("hidden"):
            raise CDPError("ELEMENT_HIDDEN", f"输入框不可见：{selector}", 422)

        find_expr = _find_element_iife(selector)
        keystrokes = 0
        if pos.get("tag") == "select":
            _move_cursor(
                cdp,
                sid,
                target["target_id"],
                float(pos["x"]),
                float(pos["y"]),
                humanized=humanize_input,
                speed=speed,
                target_width=min(float(pos.get("width") or 36.0), float(pos.get("height") or 36.0)),
                viewport_w=float(pos.get("viewport_w") or 1280.0),
                viewport_h=float(pos.get("viewport_h") or 800.0),
            )
            sel_js = f"""
            (() => {{
              const el = {find_expr};
              if (!el) return false;
              el.value = {json.dumps(value)};
              el.dispatchEvent(new Event('input', {{ bubbles: true }}));
              el.dispatchEvent(new Event('change', {{ bubbles: true }}));
              return true;
            }})()
            """
            cdp.eval_isolated(sid, sel_js)
        else:
            _dispatch_click(
                cdp,
                sid,
                target["target_id"],
                float(pos["x"]),
                float(pos["y"]),
                humanized=humanize_input,
                speed=speed,
                target_width=min(float(pos.get("width") or 36.0), float(pos.get("height") or 36.0)),
                viewport_w=float(pos.get("viewport_w") or 1280.0),
                viewport_h=float(pos.get("viewport_h") or 800.0),
            )
            if clear and pos.get("has_value", True):
                _trusted_clear_focused(cdp, sid, humanized=humanize_input)
                # Fallback only if custom JS input mask prevented selectAll+Backspace
                still_non_empty = cdp.eval_isolated(
                    sid,
                    f"(() => {{ const el = {find_expr}; return Boolean(el && 'value' in el && el.value.length > 0); }})()",
                )
                if still_non_empty:
                    cdp.eval_isolated(
                        sid,
                        f"""
                        (() => {{
                          const el = {find_expr};
                          if (!el) return;
                          const proto = el.tagName === 'TEXTAREA'
                            ? window.HTMLTextAreaElement.prototype
                            : window.HTMLInputElement.prototype;
                          const desc = Object.getOwnPropertyDescriptor(proto, 'value');
                          if (desc && desc.set) desc.set.call(el, '');
                          else el.value = '';
                          el.dispatchEvent(new Event('input', {{ bubbles: true }}));
                        }})()
                        """,
                    )
            text_str = str(value)
            if text_str:
                if humanize_input and len(text_str) <= 180:
                    keystrokes = _dispatch_typing_plan(cdp, sid, text_str, speed=speed)
                else:
                    if humanize_input:
                        time.sleep(0.045 / max(0.25, min(float(speed or 1.0), 4.0)))
                    cdp.call("Input.insertText", {"text": text_str}, session_id=sid)
                    keystrokes = 1
            cdp.eval_isolated(
                sid,
                f"""
                (() => {{
                  const el = {find_expr};
                  if (el) el.dispatchEvent(new Event('change', {{ bubbles: true }}));
                }})()
                """,
            )
        if submit:
            if humanize_input:
                time.sleep(0.055 / max(0.25, min(float(speed or 1.0), 4.0)))
            _dispatch_key(cdp, sid, "Enter", humanized=humanize_input, speed=speed)
        return {
            "target_id": target["target_id"],
            "filled": True,
            "selector": selector,
            "humanized": humanize_input,
            "keystrokes": keystrokes,
        }


def move_mouse(
    profile_dir: str | Path,
    x: float,
    y: float,
    *,
    target_id: str = "",
    humanize_input: bool = True,
    speed: float = 1.0,
) -> dict[str, Any]:
    cx, cy = float(x), float(y)
    with CDPBrowserSession(profile_dir) as cdp:
        sid, target = cdp.attach_page(target_id)
        vp = cdp.eval_isolated(
            sid, "({w: Math.max(1, window.innerWidth || 1280), h: Math.max(1, window.innerHeight || 800)})"
        ) or {"w": 1280, "h": 800}
        steps = _move_cursor(
            cdp,
            sid,
            target["target_id"],
            cx,
            cy,
            humanized=humanize_input,
            speed=speed,
            viewport_w=float(vp["w"]),
            viewport_h=float(vp["h"]),
        )
        return {
            "target_id": target["target_id"],
            "moved": True,
            "x": round(cx, 1),
            "y": round(cy, 1),
            "humanized": humanize_input,
            "trajectory_steps": steps,
        }


def hover(
    profile_dir: str | Path,
    selector: str | None = None,
    *,
    x: float | None = None,
    y: float | None = None,
    target_id: str = "",
    humanize_input: bool = True,
    speed: float = 1.0,
) -> dict[str, Any]:
    with CDPBrowserSession(profile_dir) as cdp:
        sid, target = cdp.attach_page(target_id)
        tw, vw, vh = 36.0, 1280.0, 800.0
        if selector:
            pos = cdp.eval_isolated(sid, _locate_selector_js(selector, jitter=humanize_input))
            if pos is None:
                raise CDPError("ELEMENT_NOT_FOUND", f"未找到匹配元素：{selector}", 404)
            if pos.get("hidden"):
                raise CDPError("ELEMENT_HIDDEN", f"目标元素不可见：{selector}", 422)
            cx, cy = float(pos["x"]), float(pos["y"])
            tw = min(float(pos.get("width") or 36.0), float(pos.get("height") or 36.0))
            vw = float(pos.get("viewport_w") or 1280.0)
            vh = float(pos.get("viewport_h") or 800.0)
        elif x is not None and y is not None:
            cx, cy = float(x), float(y)
        else:
            raise CDPError("MISSING_TARGET", "hover 需要提供 selector 或 (x, y) 坐标", 422)
        steps = _move_cursor(
            cdp,
            sid,
            target["target_id"],
            cx,
            cy,
            humanized=humanize_input,
            speed=speed,
            target_width=tw,
            viewport_w=vw,
            viewport_h=vh,
        )
        return {
            "target_id": target["target_id"],
            "hovered": True,
            "x": round(cx, 1),
            "y": round(cy, 1),
            "humanized": humanize_input,
            "trajectory_steps": steps,
        }


def drag(
    profile_dir: str | Path,
    *,
    source_selector: str | None = None,
    target_selector: str | None = None,
    source_x: float | None = None,
    source_y: float | None = None,
    target_x: float | None = None,
    target_y: float | None = None,
    target_id: str = "",
    humanize_input: bool = True,
    speed: float = 1.0,
) -> dict[str, Any]:
    with CDPBrowserSession(profile_dir) as cdp:
        sid, target = cdp.attach_page(target_id)
        vw, vh = 1280.0, 800.0
        if source_selector:
            s_pos = cdp.eval_isolated(sid, _locate_selector_js(source_selector, jitter=humanize_input))
            if s_pos is None:
                raise CDPError("ELEMENT_NOT_FOUND", f"未找到拖拽起点元素：{source_selector}", 404)
            if s_pos.get("hidden"):
                raise CDPError("ELEMENT_HIDDEN", f"拖拽起点元素不可见：{source_selector}", 422)
            sx, sy = float(s_pos["x"]), float(s_pos["y"])
            vw = float(s_pos.get("viewport_w") or 1280.0)
            vh = float(s_pos.get("viewport_h") or 800.0)
        elif source_x is not None and source_y is not None:
            sx, sy = float(source_x), float(source_y)
        else:
            raise CDPError("MISSING_SOURCE", "drag 需要提供 source_selector 或 (source_x, source_y)", 422)

        if target_selector:
            t_pos = cdp.eval_isolated(sid, _locate_selector_js(target_selector, scroll_into_view=False, jitter=humanize_input))
            if t_pos is None:
                raise CDPError("ELEMENT_NOT_FOUND", f"未找到拖拽目标元素：{target_selector}", 404)
            if t_pos.get("hidden"):
                raise CDPError("ELEMENT_HIDDEN", f"拖拽目标元素不可见：{target_selector}", 422)
            tx, ty = float(t_pos["x"]), float(t_pos["y"])
        elif target_x is not None and target_y is not None:
            tx, ty = float(target_x), float(target_y)
        else:
            raise CDPError("MISSING_TARGET", "drag 需要提供 target_selector 或 (target_x, target_y)", 422)

        spd = max(0.25, min(float(speed or 1.0), 4.0))
        s1 = _move_cursor(
            cdp, sid, target["target_id"], sx, sy, humanized=humanize_input, speed=spd, viewport_w=vw, viewport_h=vh
        )
        if humanize_input:
            time.sleep(0.045 / spd)
        cdp.call(
            "Input.dispatchMouseEvent",
            {"type": "mousePressed", "x": sx, "y": sy, "button": "left", "buttons": 1, "clickCount": 1},
            session_id=sid,
        )
        if humanize_input:
            time.sleep(0.075 / spd)
        s2 = _move_cursor(
            cdp,
            sid,
            target["target_id"],
            tx,
            ty,
            humanized=humanize_input,
            speed=spd * 0.72,
            viewport_w=vw,
            viewport_h=vh,
            buttons=1,
            button_name="left",
        )
        if humanize_input:
            time.sleep(0.055 / spd)
        cdp.call(
            "Input.dispatchMouseEvent",
            {"type": "mouseReleased", "x": tx, "y": ty, "button": "left", "buttons": 0, "clickCount": 1},
            session_id=sid,
        )
        return {
            "target_id": target["target_id"],
            "dragged": True,
            "from": {"x": round(sx, 1), "y": round(sy, 1)},
            "to": {"x": round(tx, 1), "y": round(ty, 1)},
            "humanized": humanize_input,
            "trajectory_steps": s1 + s2,
        }


def scroll(
    profile_dir: str | Path,
    *,
    delta_x: float = 0.0,
    delta_y: float = 600.0,
    selector: str | None = None,
    x: float | None = None,
    y: float | None = None,
    target_id: str = "",
    humanize_input: bool = True,
    speed: float = 1.0,
) -> dict[str, Any]:
    dx, dy = float(delta_x), float(delta_y)
    with CDPBrowserSession(profile_dir) as cdp:
        sid, target = cdp.attach_page(target_id)
        vp = cdp.eval_isolated(
            sid,
            "({w: Math.max(1, window.innerWidth || 1280), h: Math.max(1, window.innerHeight || 800)})",
        ) or {"w": 1280, "h": 800}
        vw, vh = float(vp["w"]), float(vp["h"])

        if selector:
            pos = cdp.eval_isolated(sid, _locate_selector_js(selector, jitter=humanize_input))
            if pos is None:
                raise CDPError("ELEMENT_NOT_FOUND", f"未找到滚动容器：{selector}", 404)
            if pos.get("hidden"):
                raise CDPError("ELEMENT_HIDDEN", f"滚动容器不可见：{selector}", 422)
            cx, cy = float(pos["x"]), float(pos["y"])
            _move_cursor(
                cdp, sid, target["target_id"], cx, cy, humanized=humanize_input, speed=speed, viewport_w=vw, viewport_h=vh
            )
        elif x is not None and y is not None:
            cx, cy = float(x), float(y)
            _move_cursor(
                cdp, sid, target["target_id"], cx, cy, humanized=humanize_input, speed=speed, viewport_w=vw, viewport_h=vh
            )
        else:
            cx, cy = humanize.get_or_seed_cursor(str(cdp.profile_dir), target["target_id"], vw, vh)
            if not (8.0 <= cx <= vw - 8.0 and 8.0 <= cy <= vh - 8.0):
                cx, cy = vw / 2.0, vh / 2.0

        before = cdp.eval_isolated(
            sid, "({x: Math.round(window.scrollX), y: Math.round(window.scrollY)})"
        ) or {"x": 0, "y": 0}

        if humanize_input:
            wheel_steps = humanize.generate_wheel_steps(dx, dy, speed=speed)
            last_w = len(wheel_steps) - 1
            for idx, (s_dx, s_dy, s_dt) in enumerate(wheel_steps):
                params = {"type": "mouseWheel", "x": cx, "y": cy, "deltaX": s_dx, "deltaY": s_dy}
                if idx < last_w:
                    cdp.send_async("Input.dispatchMouseEvent", params, session_id=sid)
                    time.sleep(s_dt)
                else:
                    cdp.call("Input.dispatchMouseEvent", params, session_id=sid)
            ticks = len(wheel_steps)
        else:
            cdp.call(
                "Input.dispatchMouseEvent",
                {"type": "mouseWheel", "x": cx, "y": cy, "deltaX": dx, "deltaY": dy},
                session_id=sid,
            )
            ticks = 1

        after = before
        deadline = time.monotonic() + 0.22
        while time.monotonic() < deadline:
            time.sleep(0.035)
            after = cdp.eval_isolated(
                sid, "({x: Math.round(window.scrollX), y: Math.round(window.scrollY)})"
            ) or after
            if after.get("x") != before.get("x") or after.get("y") != before.get("y"):
                break
        return {
            "target_id": target["target_id"],
            "scrolled": True,
            "delta_x": dx,
            "delta_y": dy,
            "scroll_x": after.get("x", 0),
            "scroll_y": after.get("y", 0),
            "humanized": humanize_input,
            "wheel_ticks": ticks,
        }


def wait_for(
    profile_dir: str | Path,
    *,
    selector: str = "",
    text: str = "",
    url_contains: str = "",
    state: str = "visible",
    timeout: float = 15.0,
    target_id: str = "",
) -> dict[str, Any]:
    if state not in ("visible", "attached", "hidden"):
        raise CDPError("INVALID_STATE", "state 须为 visible、attached 或 hidden", 422)
    sel = (selector or "").strip()
    txt = (text or "").strip()
    url_sub = (url_contains or "").strip()
    if not sel and not txt and not url_sub:
        raise CDPError("MISSING_CONDITION", "wait_for 需提供 selector、text 或 url_contains 至少一项", 422)
    wait_sec = max(0.1, min(float(timeout), 120.0))
    find_expr = _find_element_iife(sel) if sel else "null"
    url_expr = f"location.href.includes({json.dumps(url_sub)})" if url_sub else "true"
    check_script = f"""
    (() => {{
      const urlOk = {url_expr};
      if (!urlOk) return {{ matched: false, url: location.href, title: document.title || '' }};
      const textNeedle = {json.dumps(txt)};
      if (textNeedle) {{
        const bodyTxt = (document.body && (document.body.innerText || document.body.textContent)) || '';
        if (!bodyTxt.includes(textNeedle)) {{
          return {{ matched: false, url: location.href, title: document.title || '' }};
        }}
      }}
      const hasSel = {json.dumps(bool(sel))};
      if (hasSel) {{
        const el = {find_expr};
        const isVis = (node) => {{
          if (!node) return false;
          const st = window.getComputedStyle(node);
          if (!st || st.display === 'none' || st.visibility === 'hidden' || Number(st.opacity) === 0) return false;
          const r = node.getBoundingClientRect();
          return r.width > 0 && r.height > 0;
        }};
        const mode = {json.dumps(state)};
        const selOk = mode === 'attached' ? Boolean(el) : (mode === 'hidden' ? !isVis(el) : isVis(el));
        if (!selOk) return {{ matched: false, url: location.href, title: document.title || '' }};
      }}
      return {{ matched: true, url: location.href, title: document.title || '' }};
    }})()
    """
    started = time.monotonic()
    deadline = started + wait_sec
    last_info: dict[str, Any] = {}
    with CDPBrowserSession(profile_dir, timeout=max(wait_sec + 5.0, 15.0)) as cdp:
        sid, target = cdp.attach_page(target_id)
        while True:
            try:
                res = cdp.eval_isolated(sid, check_script)
                if isinstance(res, dict):
                    last_info = res
                    if res.get("matched"):
                        return {
                            "target_id": target["target_id"],
                            "matched": True,
                            "url": res.get("url", ""),
                            "title": res.get("title", ""),
                            "elapsed_ms": int((time.monotonic() - started) * 1000),
                        }
            except CDPError:
                pass
            if time.monotonic() >= deadline:
                raise CDPError(
                    "WAIT_TIMEOUT",
                    f"等待页面条件超时（{wait_sec:.1f}s）：当前 URL={last_info.get('url', '')}",
                    408,
                )
            time.sleep(0.08)


def navigate_history(
    profile_dir: str | Path,
    action: str = "back",
    *,
    target_id: str = "",
    timeout: float = 15.0,
) -> dict[str, Any]:
    act = (action or "").strip().lower()
    if act not in ("back", "forward", "reload"):
        raise CDPError("INVALID_HISTORY_ACTION", "action 须为 back、forward 或 reload", 422)
    with CDPBrowserSession(profile_dir, timeout=timeout) as cdp:
        sid, target = cdp.attach_page(target_id)
        navigated = True
        if act == "reload":
            cdp.call("Page.reload", {"ignoreCache": False}, session_id=sid)
        else:
            hist = cdp.call("Page.getNavigationHistory", session_id=sid)
            idx = int(hist.get("currentIndex", 0))
            entries = hist.get("entries") or []
            next_idx = idx - 1 if act == "back" else idx + 1
            if 0 <= next_idx < len(entries):
                cdp.call(
                    "Page.navigateToHistoryEntry",
                    {"entryId": entries[next_idx]["id"]},
                    session_id=sid,
                )
            else:
                navigated = False

        if navigated:
            deadline = time.monotonic() + min(timeout, 8.0)
            while time.monotonic() < deadline:
                time.sleep(0.06)
                try:
                    info = cdp.eval_isolated(
                        sid,
                        "({url: location.href, title: document.title || '', state: document.readyState})",
                    )
                    if isinstance(info, dict) and info.get("state") in ("interactive", "complete"):
                        return {
                            "target_id": target["target_id"],
                            "action": act,
                            "navigated": True,
                            "url": info.get("url", ""),
                            "title": info.get("title", ""),
                            "ready_state": info.get("state", ""),
                        }
                except CDPError:
                    pass
        info = cdp.eval_isolated(
            sid,
            "({url: location.href, title: document.title || '', state: document.readyState})",
        ) or {}
        return {
            "target_id": target["target_id"],
            "action": act,
            "navigated": navigated,
            "url": info.get("url", ""),
            "title": info.get("title", ""),
            "ready_state": info.get("state", ""),
        }


def press_key(
    profile_dir: str | Path,
    key: str,
    *,
    target_id: str = "",
    humanize_input: bool = True,
    speed: float = 1.0,
) -> dict[str, Any]:
    with CDPBrowserSession(profile_dir) as cdp:
        sid, target = cdp.attach_page(target_id)
        _dispatch_key(cdp, sid, key, humanized=humanize_input, speed=speed)
        return {"target_id": target["target_id"], "pressed": key, "humanized": humanize_input}


def evaluate(
    profile_dir: str | Path,
    expression: str,
    *,
    target_id: str = "",
    isolated: bool = False,
    await_promise: bool = True,
) -> dict[str, Any]:
    if not isinstance(expression, str) or not expression.strip():
        raise CDPError("EMPTY_EXPRESSION", "JS 表达式不能为空", 422)
    with CDPBrowserSession(profile_dir) as cdp:
        sid, target = cdp.attach_page(target_id)
        result = (
            cdp.eval_isolated(sid, expression, await_promise=await_promise)
            if isolated
            else cdp.eval_main(sid, expression, await_promise=await_promise)
        )
        return {"target_id": target["target_id"], "result": result}


def set_file_input(
    profile_dir: str | Path,
    files: list[str | Path],
    *,
    selector: str = "input[type='file']",
    target_id: str = "",
) -> dict[str, Any]:
    """Attach local video/image files to a file input via DOM.setFileInputFiles (zero Runtime.enable)."""
    if not files:
        raise CDPError("EMPTY_FILES", "请至少提供 1 个本地素材文件", 422)
    clean_paths: list[str] = []
    has_video = False
    for raw in files:
        p = Path(raw).expanduser().resolve()
        if not p.is_file():
            raise CDPError("FILE_NOT_FOUND", f"本地素材文件不存在：{raw}", 404)
        if p.suffix.lower() in {".mp4", ".mov", ".webm", ".m4v", ".avi", ".mkv"}:
            has_video = True
        clean_paths.append(str(p))

    sel = (selector or "input[type='file']").strip() or "input[type='file']"
    with CDPBrowserSession(profile_dir) as sess:
        sid, target = sess.attach_page(target_id)
        doc = sess.call("DOM.getDocument", {"depth": -1, "pierce": True}, session_id=sid)
        root = doc.get("root") or {}
        root_id = int(root.get("nodeId") or 0)

        chosen_node_id: int | None = None
        chosen_backend_id: int | None = None

        if root_id and sel != "input[type='file']":
            try:
                q = sess.call("DOM.querySelector", {"nodeId": root_id, "selector": sel}, session_id=sid)
                nid = int(q.get("nodeId") or 0)
                if nid > 0:
                    chosen_node_id = nid
            except Exception:
                chosen_node_id = None

        if chosen_node_id is None:
            # Walk pierced DOM + ShadowRoots + iframes to find best <input type="file">
            candidates: list[tuple[int, int]] = []

            def _walk(node: dict[str, Any]) -> None:
                if str(node.get("nodeName") or "").upper() == "INPUT":
                    attrs_raw = node.get("attributes") or []
                    attrs = {
                        str(attrs_raw[i]).lower(): str(attrs_raw[i + 1])
                        for i in range(0, len(attrs_raw) - 1, 2)
                    }
                    if attrs.get("type", "").lower() == "file":
                        accept = attrs.get("accept", "").lower()
                        score = 1
                        if has_video and ("video" in accept or ".mp4" in accept or not accept):
                            score = 3 if "video" in accept or ".mp4" in accept else 2
                        elif not has_video and ("image" in accept or not accept):
                            score = 3 if "image" in accept else 2
                        bid = int(node.get("backendNodeId") or 0)
                        if bid > 0:
                            candidates.append((score, bid))
                for child in node.get("children") or []:
                    _walk(child)
                for sr in node.get("shadowRoots") or []:
                    _walk(sr)
                if isinstance(node.get("contentDocument"), dict):
                    _walk(node["contentDocument"])

            _walk(root)
            if candidates:
                candidates.sort(key=lambda x: x[0], reverse=True)
                chosen_backend_id = candidates[0][1]

        if chosen_node_id is None and chosen_backend_id is None and root_id:
            try:
                q = sess.call(
                    "DOM.querySelector",
                    {"nodeId": root_id, "selector": "input[type='file']"},
                    session_id=sid,
                )
                nid = int(q.get("nodeId") or 0)
                if nid > 0:
                    chosen_node_id = nid
            except Exception:
                pass

        if chosen_node_id is None and chosen_backend_id is None:
            raise CDPError("FILE_INPUT_NOT_FOUND", "当前页面未找到文件上传控件 (<input type='file'>)", 422)

        params: dict[str, Any] = {"files": clean_paths}
        if chosen_backend_id is not None:
            params["backendNodeId"] = chosen_backend_id
        else:
            params["nodeId"] = chosen_node_id
        sess.call("DOM.setFileInputFiles", params, session_id=sid)
        return {
            "target_id": target["target_id"],
            "uploaded_count": len(clean_paths),
            "files": [Path(p).name for p in clean_paths],
        }


def minimize_browser_window(profile_dir: str | Path) -> bool:
    """Minimize external Chromium OS window so background Agent work never covers Moltskin."""
    try:
        with CDPBrowserSession(profile_dir, timeout=4.0) as sess:
            deadline = time.monotonic() + 2.5
            target: dict[str, Any] | None = None
            while time.monotonic() < deadline:
                pages = sess.page_targets()
                if pages:
                    target = pages[0]
                    break
                time.sleep(0.06)
            if not target:
                return False
            win = sess.call("Browser.getWindowForTarget", {"targetId": target["target_id"]})
            sess.call(
                "Browser.setWindowBounds",
                {"windowId": win["windowId"], "bounds": {"windowState": "minimized"}},
            )
            return True
    except Exception:
        return False


def screenshot(
    profile_dir: str | Path,
    *,
    target_id: str = "",
    full_page: bool = False,
    image_format: str = "png",
    timeout: float = 5.0,
) -> dict[str, Any]:
    fmt = "jpeg" if image_format == "jpeg" else "png"
    with CDPBrowserSession(profile_dir, timeout=max(0.5, float(timeout))) as cdp:
        sid, target = cdp.attach_page(target_id)
        # On macOS Cocoa, miniaturized NSWindows suspend ui::Compositor; restore behind panel if needed
        try:
            win = cdp.call("Browser.getWindowForTarget", {"targetId": target["target_id"]})
            if (win.get("bounds") or {}).get("windowState") == "minimized":
                cdp.call(
                    "Browser.setWindowBounds",
                    {"windowId": win["windowId"], "bounds": {"windowState": "normal"}},
                )
                time.sleep(0.05)
        except Exception:
            pass
        try:
            cdp.call("Emulation.setFocusEmulationEnabled", {"enabled": True}, session_id=sid)
            time.sleep(0.03)
        except Exception:
            pass
        params: dict[str, Any] = {"format": fmt}
        if full_page:
            metrics = cdp.call("Page.getLayoutMetrics", session_id=sid)
            size = metrics.get("cssContentSize") or metrics.get("contentSize") or {}
            width = max(1, min(int(size.get("width") or 1280), 8192))
            height = max(1, min(int(size.get("height") or 800), 16384))
            params["clip"] = {"x": 0, "y": 0, "width": width, "height": height, "scale": 1}
            params["captureBeyondViewport"] = True
        captured = cdp.call("Page.captureScreenshot", params, session_id=sid)
        b64 = captured["data"]
        return {
            "target_id": target["target_id"],
            "format": fmt,
            "mime_type": f"image/{fmt}",
            "data_base64": b64,
        }


def export_live_cookies(profile_dir: str | Path) -> list[dict[str, Any]]:
    """Read all decrypted cookies from the running Chromium instance via Storage.getCookies."""
    with CDPBrowserSession(profile_dir, timeout=5.0) as cdp:
        raw_cookies = cdp.call("Storage.getCookies").get("cookies") or []
    result: list[dict[str, Any]] = []
    for c in raw_cookies:
        if c.get("partitionKey"):
            continue
        same_site = str(c.get("sameSite") or "unspecified").lower()
        same_site = {"none": "no_restriction", "lax": "lax", "strict": "strict"}.get(
            same_site, "unspecified"
        )
        expires = float(c.get("expires") or -1)
        if c.get("session") or expires <= 0:
            expires = -1
        result.append(
            {
                "name": c["name"],
                "value": c.get("value", ""),
                "domain": c["domain"],
                "path": c.get("path") or "/",
                "expires": expires,
                "secure": bool(c.get("secure")),
                "httpOnly": bool(c.get("httpOnly")),
                "sameSite": same_site,
            }
        )
    return result


def apply_session_cookies_and_open(
    profile_dir: str | Path,
    cookies: list[dict[str, Any]],
    urls: list[str] | tuple[str, ...] = (),
    *,
    timeout: float = 8.0,
) -> int:
    """Inject pending imported session cookies via Storage.setCookies before opening startup URLs."""
    cdp_same_site = {
        "no_restriction": "None",
        "none": "None",
        "lax": "Lax",
        "strict": "Strict",
    }
    params: list[dict[str, Any]] = []
    for c in cookies:
        entry: dict[str, Any] = {
            "name": c["name"],
            "value": c.get("value", ""),
            "domain": c["domain"],
            "path": c.get("path") or "/",
            "secure": bool(c.get("secure")),
            "httpOnly": bool(c.get("httpOnly")),
        }
        ss = cdp_same_site.get(str(c.get("sameSite") or "").lower())
        if ss:
            entry["sameSite"] = ss
        exp = float(c.get("expires") or -1)
        if exp > 0:
            entry["expires"] = exp
        params.append(entry)
    with CDPBrowserSession(profile_dir, timeout=timeout) as session:
        if params:
            session.call("Storage.setCookies", {"cookies": params})
        if urls:
            deadline = time.monotonic() + 3.0
            sid = None
            while time.monotonic() < deadline:
                try:
                    sid, _ = session.attach_page("")
                    break
                except CDPError:
                    time.sleep(0.05)
            if sid is not None:
                session.call("Page.navigate", {"url": urls[0]}, session_id=sid)
                for extra in urls[1:]:
                    session.call("Target.createTarget", {"url": extra})
            else:
                for u in urls:
                    session.call("Target.createTarget", {"url": u})
    return len(params)

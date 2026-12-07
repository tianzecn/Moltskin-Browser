"""Non-blocking asyncio loopback CDP client for high-concurrency multi-window control.

Mirrors the exact anti-detection protocol of ``cdp.py`` (strict 127.0.0.1 loopback,
no ``Runtime.enable`` / ``Debugger.enable`` / ``Console.enable``, isolated-world
DOM evaluation, trusted browser-level ``Input`` events) while replacing blocking
``socket`` I/O and ``time.sleep`` with ``asyncio.open_connection`` and
``asyncio.sleep``. This allows dozens of concurrent browser windows to execute
humanized mouse/keyboard trajectories, navigations, and ``wait_for`` loops on the
FastAPI event loop without consuming AnyIO worker threads.
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import os
from pathlib import Path
import socket
import struct
import time
from typing import Any

from . import cdp as sync_cdp
from . import humanize
from .cdp_common import (
    CDPError,
    _KEY_DEFS,
    _SNAPSHOT_JS,
    _WS_GUID,
    _button_mask,
    _emit_cursor,
    _find_element_iife,
    _locate_selector_js,
    normalize_snapshot_fields,
)


async def read_devtools_endpoint(profile_dir: str | Path, timeout: float = 5.0) -> tuple[int, str]:
    """Non-blocking version of ``cdp.read_devtools_endpoint``."""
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
        await asyncio.sleep(0.05)


class _AsyncLoopbackWebSocket:
    """Minimal asyncio RFC 6455 WebSocket client bound strictly to 127.0.0.1."""

    def __init__(
        self,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
        timeout: float = 30.0,
    ):
        self._reader = reader
        self._writer = writer
        self._timeout = max(0.5, float(timeout))

    @classmethod
    async def connect(cls, port: int, path: str, timeout: float = 30.0) -> "_AsyncLoopbackWebSocket":
        t = max(0.5, float(timeout))
        try:
            reader, writer = await asyncio.wait_for(
                asyncio.open_connection("127.0.0.1", port, limit=16 * 1024 * 1024),
                timeout=t,
            )
        except asyncio.TimeoutError as exc:
            raise CDPError("CDP_CONNECT_TIMEOUT", "连接本地浏览器调试端口超时", 504) from exc
        except OSError as exc:
            raise CDPError("CDP_CONNECT_FAILED", f"无法连接本地浏览器调试端口：{exc}", 409) from exc

        sock = writer.get_extra_info("socket")
        if sock is not None:
            try:
                sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            except OSError:
                pass

        ws = cls(reader, writer, timeout=t)
        try:
            await ws._handshake(port, path)
        except Exception:
            await ws.close()
            raise
        return ws

    async def _handshake(self, port: int, path: str) -> None:
        raw_key = base64.b64encode(os.urandom(16)).decode("ascii")
        req = (
            f"GET {path} HTTP/1.1\r\n"
            f"Host: 127.0.0.1:{port}\r\n"
            f"Upgrade: websocket\r\n"
            f"Connection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {raw_key}\r\n"
            f"Sec-WebSocket-Version: 13\r\n\r\n"
        )
        self._writer.write(req.encode("latin-1"))
        await asyncio.wait_for(self._writer.drain(), timeout=self._timeout)
        try:
            raw_head = await asyncio.wait_for(self._reader.readuntil(b"\r\n\r\n"), timeout=self._timeout)
        except asyncio.TimeoutError as exc:
            raise CDPError("CDP_HANDSHAKE_TIMEOUT", "本地调试端口握手超时", 504) from exc
        except (asyncio.IncompleteReadError, asyncio.LimitOverrunError, OSError) as exc:
            raise CDPError("CDP_HANDSHAKE_FAILED", "本地调试端口握手中断", 502) from exc

        if len(raw_head) > 65536:
            raise CDPError("CDP_HANDSHAKE_FAILED", "本地调试端口响应异常", 502)
        head = raw_head[:-4].decode("latin-1")
        lines = head.split("\r\n")
        if not lines or " 101 " not in lines[0]:
            raise CDPError("CDP_HANDSHAKE_FAILED", f"本地调试端口拒绝连接：{lines[0] if lines else ''}", 502)
        expected_accept = base64.b64encode(
            hashlib.sha1((raw_key + _WS_GUID).encode("ascii")).digest()
        ).decode("ascii")
        headers = {}
        for line in lines[1:]:
            k, _, v = line.partition(":")
            headers[k.strip().lower()] = v.strip()
        if headers.get("sec-websocket-accept") != expected_accept:
            raise CDPError("CDP_HANDSHAKE_FAILED", "WebSocket 握手校验失败", 502)

    async def _read_exact(self, n: int) -> bytes:
        if n <= 0:
            return b""
        try:
            return await asyncio.wait_for(self._reader.readexactly(n), timeout=self._timeout)
        except asyncio.TimeoutError as exc:
            raise CDPError("CDP_TIMEOUT", "等待浏览器调试响应超时", 504) from exc
        except (asyncio.IncompleteReadError, OSError) as exc:
            raise CDPError("CDP_CLOSED", "浏览器调试连接已关闭", 409) from exc

    async def _send_frame(self, opcode: int, payload: bytes) -> None:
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
        try:
            self._writer.write(bytes(header) + masked)
            await asyncio.wait_for(self._writer.drain(), timeout=self._timeout)
        except asyncio.TimeoutError as exc:
            raise CDPError("CDP_TIMEOUT", "向浏览器发送调试指令超时", 504) from exc
        except OSError as exc:
            raise CDPError("CDP_CLOSED", "浏览器调试连接已关闭", 409) from exc

    async def send_json(self, payload: dict[str, Any]) -> None:
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        await self._send_frame(0x1, raw)

    async def recv_json(self) -> dict[str, Any]:
        fragments = bytearray()
        while True:
            b0, b1 = await self._read_exact(2)
            fin = bool(b0 & 0x80)
            opcode = b0 & 0x0F
            masked = bool(b1 & 0x80)
            length = b1 & 0x7F
            if length == 126:
                length = struct.unpack("!H", await self._read_exact(2))[0]
            elif length == 127:
                length = struct.unpack("!Q", await self._read_exact(8))[0]
            mask_key = await self._read_exact(4) if masked else b""
            data = await self._read_exact(length) if length else b""
            if masked:
                data = bytes(b ^ mask_key[i & 3] for i, b in enumerate(data))

            if opcode == 0x8:  # Close
                raise CDPError("CDP_CLOSED", "浏览器调试连接已关闭", 409)
            if opcode == 0x9:  # Ping -> Pong
                await self._send_frame(0xA, data)
                continue
            if opcode == 0xA:  # Pong
                continue
            if opcode in (0x0, 0x1, 0x2):
                fragments.extend(data)
                if fin:
                    return json.loads(fragments.decode("utf-8"))

    async def close(self) -> None:
        try:
            self._writer.close()
            await self._writer.wait_closed()
        except Exception:
            pass


class AsyncCDPBrowserSession:
    """Short-lived non-blocking asyncio CDP session against a local Chromium profile."""

    def __init__(self, profile_dir: str | Path, timeout: float = 30.0):
        self.profile_dir = Path(profile_dir)
        self.timeout = max(0.5, float(timeout))
        self._ws: _AsyncLoopbackWebSocket | None = None
        self._next_id = 0

    async def __aenter__(self) -> "AsyncCDPBrowserSession":
        port, ws_path = await read_devtools_endpoint(self.profile_dir, timeout=min(self.timeout, 5.0))
        self._ws = await _AsyncLoopbackWebSocket.connect(port, ws_path, timeout=self.timeout)
        return self

    async def __aexit__(self, *_args: Any) -> None:
        await self.close()

    async def close(self) -> None:
        if self._ws is not None:
            await self._ws.close()
            self._ws = None

    async def send_async(
        self,
        method: str,
        params: dict[str, Any] | None = None,
        *,
        session_id: str | None = None,
    ) -> int:
        if method in ("Runtime.enable", "Debugger.enable", "Console.enable"):
            raise CDPError("CDP_FORBIDDEN_METHOD", f"反检测安全策略禁止调用 {method}", 422)
        assert self._ws is not None
        self._next_id += 1
        call_id = self._next_id
        msg: dict[str, Any] = {"id": call_id, "method": method}
        if params:
            msg["params"] = params
        if session_id:
            msg["sessionId"] = session_id
        await self._ws.send_json(msg)
        return call_id

    async def call(
        self,
        method: str,
        params: dict[str, Any] | None = None,
        *,
        session_id: str | None = None,
    ) -> dict[str, Any]:
        assert self._ws is not None
        call_id = await self.send_async(method, params, session_id=session_id)
        while True:
            incoming = await self._ws.recv_json()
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

    async def page_targets(self) -> list[dict[str, Any]]:
        infos = (await self.call("Target.getTargets")).get("targetInfos") or []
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

    async def resolve_page_target(self, target_id: str = "", *, create_if_empty: bool = True) -> dict[str, Any]:
        pages = await self.page_targets()
        if target_id:
            for p in pages:
                if p["target_id"] == target_id:
                    return p
            raise CDPError("TARGET_NOT_FOUND", f"未找到标签页 {target_id}", 404)
        if pages:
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
        created = await self.call("Target.createTarget", {"url": "about:blank", "background": True})
        return {"target_id": created["targetId"], "title": "", "url": "about:blank", "attached": False}

    async def attach_page(self, target_id: str = "") -> tuple[str, dict[str, Any]]:
        target = await self.resolve_page_target(target_id)
        attached = await self.call(
            "Target.attachToTarget",
            {"targetId": target["target_id"], "flatten": True},
        )
        return attached["sessionId"], target

    async def eval_isolated(
        self,
        session_id: str,
        expression: str,
        *,
        await_promise: bool = True,
    ) -> Any:
        tree = await self.call("Page.getFrameTree", session_id=session_id)
        frame_id = tree["frameTree"]["frame"]["id"]
        world = await self.call(
            "Page.createIsolatedWorld",
            {
                "frameId": frame_id,
                "worldName": "moltskin_isolated",
                "grantUniveralAccess": True,
            },
            session_id=session_id,
        )
        ctx_id = world["executionContextId"]
        return await self._evaluate_in_context(
            session_id, expression, context_id=ctx_id, await_promise=await_promise
        )

    async def eval_main(
        self,
        session_id: str,
        expression: str,
        *,
        await_promise: bool = True,
    ) -> Any:
        return await self._evaluate_in_context(
            session_id, expression, context_id=None, await_promise=await_promise
        )

    async def _evaluate_in_context(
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
        res = await self.call("Runtime.evaluate", params, session_id=session_id)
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


# ---------------------------------------------------------------------------
# High-level async page-control operations (0 worker threads on FastAPI loop)
# ---------------------------------------------------------------------------


async def list_pages(profile_dir: str | Path) -> list[dict[str, Any]]:
    async with AsyncCDPBrowserSession(profile_dir) as session:
        return await session.page_targets()


async def new_page(profile_dir: str | Path, url: str = "about:blank", *, background: bool = True) -> dict[str, Any]:
    async with AsyncCDPBrowserSession(profile_dir) as session:
        params: dict[str, Any] = {"url": url or "about:blank"}
        if background:
            params["background"] = True
        created = await session.call("Target.createTarget", params)
        return {"target_id": created["targetId"], "url": url or "about:blank"}


async def close_page(profile_dir: str | Path, target_id: str) -> dict[str, Any]:
    async with AsyncCDPBrowserSession(profile_dir) as session:
        res = await session.call("Target.closeTarget", {"targetId": target_id})
        return {"target_id": target_id, "closed": bool(res.get("success", True))}


async def navigate(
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
    async with AsyncCDPBrowserSession(profile_dir, timeout=timeout) as session:
        sid, target = await session.attach_page(target_id)
        prev_loader = (
            (await session.call("Page.getFrameTree", session_id=sid))
            .get("frameTree", {})
            .get("frame", {})
            .get("loaderId")
        )
        nav = await session.call("Page.navigate", {"url": clean_url}, session_id=sid)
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
                            (await session.call("Page.getFrameTree", session_id=sid))
                            .get("frameTree", {})
                            .get("frame", {})
                            .get("loaderId")
                        )
                        if cur_loader != expected_loader:
                            await asyncio.sleep(0.05)
                            continue
                    info = await session.eval_isolated(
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
                await asyncio.sleep(0.06)
        info = (
            await session.eval_isolated(
                sid,
                "({url: location.href, title: document.title || '', state: document.readyState})",
            )
            or {}
        )
        return {
            "target_id": target["target_id"],
            "url": info.get("url", clean_url),
            "title": info.get("title", ""),
            "ready_state": info.get("state", ""),
        }


async def snapshot(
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
    script = (
        _SNAPSHOT_JS.replace("__MAX_ELEMENTS__", str(cap))
        .replace("__INCLUDE_TEXT__", "true" if include_text else "false")
        .replace("__TEXT_OFFSET__", str(text_offset))
        .replace("__REQUESTED_FIELDS__", json.dumps(fields))
    )
    async with AsyncCDPBrowserSession(profile_dir) as session:
        sid, target = await session.attach_page(target_id)
        data = await session.eval_isolated(sid, script)
        if not isinstance(data, dict) or not isinstance(data.get("text"), str) or not data.get("url"):
            raise CDPError("SNAPSHOT_UNAVAILABLE", "页面未返回正文快照和 URL")
        return {"target_id": target["target_id"], **data}


async def _move_cursor(
    session: AsyncCDPBrowserSession,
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
    profile_key = str(session.profile_dir)
    if not humanized:
        await session.call(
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
    await session.send_async(
        "Input.dispatchMouseEvent",
        {"type": "mouseMoved", "x": start_x, "y": start_y, "button": button_name, "buttons": buttons},
        session_id=sid,
    )
    _emit_cursor(profile_key, start_x, start_y, viewport_w, viewport_h, pressed=(buttons != 0))
    last_idx = len(samples) - 1
    for idx, sample in enumerate(samples):
        if sample.dt > 0:
            await asyncio.sleep(sample.dt)
        params = {"type": "mouseMoved", "x": sample.x, "y": sample.y, "button": button_name, "buttons": buttons}
        if idx < last_idx:
            await session.send_async("Input.dispatchMouseEvent", params, session_id=sid)
        else:
            await session.call("Input.dispatchMouseEvent", params, session_id=sid)
        _emit_cursor(profile_key, sample.x, sample.y, viewport_w, viewport_h, pressed=(buttons != 0))
    humanize.update_cursor(profile_key, target_id, end_x, end_y)
    return len(samples) + 1


async def _dispatch_click(
    session: AsyncCDPBrowserSession,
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
    moves = await _move_cursor(
        session,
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
        await session.call(
            "Input.dispatchMouseEvent",
            {"type": "mousePressed", "x": x, "y": y, "button": btn, "buttons": mask, "clickCount": clicks},
            session_id=sid,
        )
        await session.call(
            "Input.dispatchMouseEvent",
            {"type": "mouseReleased", "x": x, "y": y, "button": btn, "buttons": 0, "clickCount": clicks},
            session_id=sid,
        )
        return moves

    timings = humanize.sample_click_timings(speed=speed)
    await asyncio.sleep(timings["pre_press_sec"])
    cur_x, cur_y = x, y
    for idx in range(1, clicks + 1):
        _emit_cursor(session.profile_dir, cur_x, cur_y, viewport_w, viewport_h, pressed=True)
        await session.call(
            "Input.dispatchMouseEvent",
            {"type": "mousePressed", "x": cur_x, "y": cur_y, "button": btn, "buttons": mask, "clickCount": idx},
            session_id=sid,
        )
        if idx == 1 and (timings["slip_dx"] or timings["slip_dy"]):
            await asyncio.sleep(timings["hold_sec"] * 0.45)
            cur_x = round(cur_x + timings["slip_dx"], 1)
            cur_y = round(cur_y + timings["slip_dy"], 1)
            await session.call(
                "Input.dispatchMouseEvent",
                {"type": "mouseMoved", "x": cur_x, "y": cur_y, "button": btn, "buttons": mask},
                session_id=sid,
            )
            _emit_cursor(session.profile_dir, cur_x, cur_y, viewport_w, viewport_h, pressed=True)
            moves += 1
            await asyncio.sleep(timings["hold_sec"] * 0.55)
        else:
            await asyncio.sleep(timings["hold_sec"])
        await session.call(
            "Input.dispatchMouseEvent",
            {"type": "mouseReleased", "x": cur_x, "y": cur_y, "button": btn, "buttons": 0, "clickCount": idx},
            session_id=sid,
        )
        _emit_cursor(session.profile_dir, cur_x, cur_y, viewport_w, viewport_h, pressed=False)
        if idx < clicks:
            await asyncio.sleep(timings["inter_click_sec"])
    humanize.update_cursor(str(session.profile_dir), target_id, cur_x, cur_y)
    return moves


async def click(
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
    async with AsyncCDPBrowserSession(profile_dir) as session:
        sid, target = await session.attach_page(target_id)
        tw, vw, vh = 36.0, 1280.0, 800.0
        if selector:
            pos = await session.eval_isolated(sid, _locate_selector_js(selector, jitter=humanize_input))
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
        moves = await _dispatch_click(
            session,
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


async def _dispatch_key(
    session: AsyncCDPBrowserSession,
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
        await session.call("Input.dispatchKeyEvent", down_params, session_id=sid)
        if dwell > 0:
            await asyncio.sleep(dwell)
        await session.call(
            "Input.dispatchKeyEvent",
            {"type": "keyUp", "windowsVirtualKeyCode": vk, "key": k_val, "code": code},
            session_id=sid,
        )
    elif len(key) == 1:
        vk = ord(key.upper())
        await session.call(
            "Input.dispatchKeyEvent",
            {"type": "keyDown", "text": key, "unmodifiedText": key, "key": key, "windowsVirtualKeyCode": vk},
            session_id=sid,
        )
        if dwell > 0:
            await asyncio.sleep(dwell)
        await session.call(
            "Input.dispatchKeyEvent",
            {"type": "keyUp", "key": key, "windowsVirtualKeyCode": vk},
            session_id=sid,
        )
    else:
        raise CDPError("UNSUPPORTED_KEY", f"不支持的按键名称：{key}", 422)


async def _trusted_clear_focused(session: AsyncCDPBrowserSession, sid: str, *, humanized: bool = True) -> None:
    await session.call(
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
    await session.call(
        "Input.dispatchKeyEvent",
        {"type": "keyUp", "windowsVirtualKeyCode": 65, "key": "a", "code": "KeyA"},
        session_id=sid,
    )
    if humanized:
        await asyncio.sleep(0.025)
    await _dispatch_key(session, sid, "Backspace", humanized=humanized)


async def _dispatch_typing_plan(session: AsyncCDPBrowserSession, sid: str, value: str, *, speed: float = 1.0) -> int:
    plan = humanize.generate_typing_plan(str(value), speed=speed)
    for step in plan:
        if step.flight_sec > 0:
            await asyncio.sleep(step.flight_sec)
        if step.kind == "key":
            modifiers = 8 if step.shift else 0
            if step.shift:
                await session.call(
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
            await session.call("Input.dispatchKeyEvent", down_params, session_id=sid)
            if step.dwell_sec > 0:
                await asyncio.sleep(step.dwell_sec)
            await session.call(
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
                await session.call(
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
            await session.call("Input.insertText", {"text": step.text}, session_id=sid)
    return len(plan)


async def fill(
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
    async with AsyncCDPBrowserSession(profile_dir) as session:
        sid, target = await session.attach_page(target_id)
        pos = await session.eval_isolated(sid, _locate_selector_js(selector, jitter=humanize_input))
        if pos is None:
            raise CDPError("ELEMENT_NOT_FOUND", f"未找到输入框：{selector}", 404)
        if pos.get("hidden"):
            raise CDPError("ELEMENT_HIDDEN", f"输入框不可见：{selector}", 422)

        find_expr = _find_element_iife(selector)
        keystrokes = 0
        if pos.get("tag") == "select":
            await _move_cursor(
                session,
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
            await session.eval_isolated(sid, sel_js)
        else:
            await _dispatch_click(
                session,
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
                await _trusted_clear_focused(session, sid, humanized=humanize_input)
                still_non_empty = await session.eval_isolated(
                    sid,
                    f"(() => {{ const el = {find_expr}; return Boolean(el && 'value' in el && el.value.length > 0); }})()",
                )
                if still_non_empty:
                    await session.eval_isolated(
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
                    keystrokes = await _dispatch_typing_plan(session, sid, text_str, speed=speed)
                else:
                    if humanize_input:
                        await asyncio.sleep(0.045 / max(0.25, min(float(speed or 1.0), 4.0)))
                    await session.call("Input.insertText", {"text": text_str}, session_id=sid)
                    keystrokes = 1
            await session.eval_isolated(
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
                await asyncio.sleep(0.055 / max(0.25, min(float(speed or 1.0), 4.0)))
            await _dispatch_key(session, sid, "Enter", humanized=humanize_input, speed=speed)
        return {
            "target_id": target["target_id"],
            "filled": True,
            "selector": selector,
            "humanized": humanize_input,
            "keystrokes": keystrokes,
        }


async def move_mouse(
    profile_dir: str | Path,
    x: float,
    y: float,
    *,
    target_id: str = "",
    humanize_input: bool = True,
    speed: float = 1.0,
) -> dict[str, Any]:
    cx, cy = float(x), float(y)
    async with AsyncCDPBrowserSession(profile_dir) as session:
        sid, target = await session.attach_page(target_id)
        vp = (
            await session.eval_isolated(
                sid, "({w: Math.max(1, window.innerWidth || 1280), h: Math.max(1, window.innerHeight || 800)})"
            )
            or {"w": 1280, "h": 800}
        )
        steps = await _move_cursor(
            session,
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


async def hover(
    profile_dir: str | Path,
    selector: str | None = None,
    *,
    x: float | None = None,
    y: float | None = None,
    target_id: str = "",
    humanize_input: bool = True,
    speed: float = 1.0,
) -> dict[str, Any]:
    async with AsyncCDPBrowserSession(profile_dir) as session:
        sid, target = await session.attach_page(target_id)
        tw, vw, vh = 36.0, 1280.0, 800.0
        if selector:
            pos = await session.eval_isolated(sid, _locate_selector_js(selector, jitter=humanize_input))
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
        steps = await _move_cursor(
            session,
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


async def drag(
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
    async with AsyncCDPBrowserSession(profile_dir) as session:
        sid, target = await session.attach_page(target_id)
        vw, vh = 1280.0, 800.0
        if source_selector:
            s_pos = await session.eval_isolated(sid, _locate_selector_js(source_selector, jitter=humanize_input))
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
            t_pos = await session.eval_isolated(
                sid, _locate_selector_js(target_selector, scroll_into_view=False, jitter=humanize_input)
            )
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
        s1 = await _move_cursor(
            session, sid, target["target_id"], sx, sy, humanized=humanize_input, speed=spd, viewport_w=vw, viewport_h=vh
        )
        if humanize_input:
            await asyncio.sleep(0.045 / spd)
        await session.call(
            "Input.dispatchMouseEvent",
            {"type": "mousePressed", "x": sx, "y": sy, "button": "left", "buttons": 1, "clickCount": 1},
            session_id=sid,
        )
        if humanize_input:
            await asyncio.sleep(0.075 / spd)
        s2 = await _move_cursor(
            session,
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
            await asyncio.sleep(0.055 / spd)
        await session.call(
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


async def scroll(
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
    async with AsyncCDPBrowserSession(profile_dir) as session:
        sid, target = await session.attach_page(target_id)
        vp = (
            await session.eval_isolated(
                sid,
                "({w: Math.max(1, window.innerWidth || 1280), h: Math.max(1, window.innerHeight || 800)})",
            )
            or {"w": 1280, "h": 800}
        )
        vw, vh = float(vp["w"]), float(vp["h"])

        if selector:
            pos = await session.eval_isolated(sid, _locate_selector_js(selector, jitter=humanize_input))
            if pos is None:
                raise CDPError("ELEMENT_NOT_FOUND", f"未找到滚动容器：{selector}", 404)
            if pos.get("hidden"):
                raise CDPError("ELEMENT_HIDDEN", f"滚动容器不可见：{selector}", 422)
            cx, cy = float(pos["x"]), float(pos["y"])
            await _move_cursor(
                session, sid, target["target_id"], cx, cy, humanized=humanize_input, speed=speed, viewport_w=vw, viewport_h=vh
            )
        elif x is not None and y is not None:
            cx, cy = float(x), float(y)
            await _move_cursor(
                session, sid, target["target_id"], cx, cy, humanized=humanize_input, speed=speed, viewport_w=vw, viewport_h=vh
            )
        else:
            cx, cy = humanize.get_or_seed_cursor(str(session.profile_dir), target["target_id"], vw, vh)
            if not (8.0 <= cx <= vw - 8.0 and 8.0 <= cy <= vh - 8.0):
                cx, cy = vw / 2.0, vh / 2.0

        before = (
            await session.eval_isolated(
                sid, "({x: Math.round(window.scrollX), y: Math.round(window.scrollY)})"
            )
            or {"x": 0, "y": 0}
        )

        if humanize_input:
            wheel_steps = humanize.generate_wheel_steps(dx, dy, speed=speed)
            last_w = len(wheel_steps) - 1
            for idx, (s_dx, s_dy, s_dt) in enumerate(wheel_steps):
                params = {"type": "mouseWheel", "x": cx, "y": cy, "deltaX": s_dx, "deltaY": s_dy}
                if idx < last_w:
                    await session.send_async("Input.dispatchMouseEvent", params, session_id=sid)
                    await asyncio.sleep(s_dt)
                else:
                    await session.call("Input.dispatchMouseEvent", params, session_id=sid)
            ticks = len(wheel_steps)
        else:
            await session.call(
                "Input.dispatchMouseEvent",
                {"type": "mouseWheel", "x": cx, "y": cy, "deltaX": dx, "deltaY": dy},
                session_id=sid,
            )
            ticks = 1

        after = before
        deadline = time.monotonic() + 0.22
        while time.monotonic() < deadline:
            await asyncio.sleep(0.035)
            after = (
                await session.eval_isolated(
                    sid, "({x: Math.round(window.scrollX), y: Math.round(window.scrollY)})"
                )
                or after
            )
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


async def wait_for(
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
    async with AsyncCDPBrowserSession(profile_dir, timeout=max(wait_sec + 5.0, 15.0)) as session:
        sid, target = await session.attach_page(target_id)
        while True:
            try:
                res = await session.eval_isolated(sid, check_script)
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
            await asyncio.sleep(0.08)


async def navigate_history(
    profile_dir: str | Path,
    action: str = "back",
    *,
    target_id: str = "",
    timeout: float = 15.0,
) -> dict[str, Any]:
    act = (action or "").strip().lower()
    if act not in ("back", "forward", "reload"):
        raise CDPError("INVALID_HISTORY_ACTION", "action 须为 back、forward 或 reload", 422)
    async with AsyncCDPBrowserSession(profile_dir, timeout=timeout) as session:
        sid, target = await session.attach_page(target_id)
        navigated = True
        if act == "reload":
            await session.call("Page.reload", {"ignoreCache": False}, session_id=sid)
        else:
            hist = await session.call("Page.getNavigationHistory", session_id=sid)
            idx = int(hist.get("currentIndex", 0))
            entries = hist.get("entries") or []
            next_idx = idx - 1 if act == "back" else idx + 1
            if 0 <= next_idx < len(entries):
                await session.call(
                    "Page.navigateToHistoryEntry",
                    {"entryId": entries[next_idx]["id"]},
                    session_id=sid,
                )
            else:
                navigated = False

        if navigated:
            deadline = time.monotonic() + min(timeout, 8.0)
            while time.monotonic() < deadline:
                await asyncio.sleep(0.06)
                try:
                    info = await session.eval_isolated(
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
        info = (
            await session.eval_isolated(
                sid,
                "({url: location.href, title: document.title || '', state: document.readyState})",
            )
            or {}
        )
        return {
            "target_id": target["target_id"],
            "action": act,
            "navigated": navigated,
            "url": info.get("url", ""),
            "title": info.get("title", ""),
            "ready_state": info.get("state", ""),
        }


async def press_key(
    profile_dir: str | Path,
    key: str,
    *,
    target_id: str = "",
    humanize_input: bool = True,
    speed: float = 1.0,
) -> dict[str, Any]:
    async with AsyncCDPBrowserSession(profile_dir) as session:
        sid, target = await session.attach_page(target_id)
        await _dispatch_key(session, sid, key, humanized=humanize_input, speed=speed)
        return {"target_id": target["target_id"], "pressed": key, "humanized": humanize_input}


async def evaluate(
    profile_dir: str | Path,
    expression: str,
    *,
    target_id: str = "",
    isolated: bool = False,
    await_promise: bool = True,
) -> dict[str, Any]:
    if not isinstance(expression, str) or not expression.strip():
        raise CDPError("EMPTY_EXPRESSION", "JS 表达式不能为空", 422)
    async with AsyncCDPBrowserSession(profile_dir) as session:
        sid, target = await session.attach_page(target_id)
        result = (
            await session.eval_isolated(sid, expression, await_promise=await_promise)
            if isolated
            else await session.eval_main(sid, expression, await_promise=await_promise)
        )
        return {"target_id": target["target_id"], "result": result}


async def set_file_input(
    profile_dir: str | Path,
    files: list[str | Path],
    *,
    selector: str = "input[type='file']",
    target_id: str = "",
) -> dict[str, Any]:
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
    async with AsyncCDPBrowserSession(profile_dir) as sess:
        sid, target = await sess.attach_page(target_id)
        doc = await sess.call("DOM.getDocument", {"depth": -1, "pierce": True}, session_id=sid)
        root = doc.get("root") or {}
        root_id = int(root.get("nodeId") or 0)

        chosen_node_id: int | None = None
        chosen_backend_id: int | None = None

        if root_id and sel != "input[type='file']":
            try:
                q = await sess.call("DOM.querySelector", {"nodeId": root_id, "selector": sel}, session_id=sid)
                nid = int(q.get("nodeId") or 0)
                if nid > 0:
                    chosen_node_id = nid
            except Exception:
                chosen_node_id = None

        if chosen_node_id is None:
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
                q = await sess.call(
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
        await sess.call("DOM.setFileInputFiles", params, session_id=sid)
        return {
            "target_id": target["target_id"],
            "uploaded_count": len(clean_paths),
            "files": [Path(p).name for p in clean_paths],
        }


async def screenshot(
    profile_dir: str | Path,
    *,
    target_id: str = "",
    full_page: bool = False,
    image_format: str = "png",
    timeout: float = 5.0,
) -> dict[str, Any]:
    fmt = "jpeg" if image_format == "jpeg" else "png"
    async with AsyncCDPBrowserSession(profile_dir, timeout=max(0.5, float(timeout))) as session:
        sid, target = await session.attach_page(target_id)
        try:
            win = await session.call("Browser.getWindowForTarget", {"targetId": target["target_id"]})
            if (win.get("bounds") or {}).get("windowState") == "minimized":
                await session.call(
                    "Browser.setWindowBounds",
                    {"windowId": win["windowId"], "bounds": {"windowState": "normal"}},
                )
                await asyncio.sleep(0.05)
        except Exception:
            pass
        try:
            await session.call("Emulation.setFocusEmulationEnabled", {"enabled": True}, session_id=sid)
            await asyncio.sleep(0.03)
        except Exception:
            pass
        params: dict[str, Any] = {"format": fmt}
        if full_page:
            metrics = await session.call("Page.getLayoutMetrics", session_id=sid)
            size = metrics.get("cssContentSize") or metrics.get("contentSize") or {}
            width = max(1, min(int(size.get("width") or 1280), 8192))
            height = max(1, min(int(size.get("height") or 800), 16384))
            params["clip"] = {"x": 0, "y": 0, "width": width, "height": height, "scale": 1}
            params["captureBeyondViewport"] = True
        captured = await session.call("Page.captureScreenshot", params, session_id=sid)
        return {
            "target_id": target["target_id"],
            "format": fmt,
            "mime_type": f"image/{fmt}",
            "data_base64": captured["data"],
        }


async def capture_network_json(
    profile_dir: str | Path,
    url: str,
    url_patterns: list[str] | tuple[str, ...],
    *,
    target_id: str = "",
    timeout: float = 8.0,
    min_captures: int = 1,
    max_captures: int = 6,
    settle_seconds: float = 0.35,
) -> dict[str, Any]:
    """Non-blocking asyncio passive Network JSON response capture (zero Runtime.enable)."""
    clean_url = (url or "").strip()
    if not clean_url:
        raise CDPError("INVALID_URL", "导航地址不能为空", 422)
    pats = [str(p).strip() for p in (url_patterns or []) if str(p).strip()]
    if not pats:
        raise CDPError("INVALID_PATTERNS", "url_patterns 不能为空", 422)

    wait_sec = max(1.0, min(float(timeout), 30.0))
    min_c = max(1, int(min_captures))
    max_c = max(min_c, min(int(max_captures), 20))
    settle = max(0.0, min(float(settle_seconds), 2.0))

    async with AsyncCDPBrowserSession(profile_dir, timeout=max(wait_sec + 4.0, 10.0)) as session:
        sid, target = await session.attach_page(target_id)
        assert session._ws is not None
        pending_events: list[dict[str, Any]] = []

        async def _call_preserving_events(method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
            call_id = await session.send_async(method, params, session_id=sid)
            while True:
                incoming = await session._ws.recv_json()
                if incoming.get("id") == call_id:
                    if "error" in incoming:
                        err = incoming["error"] or {}
                        raise CDPError("CDP_COMMAND_ERROR", f"{method} 调用失败：{err.get('message', err)}", 422)
                    return incoming.get("result") or {}
                if "method" in incoming:
                    pending_events.append(incoming)

        await _call_preserving_events(
            "Network.enable",
            {"maxTotalBufferSize": 10_000_000, "maxResourceBufferSize": 5_000_000},
        )
        tracked: dict[str, dict[str, Any]] = {}
        captured: list[dict[str, Any]] = []
        started = time.monotonic()
        deadline = started + wait_sec
        first_hit_at: float | None = None

        try:
            nav = await _call_preserving_events("Page.navigate", {"url": clean_url})
            if nav.get("errorText"):
                raise CDPError("NAVIGATION_FAILED", f"页面加载失败：{nav['errorText']}", 502)

            while time.monotonic() < deadline and len(captured) < max_c:
                if first_hit_at is not None and len(captured) >= min_c and (time.monotonic() - first_hit_at) >= settle:
                    break
                if pending_events:
                    ev = pending_events.pop(0)
                else:
                    rem = max(0.05, min(0.25, deadline - time.monotonic()))
                    try:
                        ev = await asyncio.wait_for(session._ws.recv_json(), timeout=rem)
                    except asyncio.TimeoutError:
                        continue
                    except CDPError:
                        break

                if ev.get("sessionId") and ev.get("sessionId") != sid:
                    continue
                method = ev.get("method")
                params = ev.get("params") or {}
                if method == "Network.responseReceived":
                    resp = params.get("response") or {}
                    r_url = str(resp.get("url") or "")
                    status = int(resp.get("status") or 0)
                    req_id = str(params.get("requestId") or "")
                    if req_id and 200 <= status < 300 and sync_cdp._match_url_patterns(r_url, pats):
                        tracked[req_id] = {
                            "url": r_url,
                            "status": status,
                            "mime_type": str(resp.get("mimeType") or ""),
                        }
                elif method == "Network.loadingFinished":
                    req_id = str(params.get("requestId") or "")
                    meta = tracked.pop(req_id, None)
                    if not meta:
                        continue
                    try:
                        body_res = await _call_preserving_events("Network.getResponseBody", {"requestId": req_id})
                    except CDPError:
                        continue
                    raw_body = body_res.get("body") or ""
                    if body_res.get("base64Encoded"):
                        try:
                            raw_body = base64.b64decode(raw_body).decode("utf-8", errors="replace")
                        except Exception:
                            continue
                    try:
                        parsed = json.loads(raw_body)
                    except (ValueError, TypeError):
                        continue
                    captured.append({**meta, "data": parsed})
                    if first_hit_at is None:
                        first_hit_at = time.monotonic()
        finally:
            try:
                await asyncio.wait_for(_call_preserving_events("Network.disable"), timeout=2.0)
            except Exception:
                pass

        return {
            "target_id": target["target_id"],
            "url": clean_url,
            "elapsed_ms": int((time.monotonic() - started) * 1000),
            "captured_count": len(captured),
            "captures": captured,
        }


# Preserve original sync function identities so FastAPI routes can detect unit-test monkeypatches.
_SYNC_ORIGINALS: dict[str, Any] = {
    name: getattr(sync_cdp, name)
    for name in (
        "list_pages",
        "new_page",
        "close_page",
        "navigate",
        "snapshot",
        "click",
        "fill",
        "set_file_input",
        "press_key",
        "evaluate",
        "screenshot",
        "move_mouse",
        "hover",
        "drag",
        "scroll",
        "wait_for",
        "navigate_history",
        "capture_network_json",
    )
}

_ASYNC_HANDLERS: dict[str, Any] = {
    "list_pages": list_pages,
    "new_page": new_page,
    "close_page": close_page,
    "navigate": navigate,
    "snapshot": snapshot,
    "click": click,
    "fill": fill,
    "set_file_input": set_file_input,
    "press_key": press_key,
    "evaluate": evaluate,
    "screenshot": screenshot,
    "move_mouse": move_mouse,
    "hover": hover,
    "drag": drag,
    "scroll": scroll,
    "wait_for": wait_for,
    "navigate_history": navigate_history,
    "capture_network_json": capture_network_json,
}


async def dispatch(name: str, *args: Any, **kwargs: Any) -> Any:
    """Run the pure-asyncio CDP handler unless ``cdp.<name>`` was monkeypatched by a test."""
    current_sync = getattr(sync_cdp, name)
    if current_sync is not _SYNC_ORIGINALS[name]:
        res = current_sync(*args, **kwargs)
        if asyncio.iscoroutine(res):
            return await res
        return res
    return await _ASYNC_HANDLERS[name](*args, **kwargs)

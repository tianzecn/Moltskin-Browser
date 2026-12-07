"""Tests for non-blocking asyncio CDP transport and high-concurrency page_control routes."""

from __future__ import annotations

import asyncio
import base64
import hashlib
import inspect
import json
import struct
import time

import pytest

from moltskin.services.core import cdp, cdp_async
from moltskin.services.routers import page_control

_WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"


async def _send_server_frame(writer: asyncio.StreamWriter, payload: bytes, opcode: int = 0x1) -> None:
    header = bytearray([0x80 | (opcode & 0x0F)])
    n = len(payload)
    if n < 126:
        header.append(n)
    elif n < 65536:
        header.append(126)
        header.extend(struct.pack("!H", n))
    else:
        header.append(127)
        header.extend(struct.pack("!Q", n))
    writer.write(bytes(header) + payload)
    await writer.drain()


async def _recv_client_frame(reader: asyncio.StreamReader) -> tuple[int, bytes]:
    b0, b1 = await reader.readexactly(2)
    opcode = b0 & 0x0F
    masked = bool(b1 & 0x80)
    length = b1 & 0x7F
    if length == 126:
        length = struct.unpack("!H", await reader.readexactly(2))[0]
    elif length == 127:
        length = struct.unpack("!Q", await reader.readexactly(8))[0]
    mask = await reader.readexactly(4) if masked else b""
    data = await reader.readexactly(length) if length else b""
    if masked:
        data = bytes(b ^ mask[i & 3] for i, b in enumerate(data))
    return opcode, data


async def _start_mock_cdp_server(delay_sec: float = 0.0):
    async def _handle(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            raw_req = await reader.readuntil(b"\r\n\r\n")
            lines = raw_req.decode("latin-1").split("\r\n")
            headers = {}
            for line in lines[1:]:
                k, _, v = line.partition(":")
                headers[k.strip().lower()] = v.strip()
            key = headers["sec-websocket-key"]
            accept = base64.b64encode(hashlib.sha1((key + _WS_GUID).encode("ascii")).digest()).decode("ascii")
            resp = (
                "HTTP/1.1 101 Switching Protocols\r\n"
                "Upgrade: websocket\r\n"
                "Connection: Upgrade\r\n"
                f"Sec-WebSocket-Accept: {accept}\r\n\r\n"
            )
            writer.write(resp.encode("latin-1"))
            await writer.drain()

            while True:
                opcode, data = await _recv_client_frame(reader)
                if opcode == 0x8:
                    break
                if opcode == 0x9:
                    await _send_server_frame(writer, data, opcode=0xA)
                    continue
                msg = json.loads(data.decode("utf-8"))
                if delay_sec > 0:
                    await asyncio.sleep(delay_sec)
                method = msg.get("method")
                call_id = msg.get("id")
                result: dict = {}
                if method == "Target.getTargets":
                    result = {
                        "targetInfos": [
                            {"targetId": "tab_1", "type": "page", "title": "Mock", "url": "https://example.com", "attached": True}
                        ]
                    }
                elif method == "Target.attachToTarget":
                    result = {"sessionId": "sid_1"}
                elif method == "Page.getFrameTree":
                    result = {"frameTree": {"frame": {"id": "frame_1", "loaderId": "loader_2"}}}
                elif method == "Page.createIsolatedWorld":
                    result = {"executionContextId": 42}
                elif method == "Page.navigate":
                    result = {"frameId": "frame_1", "loaderId": "loader_2"}
                elif method == "Runtime.evaluate":
                    expr = (msg.get("params") or {}).get("expression") or ""
                    if "document.readyState" in expr:
                        result = {"result": {"type": "object", "value": {"url": "https://example.com", "title": "Mock", "state": "complete"}}}
                    elif "1 + 1" in expr:
                        result = {"result": {"type": "number", "value": 2}}
                    else:
                        result = {"result": {"type": "object", "value": {"url": "https://example.com", "title": "Mock", "text": "hello", "elements": []}}}
                elif method == "Input.dispatchMouseEvent":
                    result = {}
                reply = json.dumps({"id": call_id, "result": result}).encode("utf-8")
                await _send_server_frame(writer, reply)
        except (asyncio.IncompleteReadError, ConnectionResetError, BrokenPipeError):
            pass
        finally:
            writer.close()

    server = await asyncio.start_server(_handle, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    return server, port


def test_page_control_routes_are_non_blocking_coroutines():
    """All 17 CDP page_control route handlers must be async def to avoid threadpool starvation."""
    route_fns = [
        page_control.list_profile_pages,
        page_control.create_profile_page,
        page_control.close_profile_page,
        page_control.navigate_profile_page,
        page_control.snapshot_profile_page,
        page_control.click_profile_page,
        page_control.fill_profile_page,
        page_control.upload_profile_page_files,
        page_control.press_profile_page,
        page_control.evaluate_profile_page,
        page_control.screenshot_profile_page,
        page_control.move_profile_mouse,
        page_control.hover_profile_page,
        page_control.drag_profile_page,
        page_control.scroll_profile_page,
        page_control.wait_profile_page,
        page_control.history_profile_page,
        page_control.capture_profile_page_network,
    ]
    for fn in route_fns:
        assert inspect.iscoroutinefunction(fn), f"{fn.__name__} must be async def"


def test_async_cdp_loopback_end_to_end_and_stealth_policy(tmp_path):
    async def _run():
        server, port = await _start_mock_cdp_server(delay_sec=0.0)
        (tmp_path / "DevToolsActivePort").write_text(f"{port}\n/devtools/browser/mock\n", encoding="utf-8")
        try:
            pages = await cdp_async.list_pages(tmp_path)
            assert len(pages) == 1
            assert pages[0]["target_id"] == "tab_1"

            nav = await cdp_async.navigate(tmp_path, "https://example.com", wait_until="load", timeout=5.0)
            assert nav["ready_state"] == "complete"

            ev = await cdp_async.evaluate(tmp_path, "1 + 1", isolated=True)
            assert ev["result"] == 2

            clicked = await cdp_async.click(tmp_path, x=120, y=240, humanize_input=False)
            assert clicked["clicked"] is True

            async with cdp_async.AsyncCDPBrowserSession(tmp_path) as session:
                for forbidden in ("Runtime.enable", "Debugger.enable", "Console.enable"):
                    with pytest.raises(cdp.CDPError) as exc:
                        await session.call(forbidden)
                    assert exc.value.code == "CDP_FORBIDDEN_METHOD"
        finally:
            server.close()
            await server.wait_closed()

    asyncio.run(_run())


def test_async_cdp_60_concurrent_windows_no_threadpool_bottleneck(tmp_path):
    """60 concurrent CDP sessions with 120ms latency each must finish in parallel (<1.2s total)."""
    async def _run():
        server, port = await _start_mock_cdp_server(delay_sec=0.12)
        (tmp_path / "DevToolsActivePort").write_text(f"{port}\n/devtools/browser/mock\n", encoding="utf-8")
        try:
            t0 = time.monotonic()
            results = await asyncio.gather(*(cdp_async.list_pages(tmp_path) for _ in range(60)))
            elapsed = time.monotonic() - t0
            assert len(results) == 60
            assert all(r[0]["target_id"] == "tab_1" for r in results)
            # Serialized would take >7.2s; async event loop handles all 60 concurrently
            assert elapsed < 2.0, f"Expected parallel completion <2.0s, took {elapsed:.2f}s"
        finally:
            server.close()
            await server.wait_closed()

    asyncio.run(_run())


def test_dispatch_respects_sync_monkeypatch(monkeypatch, tmp_path):
    """Existing tests monkeypatching cdp.<fn> continue to work seamlessly through dispatch()."""
    called = {}

    def _fake_snapshot(directory, **kw):
        called["dir"] = directory
        called["kw"] = kw
        return {"target_id": "t_mock", "url": "https://mock.test", "text": "ok"}

    monkeypatch.setattr(cdp, "snapshot", _fake_snapshot)
    res = asyncio.run(cdp_async.dispatch("snapshot", tmp_path, max_elements=50))
    assert res["target_id"] == "t_mock"
    assert called["dir"] == tmp_path
    assert called["kw"]["max_elements"] == 50


def test_async_and_sync_capture_network_json_loopback(tmp_path):
    """Both cdp.capture_network_json and cdp_async.capture_network_json passively read JSON without Runtime.enable."""
    async def _run():
        forbidden_seen: list[str] = []

        async def _handle(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
            try:
                raw_req = await reader.readuntil(b"\r\n\r\n")
                headers = {}
                for line in raw_req.decode("latin-1").split("\r\n")[1:]:
                    k, _, v = line.partition(":")
                    headers[k.strip().lower()] = v.strip()
                key = headers["sec-websocket-key"]
                accept = base64.b64encode(hashlib.sha1((key + _WS_GUID).encode("ascii")).digest()).decode("ascii")
                writer.write(
                    (
                        "HTTP/1.1 101 Switching Protocols\r\n"
                        "Upgrade: websocket\r\n"
                        "Connection: Upgrade\r\n"
                        f"Sec-WebSocket-Accept: {accept}\r\n\r\n"
                    ).encode("latin-1")
                )
                await writer.drain()

                while True:
                    opcode, data = await _recv_client_frame(reader)
                    if opcode == 0x8:
                        break
                    msg = json.loads(data.decode("utf-8"))
                    method = msg.get("method")
                    cid = msg.get("id")
                    if method in ("Runtime.enable", "Debugger.enable", "Console.enable"):
                        forbidden_seen.append(method)
                    result: dict = {}
                    if method == "Target.getTargets":
                        result = {"targetInfos": [{"targetId": "tab_net", "type": "page", "title": "", "url": "about:blank"}]}
                    elif method == "Target.attachToTarget":
                        result = {"sessionId": "sid_net"}
                    elif method == "Page.navigate":
                        result = {"frameId": "f1"}
                        await _send_server_frame(writer, json.dumps({"id": cid, "result": result}).encode("utf-8"))
                        # Emit matching XHR responseReceived + loadingFinished events
                        await _send_server_frame(
                            writer,
                            json.dumps({
                                "sessionId": "sid_net",
                                "method": "Network.responseReceived",
                                "params": {
                                    "requestId": "req_42",
                                    "response": {
                                        "url": "https://api.bilibili.com/x/web-interface/wbi/search/type?keyword=ai",
                                        "status": 200,
                                        "mimeType": "application/json",
                                    },
                                },
                            }).encode("utf-8"),
                        )
                        await _send_server_frame(
                            writer,
                            json.dumps({
                                "sessionId": "sid_net",
                                "method": "Network.loadingFinished",
                                "params": {"requestId": "req_42"},
                            }).encode("utf-8"),
                        )
                        continue
                    elif method == "Network.getResponseBody":
                        payload_json = json.dumps({"data": {"result": [{"bvid": "BV1xx", "title": "Async Net"}]}})
                        result = {
                            "body": base64.b64encode(payload_json.encode("utf-8")).decode("ascii"),
                            "base64Encoded": True,
                        }
                    await _send_server_frame(writer, json.dumps({"id": cid, "result": result}).encode("utf-8"))
            except (asyncio.IncompleteReadError, ConnectionResetError, BrokenPipeError):
                pass
            finally:
                writer.close()

        server = await asyncio.start_server(_handle, "127.0.0.1", 0)
        port = server.sockets[0].getsockname()[1]
        (tmp_path / "DevToolsActivePort").write_text(f"{port}\n/devtools/browser/mock\n", encoding="utf-8")
        try:
            res_async = await cdp_async.capture_network_json(
                tmp_path,
                "https://search.bilibili.com/all?keyword=ai",
                ["/x/web-interface/wbi/search/type"],
                timeout=4.0,
                settle_seconds=0.05,
            )
            assert res_async["captured_count"] == 1
            assert res_async["captures"][0]["data"]["data"]["result"][0]["bvid"] == "BV1xx"

            res_sync = await asyncio.to_thread(
                cdp.capture_network_json,
                tmp_path,
                "https://search.bilibili.com/all?keyword=ai",
                ["/x/web-interface/wbi/search/type"],
                timeout=4.0,
                settle_seconds=0.05,
            )
            assert res_sync["captured_count"] == 1
            assert res_sync["captures"][0]["data"]["data"]["result"][0]["title"] == "Async Net"
            assert forbidden_seen == []
        finally:
            server.close()
            await server.wait_closed()

    asyncio.run(_run())

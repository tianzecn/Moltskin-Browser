"""Page-level CDP control & live viewport streaming routes."""

from __future__ import annotations

import json
import time
from typing import Any

from fastapi import APIRouter, Body, HTTPException, Request
from fastapi.responses import StreamingResponse

from ..core import cdp, cdp_async, live_view, social_ops

router = APIRouter()


def _running_chromium_dir(profile_id: str):
    from ..core import main as _main

    return _main._running_chromium_dir(profile_id)


def _raise_cdp_error(exc: cdp.CDPError):
    from ..core import main as _main

    _main._raise_cdp_error(exc)


@router.get("/api/v1/profiles/{profile_id}/pages")
async def list_profile_pages(profile_id: str):
    directory = _running_chromium_dir(profile_id)
    try:
        return {"data": {"pages": await cdp_async.dispatch("list_pages", directory)}}
    except cdp.CDPError as exc:
        _raise_cdp_error(exc)


@router.post("/api/v1/profiles/{profile_id}/pages", status_code=201)
async def create_profile_page(profile_id: str, payload: dict[str, Any] | None = None):
    directory = _running_chromium_dir(profile_id)
    url = str((payload or {}).get("url") or "about:blank")
    try:
        return {"data": await cdp_async.dispatch("new_page", directory, url=url)}
    except cdp.CDPError as exc:
        _raise_cdp_error(exc)


@router.delete("/api/v1/profiles/{profile_id}/pages/{target_id}")
async def close_profile_page(profile_id: str, target_id: str):
    directory = _running_chromium_dir(profile_id)
    try:
        return {"data": await cdp_async.dispatch("close_page", directory, target_id)}
    except cdp.CDPError as exc:
        _raise_cdp_error(exc)


@router.post("/api/v1/profiles/{profile_id}/pages/navigate")
async def navigate_profile_page(profile_id: str, payload: dict[str, Any]):
    directory = _running_chromium_dir(profile_id)
    try:
        return {
            "data": await cdp_async.dispatch(
                "navigate",
                directory,
                str(payload.get("url") or ""),
                target_id=str(payload.get("target_id") or ""),
                wait_until=str(payload.get("wait_until") or "load"),
                timeout=float(payload.get("timeout") or 30.0),
            )
        }
    except cdp.CDPError as exc:
        _raise_cdp_error(exc)


@router.post("/api/v1/profiles/{profile_id}/pages/snapshot")
async def snapshot_profile_page(profile_id: str, payload: dict[str, Any] | None = None):
    directory = _running_chromium_dir(profile_id)
    body = payload or {}
    try:
        return {
            "data": await cdp_async.dispatch(
                "snapshot",
                directory,
                target_id=str(body.get("target_id") or ""),
                max_elements=int(body.get("max_elements") or 120),
                include_text=bool(body.get("include_text", True)),
                text_offset=body.get("text_offset", 0),
                requested_fields=body.get("requested_fields"),
            )
        }
    except cdp.CDPError as exc:
        _raise_cdp_error(exc)


@router.post("/api/v1/profiles/{profile_id}/pages/click")
async def click_profile_page(profile_id: str, payload: dict[str, Any]):
    directory = _running_chromium_dir(profile_id)
    selector = payload.get("selector")
    x = payload.get("x")
    y = payload.get("y")
    try:
        return {
            "data": await cdp_async.dispatch(
                "click",
                directory,
                str(selector) if selector is not None else None,
                x=float(x) if x is not None else None,
                y=float(y) if y is not None else None,
                target_id=str(payload.get("target_id") or ""),
                button=str(payload.get("button") or "left"),
                click_count=int(payload.get("click_count") or 1),
                humanize_input=bool(payload.get("humanize", True)),
                speed=float(payload.get("speed") or 1.0),
            )
        }
    except cdp.CDPError as exc:
        _raise_cdp_error(exc)


@router.post("/api/v1/profiles/{profile_id}/pages/fill")
async def fill_profile_page(profile_id: str, payload: dict[str, Any]):
    directory = _running_chromium_dir(profile_id)
    try:
        return {
            "data": await cdp_async.dispatch(
                "fill",
                directory,
                str(payload.get("selector") or ""),
                str(payload.get("value") if payload.get("value") is not None else ""),
                target_id=str(payload.get("target_id") or ""),
                clear=bool(payload.get("clear", True)),
                submit=bool(payload.get("submit", False)),
                humanize_input=bool(payload.get("humanize", True)),
                speed=float(payload.get("speed") or 1.0),
            )
        }
    except cdp.CDPError as exc:
        _raise_cdp_error(exc)


@router.post("/api/v1/profiles/{profile_id}/pages/upload")
async def upload_profile_page_files(profile_id: str, payload: dict[str, Any]):
    directory = _running_chromium_dir(profile_id)
    raw_files = payload.get("files") or payload.get("file_paths") or []
    if isinstance(raw_files, str):
        raw_files = [raw_files]
    resolved_files: list[str] = []
    for item in raw_files:
        s = str(item or "").strip()
        if not s:
            continue
        if s.startswith("/api/v1/social-ops/media/"):
            resolved_files.extend(social_ops.resolve_media_local_paths([s]))
        else:
            resolved_files.append(s)
    try:
        return {
            "data": await cdp_async.dispatch(
                "set_file_input",
                directory,
                resolved_files,
                selector=str(payload.get("selector") or "input[type='file']"),
                target_id=str(payload.get("target_id") or ""),
            )
        }
    except cdp.CDPError as exc:
        _raise_cdp_error(exc)


@router.post("/api/v1/profiles/{profile_id}/pages/press")
async def press_profile_page(profile_id: str, payload: dict[str, Any]):
    directory = _running_chromium_dir(profile_id)
    try:
        return {
            "data": await cdp_async.dispatch(
                "press_key",
                directory,
                str(payload.get("key") or ""),
                target_id=str(payload.get("target_id") or ""),
                humanize_input=bool(payload.get("humanize", True)),
                speed=float(payload.get("speed") or 1.0),
            )
        }
    except cdp.CDPError as exc:
        _raise_cdp_error(exc)


@router.post("/api/v1/profiles/{profile_id}/pages/evaluate")
async def evaluate_profile_page(profile_id: str, payload: dict[str, Any]):
    directory = _running_chromium_dir(profile_id)
    try:
        return {
            "data": await cdp_async.dispatch(
                "evaluate",
                directory,
                str(payload.get("expression") or ""),
                target_id=str(payload.get("target_id") or ""),
                isolated=bool(payload.get("isolated", False)),
                await_promise=bool(payload.get("await_promise", True)),
            )
        }
    except cdp.CDPError as exc:
        _raise_cdp_error(exc)


@router.post("/api/v1/profiles/{profile_id}/pages/screenshot")
async def screenshot_profile_page(profile_id: str, payload: dict[str, Any] | None = None):
    directory = _running_chromium_dir(profile_id)
    body = payload or {}
    try:
        return {
            "data": await cdp_async.dispatch(
                "screenshot",
                directory,
                target_id=str(body.get("target_id") or ""),
                full_page=bool(body.get("full_page", False)),
                image_format=str(body.get("format") or "png"),
            )
        }
    except cdp.CDPError as exc:
        _raise_cdp_error(exc)


@router.post("/api/v1/profiles/{profile_id}/pages/move")
async def move_profile_mouse(profile_id: str, payload: dict[str, Any]):
    directory = _running_chromium_dir(profile_id)
    if payload.get("x") is None or payload.get("y") is None:
        raise HTTPException(422, detail={"code": "MISSING_COORDS", "message": "move 需要提供 x 和 y 坐标"})
    try:
        return {
            "data": await cdp_async.dispatch(
                "move_mouse",
                directory,
                float(payload["x"]),
                float(payload["y"]),
                target_id=str(payload.get("target_id") or ""),
                humanize_input=bool(payload.get("humanize", True)),
                speed=float(payload.get("speed") or 1.0),
            )
        }
    except cdp.CDPError as exc:
        _raise_cdp_error(exc)


@router.post("/api/v1/profiles/{profile_id}/live/session")
def create_profile_live_ws_session(profile_id: str, payload: dict[str, Any] | None = Body(default=None)):
    directory = _running_chromium_dir(profile_id)
    body = payload or {}
    target_id = str(body.get("target_id") or "")
    stage_width = int(body.get("width") or 0)
    stage_height = int(body.get("height") or 0)
    passive = bool(body.get("passive", False))
    try:
        data = live_view.live_manager.create_ws_session(
            profile_id,
            directory,
            target_id=target_id,
            stage_width=stage_width,
            stage_height=stage_height,
            passive=passive,
        )
        return {"data": data}
    except cdp.CDPError as exc:
        _raise_cdp_error(exc)


@router.get("/api/v1/profiles/{profile_id}/live/stream")
def stream_profile_live_view(profile_id: str, request: Request, target_id: str = ""):
    directory = _running_chromium_dir(profile_id)
    try:
        relay = live_view.live_manager.get_or_create(profile_id, directory, target_id=target_id)
    except cdp.CDPError as exc:
        _raise_cdp_error(exc)

    def _event_stream():
        last_seq = 0
        last_meta_push = 0.0
        try:
            init_state = relay.snapshot_state()
            yield f"event: meta\ndata: {json.dumps(init_state, ensure_ascii=False)}\n\n"
            while relay.is_alive:
                frame = relay.wait_frame(last_seq, timeout=0.6)
                if frame is not None:
                    last_seq = frame["seq"]
                    yield f"event: frame\ndata: {json.dumps(frame, ensure_ascii=False)}\n\n"
                now = time.monotonic()
                if now - last_meta_push >= 2.0:
                    last_meta_push = now
                    try:
                        state = relay.snapshot_state()
                        yield f"event: meta\ndata: {json.dumps(state, ensure_ascii=False)}\n\n"
                    except cdp.CDPError:
                        break
        except GeneratorExit:
            pass
        finally:
            if not relay.is_alive:
                live_view.live_manager.stop(profile_id)

    return StreamingResponse(
        _event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/api/v1/profiles/{profile_id}/live/input")
def relay_profile_live_input(profile_id: str, payload: dict[str, Any]):
    directory = _running_chromium_dir(profile_id)
    try:
        relay = live_view.live_manager.get_or_create(
            profile_id,
            directory,
            target_id=str(payload.get("target_id") or ""),
        )
        events = payload.get("events")
        if not isinstance(events, list):
            events = [payload]
        sent = relay.dispatch_events(events)
        return {"data": {"sent": sent, "target_id": relay.target_id}}
    except cdp.CDPError as exc:
        _raise_cdp_error(exc)


@router.post("/api/v1/profiles/{profile_id}/live/control")
def control_profile_live_view(profile_id: str, payload: dict[str, Any]):
    directory = _running_chromium_dir(profile_id)
    action = str(payload.get("action") or "").strip()
    if not action:
        raise HTTPException(422, detail={"code": "MISSING_ACTION", "message": "缺少控制动作"})
    try:
        relay = live_view.live_manager.get_or_create(
            profile_id,
            directory,
            target_id=str(payload.get("target_id") or ""),
        )
        state = relay.control(action, payload)
        return {"data": state}
    except cdp.CDPError as exc:
        _raise_cdp_error(exc)


@router.delete("/api/v1/profiles/{profile_id}/live")
def stop_profile_live_view(profile_id: str, force: bool = False):
    if force:
        live_view.live_manager.stop(profile_id)
    else:
        live_view.live_manager.stop_if_idle(profile_id)
    return {"data": {"stopped": True}}


@router.post("/api/v1/profiles/{profile_id}/pages/hover")
async def hover_profile_page(profile_id: str, payload: dict[str, Any]):
    directory = _running_chromium_dir(profile_id)
    selector = payload.get("selector")
    x = payload.get("x")
    y = payload.get("y")
    try:
        return {
            "data": await cdp_async.dispatch(
                "hover",
                directory,
                str(selector) if selector is not None else None,
                x=float(x) if x is not None else None,
                y=float(y) if y is not None else None,
                target_id=str(payload.get("target_id") or ""),
                humanize_input=bool(payload.get("humanize", True)),
                speed=float(payload.get("speed") or 1.0),
            )
        }
    except cdp.CDPError as exc:
        _raise_cdp_error(exc)


@router.post("/api/v1/profiles/{profile_id}/pages/drag")
async def drag_profile_page(profile_id: str, payload: dict[str, Any]):
    directory = _running_chromium_dir(profile_id)
    src_sel = payload.get("source_selector")
    tgt_sel = payload.get("target_selector")
    sx, sy = payload.get("source_x"), payload.get("source_y")
    tx, ty = payload.get("target_x"), payload.get("target_y")
    try:
        return {
            "data": await cdp_async.dispatch(
                "drag",
                directory,
                source_selector=str(src_sel) if src_sel else None,
                target_selector=str(tgt_sel) if tgt_sel else None,
                source_x=float(sx) if sx is not None else None,
                source_y=float(sy) if sy is not None else None,
                target_x=float(tx) if tx is not None else None,
                target_y=float(ty) if ty is not None else None,
                target_id=str(payload.get("target_id") or ""),
                humanize_input=bool(payload.get("humanize", True)),
                speed=float(payload.get("speed") or 1.0),
            )
        }
    except cdp.CDPError as exc:
        _raise_cdp_error(exc)


@router.post("/api/v1/profiles/{profile_id}/pages/scroll")
async def scroll_profile_page(profile_id: str, payload: dict[str, Any] | None = None):
    directory = _running_chromium_dir(profile_id)
    body = payload or {}
    selector = body.get("selector")
    x = body.get("x")
    y = body.get("y")
    try:
        return {
            "data": await cdp_async.dispatch(
                "scroll",
                directory,
                delta_x=float(body.get("delta_x", 0.0)),
                delta_y=float(body.get("delta_y", 600.0)),
                selector=str(selector) if selector else None,
                x=float(x) if x is not None else None,
                y=float(y) if y is not None else None,
                target_id=str(body.get("target_id") or ""),
                humanize_input=bool(body.get("humanize", True)),
                speed=float(body.get("speed") or 1.0),
            )
        }
    except cdp.CDPError as exc:
        _raise_cdp_error(exc)


@router.post("/api/v1/profiles/{profile_id}/pages/wait")
async def wait_profile_page(profile_id: str, payload: dict[str, Any]):
    directory = _running_chromium_dir(profile_id)
    try:
        return {
            "data": await cdp_async.dispatch(
                "wait_for",
                directory,
                selector=str(payload.get("selector") or ""),
                text=str(payload.get("text") or ""),
                url_contains=str(payload.get("url_contains") or ""),
                state=str(payload.get("state") or "visible"),
                timeout=float(payload.get("timeout") or 15.0),
                target_id=str(payload.get("target_id") or ""),
            )
        }
    except cdp.CDPError as exc:
        _raise_cdp_error(exc)


@router.post("/api/v1/profiles/{profile_id}/pages/history")
async def history_profile_page(profile_id: str, payload: dict[str, Any]):
    directory = _running_chromium_dir(profile_id)
    try:
        return {
            "data": await cdp_async.dispatch(
                "navigate_history",
                directory,
                str(payload.get("action") or "back"),
                target_id=str(payload.get("target_id") or ""),
                timeout=float(payload.get("timeout") or 15.0),
            )
        }
    except cdp.CDPError as exc:
        _raise_cdp_error(exc)


@router.post("/api/v1/profiles/{profile_id}/pages/capture-network")
async def capture_profile_page_network(profile_id: str, payload: dict[str, Any]):
    directory = _running_chromium_dir(profile_id)
    raw_pats = payload.get("url_patterns") or []
    if isinstance(raw_pats, str):
        raw_pats = [raw_pats]
    try:
        return {
            "data": await cdp_async.dispatch(
                "capture_network_json",
                directory,
                str(payload.get("url") or ""),
                [str(p) for p in raw_pats if str(p).strip()],
                target_id=str(payload.get("target_id") or ""),
                timeout=float(payload.get("timeout") or 8.0),
                min_captures=int(payload.get("min_captures") or 1),
                max_captures=int(payload.get("max_captures") or 6),
                settle_seconds=float(payload.get("settle_seconds") if payload.get("settle_seconds") is not None else 0.35),
            )
        }
    except cdp.CDPError as exc:
        _raise_cdp_error(exc)

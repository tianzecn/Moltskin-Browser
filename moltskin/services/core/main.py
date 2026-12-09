"""Moltskin 本地服务（纯自研 Moltskin Chromium 单内核）。

启动：
    .venv/bin/uvicorn moltskin.services.core.main:app --host 127.0.0.1 --port 8765
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, asynccontextmanager
from datetime import datetime, timedelta, timezone
from html import escape
import hmac
import json
import math
import os
from pathlib import Path
import re
import shutil
import sqlite3
import subprocess
from threading import Event, Thread
from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi import Body, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from pydantic import AfterValidator, BaseModel, Field

from chromium import native as chromium_native
from moltskin import __version__
from platforms import current as host_platform

from . import (
    cdp,
    chromium_presets,
    cloud_autosync,
    config,
    cookies as cookie_store,
    db,
    ecommerce_ops,
    geoip,
    launcher,
    live_view,
    memory_governor,
    observation,
    platform_preview,
    proxy_checker,
    recycle,
    scheduler,
    selftest,
    social_accounts,
    state_sync,
    team_access,
    updater,
    vault as secret_vault,
    web_templates,
    workbench_location,
    workspace_defaults,
)
from .proxy_settings import chromium_proxy_server
from .secret_store import encrypt
from .security import (
    get_token,
    is_allowed_host,
    is_allowed_origin,
    verify_token_constant_time,
    workbench_signature,
)

# ---------------------------------------------------------------------------
# 模型
# ---------------------------------------------------------------------------

Engine = Literal["chromium"]
FontPolicy = Literal["standard", "restricted"]
AccessPolicy = Literal["standard", "blocked"]
GeolocationPolicy = Literal["standard", "blocked", "auto", "custom"]
WebrtcPolicy = Literal["standard", "proxy", "disabled"]
StartupPage = Literal["default", "dashboard", "blank", "restore", "custom"]
PROFILE_FORMAT_VERSION = 17


class PlatformPreviewSettings(BaseModel):
    preview_platform: config.PreviewPlatform | Literal[""] = ""
    preview_architecture: config.PreviewArchitecture | Literal[""] = ""
    preview_platform_version: str = Field(default="", pattern=r"^(?:[0-9]{1,5}(?:\.[0-9]{1,5}){0,2})?$")


class ChromiumWindowSettings(PlatformPreviewSettings):
    media_capture: AccessPolicy = "standard"
    geolocation: GeolocationPolicy = "standard"
    geolocation_latitude: float | None = None
    geolocation_longitude: float | None = None
    geolocation_accuracy: float = 0.0
    webrtc_policy: WebrtcPolicy = "standard"
    hardware_reporting: Literal["standard", "limited"] = "standard"
    canvas_readback: AccessPolicy = "standard"
    webgl_debug_info: AccessPolicy = "standard"
    chromium_user_agent: Annotated[str, AfterValidator(config.validate_chromium_user_agent)] = ""
    chromium_version: str = Field(default="", pattern=rf"^(?:{chromium_native.VERSION_PATTERN})?$")
    chromium_js_heap_mb: int = Field(default=0, strict=True)
    chromium_mute_audio: bool = Field(default=False, strict=True)
    chromium_renderer_limit: int = Field(default=0, strict=True)
    chromium_hardware_concurrency: int = Field(default=0, strict=True)
    chromium_device_memory: int = Field(default=0, strict=True)
    browser_language: str = ""
    browser_timezone: str = ""
    browser_window_size: str = ""
    chromium_screen: str = ""
    chromium_platform: str = ""
    chromium_webgl: str = ""
    chromium_canvas_noise: bool = Field(default=False, strict=True)
    chromium_audio_noise: bool = Field(default=False, strict=True)


class ProfileCreate(ChromiumWindowSettings):
    engine: Engine = "chromium"
    local_fonts: FontPolicy = "standard"
    startup_page: StartupPage = "default"
    startup_urls: Annotated[list[str], AfterValidator(config.validate_startup_urls)] = Field(default_factory=list)
    block_images: bool = False
    social_platform: str = Field(default="", max_length=160)
    social_platforms: list[str] | None = None
    account_username: str = Field(default="", max_length=160)
    account_password: str = Field(default="", max_length=512)
    totp_secret: str = Field(default="", max_length=512)
    platform_credentials: list[dict[str, Any]] | None = None
    name: str = Field(min_length=1, max_length=120)
    group_id: str | None = None
    module: str = Field(default="", max_length=64)
    modules: list[str] | None = None
    proxy_id: str | None = None
    tags: list[str] = Field(default_factory=list)
    remark: str = ""
    os: str = "native"
    headless: bool = False
    fingerprint: dict[str, Any] = Field(default_factory=dict)


class ProfileUpdate(ChromiumWindowSettings):
    engine: Engine | None = None
    local_fonts: FontPolicy | None = None
    startup_page: StartupPage = "default"
    startup_urls: Annotated[list[str], AfterValidator(config.validate_startup_urls)] | None = None
    block_images: bool = False
    social_platform: str | None = Field(default=None, max_length=160)
    social_platforms: list[str] | None = None
    account_username: str | None = Field(default=None, max_length=160)
    account_password: str | None = Field(default=None, max_length=512)
    totp_secret: str | None = Field(default=None, max_length=512)
    platform_credentials: list[dict[str, Any]] | None = None
    name: str | None = None
    group_id: str | None = None
    module: str | None = Field(default=None, max_length=64)
    modules: list[str] | None = None
    proxy_id: str | None = None
    tags: list[str] | None = None
    remark: str | None = None
    os: str | None = None
    headless: bool | None = None
    fingerprint: dict[str, Any] | None = None


class NewProfile(ProfileCreate):
    preset_draft_id: UUID | None = None


class PresetPreviewRequest(BaseModel):
    os: Literal["auto", "mobile", "windows", "macos", "linux", "android", "ios"] = "auto"
    draft_id: UUID
    chromium_version: str = Field(default="", pattern=rf"^(?:{chromium_native.VERSION_PATTERN})?$")


class ChromiumPresetRequest(BaseModel):
    os_family: Literal["auto", "mobile", "macos", "windows", "linux", "android", "ios"] = "auto"
    chromium_version: str = Field(default="", pattern=rf"^(?:{chromium_native.VERSION_PATTERN})?$")
    seed: int | None = None
    proxy_id: str | None = None


class ProxyCreate(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    protocol: str = "http"
    host: str = Field(min_length=1)
    port: int = Field(gt=0, lt=65536)
    username: str | None = None
    password: str | None = None


class ProxyUpdate(BaseModel):
    name: str | None = None
    protocol: str | None = None
    host: str | None = None
    port: int | None = None
    username: str | None = None
    password: str | None = None


class GroupCreate(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    parent_id: str | None = None


class GroupUpdate(BaseModel):
    name: str | None = None
    parent_id: str | None = None


class BatchRequest(BaseModel):
    action: str
    ids: list[str] = Field(min_length=1)
    group_id: str | None = None
    module: str | None = None
    modules: list[str] | None = None
    tags: list[str] | None = None
    delete_data: bool = True


class ProfileReorderRequest(BaseModel):
    ids: list[str] = Field(min_length=1)


class ImportedProxy(BaseModel):
    name: str | None = None
    protocol: Literal["http", "https", "socks5"] = "http"
    host: str = Field(min_length=1)
    port: int = Field(gt=0, lt=65536)
    username: str | None = None
    password: str | None = Field(default=None, exclude=True, repr=False)


class ImportedProfile(ProfileCreate):
    group: str | None = None
    proxy: ImportedProxy | None = None


# ---------------------------------------------------------------------------
# 工具
# ---------------------------------------------------------------------------


def new_id(prefix: str) -> str:
    return f"{prefix}_{os.urandom(6).hex()}"


def profile_query() -> str:
    return """
        SELECT p.*,
               g.name  AS group_name,
               COALESCE(pm.module, '') AS module_key,
               px.name AS proxy_name,
               px.exit_ip AS proxy_exit_ip,
               px.country AS proxy_country,
               px.timezone AS proxy_timezone,
               px.latitude AS proxy_latitude,
               px.longitude AS proxy_longitude,
               px.latency_ms AS proxy_latency,
               px.status AS proxy_status
        FROM profiles p
        LEFT JOIN groups g ON g.id = p.group_id
        LEFT JOIN profile_modules pm ON pm.profile_id = p.id
        LEFT JOIN proxies px ON px.id = p.proxy_id
    """


def _js_platform_for_preset(chromium_platform: str) -> tuple[str | None, str | None]:
    if not chromium_platform:
        return None, None
    parts = chromium_platform.split(":")
    family = parts[0] if parts else ""
    arch = parts[2] if len(parts) > 2 else "x86_64"
    if family == "windows":
        return "windows", "Win32"
    if family == "macos":
        return "macos", "MacIntel"
    if family == "linux":
        return "linux", ("Linux aarch64" if arch == "arm64" else "Linux x86_64")
    return None, None


def _parse_chromium_screen(spec: str) -> tuple[str | None, int | None]:
    if not spec:
        return None, None
    main_part = spec.split("|", 1)[0].split("@", 1)[0]
    pieces = main_part.split("x")
    if len(pieces) >= 2 and pieces[0].isdigit() and pieces[1].isdigit():
        depth = int(pieces[2]) if len(pieces) >= 3 and pieces[2].isdigit() else 24
        return f"{pieces[0]}x{pieces[1]}", depth
    return None, None


def _parse_chromium_webgl(spec: str) -> tuple[str | None, str | None]:
    if not spec or "|" not in spec:
        return None, None
    parts = spec.split("|", 2)
    if len(parts) == 3:
        return parts[1] or None, parts[2] or None
    return None, None


def _preview_from_fields(data: dict[str, Any]) -> dict[str, Any] | None:
    ua = data.get("chromium_user_agent") or ""
    plat_spec = data.get("chromium_platform") or ""
    screen_spec = data.get("chromium_screen") or ""
    webgl_spec = data.get("chromium_webgl") or ""
    cores = int(data.get("chromium_hardware_concurrency") or 0)
    memory = int(data.get("chromium_device_memory") or 0)

    if not (ua or plat_spec or screen_spec or webgl_spec or cores or memory):
        return None

    os_family, js_platform = _js_platform_for_preset(plat_spec)
    if not os_family:
        os_family = _ua_os(ua) or host_platform.family
    screen_wh, color_depth = _parse_chromium_screen(screen_spec)
    webgl_vendor, webgl_renderer = _parse_chromium_webgl(webgl_spec)

    return {
        "os": os_family,
        "user_agent": ua or None,
        "platform": js_platform,
        "hardware_concurrency": cores or None,
        "device_memory": memory or None,
        "screen": screen_wh,
        "color_depth": color_depth,
        "webgl_vendor": webgl_vendor,
        "webgl_renderer": webgl_renderer,
    }


def chromium_fingerprint_preview(row: sqlite3.Row | dict[str, Any]) -> dict[str, Any] | None:
    return _preview_from_fields(dict(row))


def serialize_profile(row: sqlite3.Row) -> dict[str, Any]:
    raw_sp = row["social_platform"] if "social_platform" in row.keys() else ""
    plats = social_accounts.parse_platforms(raw_sp)
    plat_accounts = secret_vault.profile_platform_accounts_summary(row)
    missing_pw_plats = [pk for pk in plats if not (plat_accounts.get(pk) or {}).get("has_password")]
    row_has_pw = bool(row["account_password"]) if "account_password" in row.keys() else False
    row_has_totp = bool(row["totp_secret"]) if "totp_secret" in row.keys() else False
    has_all_pw = (len(missing_pw_plats) == 0) if plats else (row_has_pw or any(v.get("has_password") for v in plat_accounts.values()))
    has_any_totp = row_has_totp or any(v.get("has_totp") for v in plat_accounts.values())
    return {
        "id": row["id"],
        "name": row["name"],
        "engine": row["engine"],
        "browser_version": row["browser_version"],
        "chromium_version": row["chromium_version"],
        "chromium_user_agent": row["chromium_user_agent"],
        "preview_platform": row["preview_platform"],
        "preview_platform_version": row["preview_platform_version"],
        "preview_architecture": row["preview_architecture"],
        "local_fonts": row["local_fonts"],
        "media_capture": row["media_capture"],
        "geolocation": row["geolocation"],
        "geolocation_latitude": row["geolocation_latitude"],
        "geolocation_longitude": row["geolocation_longitude"],
        "geolocation_accuracy": float(row["geolocation_accuracy"] or 0),
        "webrtc_policy": row["webrtc_policy"],
        "hardware_reporting": row["hardware_reporting"],
        "canvas_readback": row["canvas_readback"],
        "webgl_debug_info": row["webgl_debug_info"],
        "chromium_js_heap_mb": row["chromium_js_heap_mb"],
        "chromium_mute_audio": bool(row["chromium_mute_audio"]),
        "chromium_renderer_limit": row["chromium_renderer_limit"],
        "chromium_hardware_concurrency": row["chromium_hardware_concurrency"],
        "chromium_device_memory": row["chromium_device_memory"],
        "browser_language": row["browser_language"],
        "browser_timezone": row["browser_timezone"],
        "browser_window_size": row["browser_window_size"],
        "chromium_screen": row["chromium_screen"],
        "chromium_platform": row["chromium_platform"],
        "chromium_webgl": row["chromium_webgl"],
        "chromium_canvas_noise": bool(row["chromium_canvas_noise"]),
        "chromium_audio_noise": bool(row["chromium_audio_noise"]),
        "startup_page": row["startup_page"],
        "startup_urls": json.loads(row["startup_urls"] or "[]"),
        "block_images": bool(row["block_images"]),
        "social_platform": raw_sp,
        "social_platforms": plats,
        "account_username": row["account_username"] if "account_username" in row.keys() else "",
        "has_account_password": has_all_pw,
        "has_totp": has_any_totp,
        "platform_accounts": plat_accounts,
        "missing_password_platforms": missing_pw_plats,
        "cookie_robot_warmed_at": row["cookie_robot_warmed_at"] if "cookie_robot_warmed_at" in row.keys() else None,
        "pinned_resident": bool(row["pinned_resident"]) if "pinned_resident" in row.keys() else False,
        "hibernated_at": row["hibernated_at"] if "hibernated_at" in row.keys() else None,
        "hibernated_tabs": json.loads(row["hibernated_tabs"] or "[]") if "hibernated_tabs" in row.keys() else [],
        "store_guard_enabled": bool(row["store_guard_enabled"]) if "store_guard_enabled" in row.keys() else False,
        "bound_exit_ip": row["bound_exit_ip"] if "bound_exit_ip" in row.keys() else "",
        "sort_order": int(row["sort_order"] or 0) if "sort_order" in row.keys() else 0,
        "group": {"id": row["group_id"], "name": row["group_name"]} if row["group_id"] else None,
        "module": db.format_profile_modules(row["module_key"]) if "module_key" in row.keys() else "",
        "modules": db.parse_profile_modules(row["module_key"]) if "module_key" in row.keys() else [],
        "tags": json.loads(row["tags"] or "[]"),
        "remark": row["remark"],
        "os": row["os"],
        "headless": bool(row["headless"]),
        "status": row["status"],
        "fingerprint_preview": chromium_fingerprint_preview(row),
        "user_data_dir": row["user_data_dir"],
        "proxy": (
            {
                "id": row["proxy_id"],
                "name": row["proxy_name"],
                "exit_ip": row["proxy_exit_ip"],
                "country": row["proxy_country"],
                "timezone": row["proxy_timezone"],
                "latitude": row["proxy_latitude"],
                "longitude": row["proxy_longitude"],
                "latency_ms": row["proxy_latency"],
                "status": row["proxy_status"],
            }
            if row["proxy_id"]
            else None
        ),
        "last_session_id": row["last_session_id"],
        "last_opened_at": row["last_opened_at"],
        "open_count": row["open_count"] if "open_count" in row.keys() else 0,
        "agent_control": (
            memory_governor.get_agent_control(row["id"])
            if row["status"] == "running"
            else None
        ),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def serialize_proxy(row: sqlite3.Row) -> dict[str, Any]:
    try:
        chromium_proxy_server(row)
        compatible = True
    except ValueError:
        compatible = False
    return {
        "id": row["id"],
        "name": row["name"],
        "protocol": row["protocol"],
        "host": row["host"],
        "port": row["port"],
        "username": row["username"],
        "has_password": bool(row["password"]),
        "chromium_compatible": compatible,
        "exit_ip": row["exit_ip"],
        "country": row["country"],
        "timezone": row["timezone"],
        "latitude": row["latitude"],
        "longitude": row["longitude"],
        "latency_ms": row["latency_ms"],
        "status": row["status"],
        "last_checked_at": row["last_checked_at"],
        "created_at": row["created_at"],
    }


PROFILE_MODULE_KEYS = ("social", "ai_web", "ecommerce", "scraper")


def _normalize_modules(modules: list[str] | None = None, module: str | None = None) -> str:
    raw = modules if modules is not None else module
    try:
        return db.format_profile_modules(raw)
    except ValueError as exc:
        raise HTTPException(422, detail={"code": "INVALID_MODULE", "message": str(exc)}) from exc


def _set_profile_module(conn: sqlite3.Connection, profile_id: str, module: str) -> None:
    """Set a profile's modules; a change counts as a settings edit, so account sync uploads it."""
    current = conn.execute("SELECT module FROM profile_modules WHERE profile_id=?", (profile_id,)).fetchone()
    if current is not None and current["module"] == module:
        return
    conn.execute(
        "INSERT INTO profile_modules(profile_id, module) VALUES (?, ?) "
        "ON CONFLICT(profile_id) DO UPDATE SET module=excluded.module",
        (profile_id, module),
    )
    conn.execute("UPDATE profiles SET updated_at=? WHERE id=?", (db.now(), profile_id))


def get_profile_row(profile_id: str) -> sqlite3.Row:
    with db.session() as conn:
        row = conn.execute(profile_query() + " WHERE p.id=?", (profile_id,)).fetchone()
    if row is None:
        raise HTTPException(404, detail={"code": "PROFILE_NOT_FOUND", "message": "环境不存在"})
    return row


def _check_chromium_proxy(conn: sqlite3.Connection, proxy_id: str) -> None:
    row = conn.execute("SELECT * FROM proxies WHERE id=?", (proxy_id,)).fetchone()
    if row is None:
        raise HTTPException(422, detail={"code": "PROXY_NOT_FOUND", "message": "所选代理不存在"})
    try:
        chromium_proxy_server(row)
    except ValueError as exc:
        raise HTTPException(422, detail={"code": "INVALID_CHROMIUM_PROXY", "message": str(exc)}) from exc


def _check_engine_options(engine: str, local_fonts: str, fingerprint: Any, window: ChromiumWindowSettings) -> None:
    if engine != "chromium" or local_fonts not in ("standard", "restricted"):
        message = "不支持的浏览器内核或字体访问设置"
    elif window.geolocation_latitude is not None and (
        not math.isfinite(window.geolocation_latitude) or not -90.0 <= window.geolocation_latitude <= 90.0
    ):
        message = "定位纬度必须在 -90 到 90 之间"
    elif window.geolocation_longitude is not None and (
        not math.isfinite(window.geolocation_longitude) or not -180.0 <= window.geolocation_longitude <= 180.0
    ):
        message = "定位经度必须在 -180 到 180 之间"
    elif window.geolocation_accuracy and (
        not math.isfinite(window.geolocation_accuracy) or not 0.0 <= window.geolocation_accuracy <= 100000.0
    ):
        message = "定位精度必须在 0 到 100000 米之间"
    elif window.geolocation == "custom" and (
        window.geolocation_latitude is None or window.geolocation_longitude is None
    ):
        message = "自定义定位模式必须同时填写纬度和经度"
    elif window.chromium_js_heap_mb and window.chromium_js_heap_mb not in config.CHROMIUM_JS_HEAP_LIMITS:
        message = "不支持的 JavaScript 堆内存设置"
    elif window.chromium_renderer_limit and window.chromium_renderer_limit not in config.CHROMIUM_RENDERER_LIMITS:
        message = "不支持的渲染进程数量"
    elif window.chromium_hardware_concurrency and window.chromium_hardware_concurrency not in config.CHROMIUM_HARDWARE_CONCURRENCY_VALUES:
        message = "不支持的逻辑处理器数量"
    elif window.chromium_device_memory and window.chromium_device_memory not in config.CHROMIUM_DEVICE_MEMORY_VALUES:
        message = "不支持的设备内存容量"
    elif window.browser_language and window.browser_language not in config.CHROMIUM_BROWSER_LANGUAGES:
        message = "不支持的 Chromium 语言"
    elif window.browser_timezone and not config.valid_browser_timezone(window.browser_timezone):
        message = "不支持的 Chromium 时区"
    elif window.browser_window_size and window.browser_window_size not in config.CHROMIUM_BROWSER_WINDOW_SIZES:
        message = "不支持的 Chromium 启动窗口大小"
    elif window.chromium_screen and window.chromium_screen not in config.CHROMIUM_SCREEN_PRESETS:
        message = "不支持的 Chromium 屏幕预设"
    elif window.chromium_platform and window.chromium_platform not in config.CHROMIUM_PLATFORM_PRESETS:
        message = "不支持的 Chromium 平台预设"
    elif window.chromium_webgl and window.chromium_webgl not in config.CHROMIUM_WEBGL_PRESETS:
        message = "不支持的 Chromium 显卡预设"
    elif fingerprint:
        message = "Moltskin Chromium 请使用原生指纹字段而非旧版 fingerprint 对象"
    elif window.chromium_version:
        try:
            build = chromium_native.resolve_build(window.chromium_version)
            chromium_native.check_access_policies(
                build.capabilities, window.media_capture, window.geolocation, window.webgl_debug_info, window.canvas_readback,
                window.hardware_reporting, window.webrtc_policy,
            )
            if window.chromium_screen and chromium_native.SCREEN_METRICS_CAPABILITY not in build.capabilities:
                raise ValueError("当前内核缺少 moltskin-screen-metrics 补丁，请更新内核以使用屏幕预设")
            if window.chromium_platform and chromium_native.PLATFORM_CAPABILITY not in build.capabilities:
                raise ValueError("当前内核缺少 moltskin-platform 补丁，请更新内核以使用平台预设")
            if window.chromium_webgl and chromium_native.WEBGL_INFO_CAPABILITY not in build.capabilities:
                raise ValueError("当前内核缺少 moltskin-webgl-info 补丁，请更新内核以使用显卡预设")
            if window.chromium_canvas_noise and chromium_native.CANVAS_NOISE_CAPABILITY not in build.capabilities:
                raise ValueError("当前内核缺少 moltskin-canvas-noise 补丁，请更新内核以使用像素噪声")
            if window.chromium_audio_noise and chromium_native.AUDIO_NOISE_CAPABILITY not in build.capabilities:
                raise ValueError("当前内核缺少 moltskin-audio-noise 补丁，请更新内核以使用音频噪声")
            if ((window.chromium_hardware_concurrency or window.chromium_device_memory)
                    and chromium_native.HARDWARE_PROFILE_CAPABILITY not in build.capabilities):
                raise ValueError("当前内核缺少 moltskin-hardware-profile 补丁，请更新内核以配置硬件参数")
        except ValueError as exc:
            message = str(exc)
        else:
            return
    else:
        return
    raise HTTPException(422, detail={"code": "ENGINE_OPTIONS", "message": message})


def raise_launch_error(exc: launcher.LaunchError) -> None:
    raise HTTPException(exc.status, detail={"code": exc.code, "message": exc.message})


# ---------------------------------------------------------------------------
# 应用
# ---------------------------------------------------------------------------


def reap_loop(stop_event: Event) -> None:
    while not stop_event.wait(15):
        try:
            cleaned = launcher.reap_stale()
            if cleaned:
                db.log("session.reap", None, {"count": cleaned})
        except Exception:  # noqa: BLE001 - 后台巡检不能影响服务
            pass


def proxy_health_loop(stop_event: Event) -> None:
    """Periodically re-check proxies that have gone stale."""
    while not stop_event.wait(30):
        minutes = int(db.get_setting("proxy_health_check_minutes", 30) or 0)
        if minutes <= 0:
            continue
        cutoff = (datetime.now(timezone.utc) - timedelta(minutes=minutes)).isoformat()
        with db.session() as conn:
            rows = conn.execute(
                "SELECT * FROM proxies WHERE last_checked_at IS NULL OR last_checked_at < ?",
                (cutoff,),
            ).fetchall()
        for row in rows:
            if stop_event.is_set():
                break
            try:
                proxy_checker.check_and_save(dict(row))
            except Exception:  # noqa: BLE001 - 后台巡检失败不应影响服务
                pass


@asynccontextmanager
async def lifespan(app: FastAPI):
    config.ensure_dirs()
    db.init_db()
    if os.environ.get("MOLTSKIN_SEED_DEFAULTS") == "1":
        workspace_defaults.ensure_default_workspace()
    get_token()
    launcher.cleanup_orphans()
    launcher.cleanup_browser_orphans()
    stop_event = Event()
    health_thread = Thread(target=proxy_health_loop, args=(stop_event,), daemon=True)
    health_thread.start()
    Thread(target=reap_loop, args=(stop_event,), daemon=True).start()
    scheduler.start(stop_event)
    if not os.environ.get("PYTEST_CURRENT_TEST"):
        # Tests drive auto sync directly; a background pass would race their assertions.
        cloud_autosync.start(stop_event)
    memory_governor.start()
    try:
        yield
    finally:
        stop_event.set()
        memory_governor.stop()
        if not os.environ.get("PYTEST_CURRENT_TEST"):
            try:
                launcher.stop_all_active(actor="daemon-shutdown")
            except Exception:  # noqa: BLE001
                pass


app = FastAPI(title="Moltskin", version=__version__, lifespan=lifespan)


@app.middleware("http")
async def auth_middleware(request: Request, call_next):
    path = request.url.path
    expected_tok = get_token()
    auth = request.headers.get("authorization", "")
    query_tok = (
        request.query_params.get("token", "")
        if request.method in ("GET", "HEAD") and path.startswith("/api/v1/social-ops/media/")
        else ""
    )
    has_valid_auth = (
        verify_token_constant_time(auth, f"Bearer {expected_tok}")
        or verify_token_constant_time(query_tok, expected_tok)
    )

    # 1. Anti-DNS-Rebinding Host header validation
    host_header = request.headers.get("host", "")
    if not is_allowed_host(host_header, authenticated_api=path.startswith("/api/v1") and has_valid_auth):
        return JSONResponse(
            status_code=403,
            content={"error": {"code": "HOST_NOT_ALLOWED", "message": "非法的 Host 请求头"}},
        )

    # 2. Cross-origin protection for browser-initiated requests
    origin_header = request.headers.get("origin", "")
    if origin_header and not is_allowed_origin(origin_header):
        return JSONResponse(
            status_code=403,
            content={"error": {"code": "ORIGIN_NOT_ALLOWED", "message": "禁止跨站 Origin 访问本地服务"}},
        )

    # 3. Constant-time Bearer token gate for /api/v1/*
    if path.startswith("/api/v1") and path != "/api/v1/health":
        if not has_valid_auth:
            return JSONResponse(
                status_code=401,
                content={"error": {"code": "UNAUTHORIZED", "message": "token 无效"}},
            )

    # 4. Track external AI Agent ownership on /api/v1/profiles/{id}/...
    agent_hdr = request.headers.get("x-moltskin-agent", "").strip()
    if agent_hdr and path.startswith("/api/v1/profiles/"):
        parts = [p for p in path.split("/") if p]
        # parts: ['api', 'v1', 'profiles', '<profile_id>', ...]
        if len(parts) >= 4 and parts[3].startswith("pf_"):
            pid = parts[3]
            action = "/".join(parts[4:]) if len(parts) > 4 else request.method.lower()
            if action == "stop":
                memory_governor.clear_agent_control(pid)
            elif action != "status":
                memory_governor.record_agent_control(pid, agent_hdr, action)

    response = await call_next(request)
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    if path == "/" or path.startswith("/api/v1"):
        response.headers.setdefault("Cache-Control", "no-store")
    return response


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    detail = exc.detail
    if isinstance(detail, dict) and "code" in detail:
        error = detail
    else:
        error = {"code": "HTTP_ERROR", "message": str(detail)}
    return JSONResponse(status_code=exc.status_code, content={"error": error})


@app.exception_handler(cookie_store.CookieImportError)
async def cookie_import_error_handler(request: Request, exc: cookie_store.CookieImportError):
    return JSONResponse(status_code=422, content={"error": {"code": "INVALID_COOKIES", "message": str(exc)}})


PANEL_CSP = (
    "default-src 'self'; "
    "script-src 'self'; "
    "style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data: blob:; "
    "font-src 'self' data:; "
    "connect-src 'self' http://127.0.0.1:* ws://127.0.0.1:*; "
    "frame-ancestors 'none'; "
    "base-uri 'self'; "
    "object-src 'none'"
)


@app.get("/", response_class=HTMLResponse)
def index():
    html = web_templates.render_index_html()
    return HTMLResponse(
        html.replace("__MOLTSKIN_TOKEN__", get_token()),
        headers={"Cache-Control": "no-store", "Content-Security-Policy": PANEL_CSP},
    )


@app.post("/api/v1/system/prepare-quit")
def prepare_system_quit():
    return {"data": launcher.stop_all_active(actor="app-quit")}


@app.get("/api/v1/system/update/status")
def get_system_update_status():
    return {"data": updater.manager.current_info()}


@app.post("/api/v1/system/update/check")
def check_system_update():
    try:
        return {"data": updater.manager.check_for_updates()}
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(
            502,
            detail={"code": "UPDATE_CHECK_FAILED", "message": f"检查新版本失败，请确认网络可访问 GitHub（{exc}）"},
        ) from exc


@app.post("/api/v1/system/update/install")
def install_system_update():
    try:
        return {"data": updater.manager.start_install()}
    except ValueError as exc:
        raise HTTPException(409, detail={"code": "UPDATE_NOT_AVAILABLE", "message": str(exc)}) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(502, detail={"code": "UPDATE_INSTALL_FAILED", "message": str(exc)}) from exc


def in_panel_language(page: str) -> str:
    """Mark a page opened inside a profile window with the panel's interface language.

    Profile windows keep their own localStorage, so web/i18n.js reads the language from
    <html data-ui-lang> there instead of the panel's saved choice.
    """
    lang = db.get_setting("ui_lang", "zh-CN")
    if lang not in config.UI_LANGS:
        lang = "zh-CN"
    direction = "rtl" if lang in ("fa", "ar") else "ltr"
    return page.replace('<html lang="zh-CN">', f'<html lang="{lang}" dir="{direction}" data-ui-lang="{lang}">', 1)


@app.get("/runtime.html", response_class=HTMLResponse)
def runtime_page(request: Request):
    template = in_panel_language((config.WEB_DIR / "runtime.html").read_text(encoding="utf-8"))
    http_ua = request.headers.get("user-agent") or "请求未提供"
    return HTMLResponse(template.replace("__HTTP_USER_AGENT__", escape(http_ua)), headers={
        "Cache-Control": "no-store",
        "Vary": "User-Agent",
        "Content-Security-Policy": "default-src 'none'; script-src 'self' 'unsafe-inline'; style-src 'unsafe-inline'; "
                                   "img-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; "
                                   "form-action 'none'",
        "Referrer-Policy": "no-referrer",
    })


WORKBENCH_UNAVAILABLE = "此工作台链接无效或会话已结束，请从当前环境重新打开。"
WORKBENCH_UNAVAILABLE_PAGE = (
    '<!doctype html>\n<html lang="zh-CN">\n<head><meta charset="utf-8"><title>Moltskin</title>\n'
    '<script src="/js/i18n-patterns.js" defer></script><script src="/i18n.js" defer></script></head>\n'
    f'<body><p>{WORKBENCH_UNAVAILABLE}</p></body>\n</html>\n'
)


def _active_workbench_session(session_id: str, signature: str) -> sqlite3.Row | None:
    if (not re.fullmatch(r"ss_[0-9a-f]{12}", session_id) or not re.fullmatch(r"[0-9a-f]{64}", signature)
            or not hmac.compare_digest(signature, workbench_signature(session_id))):
        return None
    with db.session() as conn:
        conn.execute("BEGIN IMMEDIATE")
        return conn.execute(
            "SELECT p.id, p.name, COALESCE(g.name, '') AS group_name, p.remark, p.engine, "
            "p.social_platform, p.account_username, "
            "CASE WHEN COALESCE(p.totp_secret, '') != '' THEN 1 ELSE 0 END AS has_totp, "
            "s.id AS session_id, s.started_at, s.browser_version, COALESCE(px.name, '系统网络') AS proxy_label "
            "FROM sessions s JOIN profiles p ON p.id=s.profile_id "
            "LEFT JOIN groups g ON g.id=p.group_id LEFT JOIN proxies px ON px.id=p.proxy_id "
            "WHERE s.id=? AND s.id=p.last_session_id AND s.state IN ('starting','running')",
            (session_id,),
        ).fetchone()


@app.get("/workbench/{session_id}/{signature}", response_class=HTMLResponse)
def session_workbench(session_id: str, signature: str):
    headers = {
        "Cache-Control": "no-store",
        "Referrer-Policy": "no-referrer",
        "Content-Security-Policy": "default-src 'none'; script-src 'self' 'unsafe-inline'; style-src 'unsafe-inline'; "
                                   "img-src 'self'; font-src 'self'; connect-src 'self' https://ipinfo.io https://api64.ipify.org; "
                                   "frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
    }
    row = _active_workbench_session(session_id, signature)
    if row is None:
        return HTMLResponse(in_panel_language(WORKBENCH_UNAVAILABLE_PAGE), status_code=404, headers=headers)
    ctx_dict = dict(row)
    with db.session() as conn:
        store_gate = ecommerce_ops.build_workbench_store_gate_context(conn, str(row["id"]))
    if store_gate is not None:
        ctx_dict["store_gate"] = store_gate
    (_, _, def_totp), plat_map = secret_vault.resolve_profile_credentials_map(str(row["id"]))
    if def_totp or any(t for (_, _, t) in plat_map.values()):
        ctx_dict["has_totp"] = 1
    context = json.dumps(ctx_dict, ensure_ascii=True).replace("&", "\\u0026").replace("<", "\\u003c").replace(">", "\\u003e")
    template = in_panel_language((config.WEB_DIR / "workbench.html").read_text(encoding="utf-8"))
    return HTMLResponse(template.replace("__WORKBENCH_CONTEXT__", context), headers=headers)


class WorkbenchLocationRequest(BaseModel):
    model_config = {"extra": "forbid"}
    ip: Annotated[str, Field(max_length=45), AfterValidator(workbench_location.public_address)]


@app.post("/workbench/{session_id}/{signature}/location")
def session_workbench_location(session_id: str, signature: str, payload: WorkbenchLocationRequest):
    headers = {"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"}
    if _active_workbench_session(session_id, signature) is None:
        return JSONResponse({"error": {"message": WORKBENCH_UNAVAILABLE}}, status_code=404, headers=headers)
    return JSONResponse({"data": workbench_location.lookup(payload.ip, db.get_setting("ui_lang", "zh-CN"))}, headers=headers)


@app.get("/workbench/{session_id}/{signature}/totp")
def session_workbench_totp(session_id: str, signature: str):
    headers = {"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"}
    session_row = _active_workbench_session(session_id, signature)
    if session_row is None:
        return JSONResponse({"error": {"message": WORKBENCH_UNAVAILABLE}}, status_code=404, headers=headers)
    (_, _, def_totp), plat_map = secret_vault.resolve_profile_credentials_map(str(session_row["id"]))
    raw_totp = def_totp or next((t for (_, _, t) in plat_map.values() if t), "")
    if not raw_totp:
        return JSONResponse({"error": {"message": "未绑定 2FA 密钥"}}, status_code=404, headers=headers)
    try:
        return JSONResponse({"data": social_accounts.generate_totp(raw_totp)}, headers=headers)
    except Exception as exc:  # noqa: BLE001
        return JSONResponse({"error": {"message": str(exc)}}, status_code=422, headers=headers)


class PlatformPreviewRequest(PlatformPreviewSettings):
    model_config = {"extra": "forbid"}
    chromium_version: str = Field(default="", pattern=rf"^(?:{chromium_native.VERSION_PATTERN})?$")


@app.post("/api/v1/chromium/platform-preview")
def preview_chromium_platform(payload: PlatformPreviewRequest):
    try:
        readings = platform_preview.measure(platform=payload.preview_platform,
                                            platform_version=payload.preview_platform_version,
                                            architecture=payload.preview_architecture,
                                            chromium_version=payload.chromium_version)
    except platform_preview.PreviewBusy as exc:
        raise HTTPException(429, detail={"code": "PLATFORM_PREVIEW_BUSY", "message": "本地预览正在运行，请稍后重试。"}) from exc
    except ValueError as exc:
        raise HTTPException(503, detail={"code": "CHROMIUM_UNAVAILABLE", "message": str(exc)}) from exc
    except (cdp.CDPError, RuntimeError, OSError, subprocess.SubprocessError) as exc:
        raise HTTPException(503, detail={"code": "PLATFORM_PREVIEW_FAILED", "message": "无法在本机内核读取预览，请检查所选 Chromium 是否可用。"}) from exc
    return {"data": readings}


@app.get("/favicon.ico")
def favicon():
    return FileResponse(config.WEB_DIR / "favicon-32.png", media_type="image/png")


@app.get("/logo.svg")
def logo():
    return FileResponse(config.WEB_DIR / "logo.svg", media_type="image/svg+xml")


I18N_LANGS = frozenset(config.UI_LANGS) - {"zh-CN"}
STYLE_FILES = frozenset({
    "tokens", "layout", "modals", "agent", "rtl",
})
JS_FILES = frozenset({
    "core", "profiles", "proxies", "settings", "cloud-sync",
    "social-suite", "agent", "live-view", "workspaces",
    "ws-scraper", "ws-ecommerce", "ws-ai-web",
    "i18n-patterns", "appearance-usage",
})


@app.get("/i18n.js")
def i18n_js():
    return FileResponse(
        config.WEB_DIR / "i18n.js",
        media_type="application/javascript; charset=utf-8",
        headers={"Cache-Control": "no-store"},
    )


@app.get("/i18n/{lang}.json")
def i18n_lang_json(lang: str):
    if lang not in I18N_LANGS:
        raise HTTPException(404)
    path = config.WEB_DIR / "i18n" / f"{lang}.json"
    if not path.is_file():
        raise HTTPException(404)
    return FileResponse(
        path,
        media_type="application/json; charset=utf-8",
        headers={"Cache-Control": "no-store"},
    )


@app.get("/styles/{name}.css")
def stylesheet_css(name: str):
    if name not in STYLE_FILES:
        raise HTTPException(404)
    path = config.WEB_DIR / "styles" / f"{name}.css"
    if not path.is_file():
        raise HTTPException(404)
    return FileResponse(
        path,
        media_type="text/css; charset=utf-8",
        headers={"Cache-Control": "no-store"},
    )


@app.get("/js/{name}.js")
def script_js(name: str):
    if name not in JS_FILES:
        raise HTTPException(404)
    path = config.WEB_DIR / "js" / f"{name}.js"
    if not path.is_file():
        raise HTTPException(404)
    return FileResponse(
        path,
        media_type="application/javascript; charset=utf-8",
        headers={"Cache-Control": "no-store"},
    )


@app.get("/browser-favicon.svg")
@app.get("/browser-icon.svg")
def browser_svg(request: Request):
    name = request.url.path.rsplit("/", 1)[-1]
    return FileResponse(config.WEB_DIR / name, media_type="image/svg+xml")


@app.get("/logo.png")
def logo_png():
    return FileResponse(config.WEB_DIR / "logo.png", media_type="image/png")


@app.get("/logo-browser.png")
def logo_browser_png():
    return FileResponse(config.WEB_DIR / "logo-browser.png", media_type="image/png")


@app.get("/chameleon-canopy.webp")
@app.get("/chameleon-scales.webp")
def workspace_image(request: Request):
    return FileResponse(config.WEB_DIR / request.url.path.rsplit("/", 1)[-1], media_type="image/webp")


ILLUSTRATIONS = frozenset({
    "home-hero", "empty-windows", "empty-proxies", "empty-extensions",
    "empty-schedules", "empty-logs", "empty-groups", "agent-hero",
})


@app.get("/illustrations/{name}.webp")
def illustration(name: str):
    if name not in ILLUSTRATIONS:
        raise HTTPException(404)
    return FileResponse(config.WEB_DIR / "illustrations" / f"{name}.webp", media_type="image/webp",
                        headers={"Cache-Control": "public, max-age=86400"})


@app.get("/apple-touch-icon.png")
def apple_touch_icon():
    return FileResponse(config.WEB_DIR / "apple-touch-icon.png", media_type="image/png")


@app.get("/favicon-16.png")
@app.get("/favicon-32.png")
def favicon_png(request: Request):
    name = request.url.path.lstrip("/")
    return FileResponse(config.WEB_DIR / name, media_type="image/png")


@app.get("/assets/agents/{name}.png")
def agent_icon_png(name: str):
    if name not in ("antigravity", "claude", "cursor", "codex"):
        raise HTTPException(404)
    path = config.WEB_DIR / "assets" / "agents" / f"{name}.png"
    if not path.is_file():
        raise HTTPException(404)
    return FileResponse(path, media_type="image/png", headers={"Cache-Control": "public, max-age=86400"})


@app.get("/fonts/{name}")
def font(name: str):
    path = config.WEB_DIR / "fonts" / name
    if not path.is_file():
        raise HTTPException(404, detail={"code": "FONT_NOT_FOUND", "message": "字体不存在"})
    return FileResponse(path, media_type="font/woff2")


# ---------------------------------------------------------------------------
# 环境
# ---------------------------------------------------------------------------


@app.get("/api/v1/profiles")
def list_profiles(q: str = "", status: str = "", group_id: str = "",
                  tag: str = "", opened: str = "", field: str = "all",
                  op: str = "contains", sort: str = "last_opened", order: str = "desc",
                  page: int = 1, page_size: int = 50):
    """环境列表：支持关键词 + 字段/运算符、分组、标签、打开状态、排序与分页。"""
    launcher.reap_stale()
    where, params = [], []

    if q:
        like = f"%{q}%"
        if op == "equals":
            expr = "= ?"
            operand = q
        elif op == "not_contains":
            expr = "NOT LIKE ?"
            operand = like
        else:
            expr = "LIKE ?"
            operand = like
        if field == "name":
            where.append(f"p.name {expr}")
            params.append(operand)
        elif field == "remark":
            where.append(f"p.remark {expr}")
            params.append(operand)
        elif field == "proxy":
            where.append(f"COALESCE(px.exit_ip,'') {expr}")
            params.append(operand)
        elif field == "group":
            where.append(f"COALESCE(g.name,'') {expr}")
            params.append(operand)
        else:
            where.append(
                f"(p.name {expr} OR p.remark {expr} OR COALESCE(px.exit_ip,'') {expr} "
                f"OR COALESCE(g.name,'') {expr})"
            )
            params += [operand] * 4

    if status == "opened":
        where.append("p.last_opened_at IS NOT NULL")
    elif status == "unopened":
        where.append("p.last_opened_at IS NULL")
    elif status == "stopped":
        where.append("p.status <> 'running'")
    elif status:
        where.append("p.status = ?")
        params.append(status)

    if group_id == "__none__":
        where.append("p.group_id IS NULL")
    elif group_id:
        where.append("p.group_id = ?")
        params.append(group_id)

    if tag:
        where.append("EXISTS (SELECT 1 FROM json_each(p.tags) WHERE value = ?)")
        params.append(tag)

    clause = (" WHERE " + " AND ".join(where)) if where else ""
    offset = max(page - 1, 0) * page_size

    sort_map = {
        "seq": "p.created_at",
        "name": "p.name",
        "group": "COALESCE(g.name,'')",
        "proxy": "COALESCE(px.exit_ip,'')",
        "status": "p.status",
        "created_at": "p.created_at",
        "last_opened": "COALESCE(p.last_opened_at, p.created_at)",
        "open_count": "COALESCE(p.open_count, 0)",
    }
    order_sql = "DESC" if str(order).lower() != "asc" else "ASC"
    sort_sql = sort_map.get(sort, sort_map["last_opened"])
    if sort == "status":
        sort_sql = "(p.status = 'running')"

    with db.session() as conn:
        total = conn.execute(
            "SELECT COUNT(*) AS n FROM profiles p "
            "LEFT JOIN groups g ON g.id = p.group_id "
            "LEFT JOIN profile_modules pm ON pm.profile_id = p.id "
            "LEFT JOIN proxies px ON px.id = p.proxy_id" + clause,
            params,
        ).fetchone()["n"]
        rows = conn.execute(
            profile_query() + clause +
            f" ORDER BY {sort_sql} {order_sql}, p.name ASC LIMIT ? OFFSET ?",
            (*params, page_size, offset),
        ).fetchall()

    return {
        "data": {
            "items": [serialize_profile(row) for row in rows],
            "page": page,
            "page_size": page_size,
            "total": total,
        }
    }


def _draft_cutoff() -> str:
    return (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()


@app.post("/api/v1/profile-preset-preview")
def preview_profile_preset(payload: PresetPreviewRequest):
    resolved_os = chromium_presets.resolve_os_family(payload.os)
    key = (str(payload.draft_id), resolved_os)
    with db.session() as conn:
        conn.execute("DELETE FROM profile_preset_drafts WHERE created_at < ?", (_draft_cutoff(),))
        row = conn.execute("SELECT preset FROM profile_preset_drafts WHERE id=? AND os=?", key).fetchone()
        if row:
            preset = json.loads(row["preset"])
        else:
            preset = chromium_presets.generate_chromium_preset(
                resolved_os, chromium_version=payload.chromium_version
            )
            conn.execute(
                "INSERT INTO profile_preset_drafts(id, os, preset, created_at) VALUES (?, ?, ?, ?)",
                (*key, json.dumps(preset, ensure_ascii=False), db.now()),
            )
    return {
        "data": {
            "draft_id": key[0],
            "preset": preset,
            "preview": _preview_from_fields(preset),
        }
    }


@app.post("/api/v1/chromium/fingerprint-preset")
def create_chromium_fingerprint_preset(payload: ChromiumPresetRequest = Body(default_factory=ChromiumPresetRequest)):
    px_country = ""
    px_timezone = ""
    if payload.proxy_id:
        with db.session() as conn:
            p_geo = conn.execute("SELECT country, timezone FROM proxies WHERE id=?", (payload.proxy_id,)).fetchone()
        if p_geo is not None:
            px_country = p_geo["country"] or ""
            px_timezone = p_geo["timezone"] or ""
    try:
        preset = chromium_presets.generate_chromium_preset(
            payload.os_family,
            chromium_version=payload.chromium_version,
            seed=payload.seed,
            proxy_country=px_country,
            proxy_timezone=px_timezone,
        )
    except ValueError as exc:
        raise HTTPException(422, detail={"code": "INVALID_PRESET_REQUEST", "message": str(exc)}) from exc
    return {"data": preset}


@app.post("/api/v1/profiles", status_code=201)
def create_profile(payload: NewProfile):
    if payload.startup_page == "custom" and not payload.startup_urls:
        raise HTTPException(422, detail={"code": "INVALID_STARTUP_URLS", "message": "自定义启动页模式请至少填写一个网址"})
    if "os" in payload.model_fields_set and payload.os != "native":
        raise HTTPException(422, detail={"code": "ENGINE_OPTIONS", "message": "Chromium 使用本机操作系统"})
    if payload.preset_draft_id and payload.fingerprint:
        raise HTTPException(422, detail={
            "code": "ENGINE_OPTIONS", "message": "预览配置不能与旧版 fingerprint 对象同时传入",
        })

    effective = payload
    limit = int(db.get_setting("profile_limit", 200) or 0)
    profile_id = new_id("pf")
    user_data_dir = config.PROFILES_DIR / profile_id
    ts = db.now()
    with ExitStack() as cleanup:
        with db.session() as conn:
            conn.execute("BEGIN IMMEDIATE")
            if payload.preset_draft_id:
                draft_id = str(payload.preset_draft_id)
                draft_row = conn.execute(
                    "SELECT preset FROM profile_preset_drafts WHERE id=? AND created_at>=? ORDER BY created_at DESC LIMIT 1",
                    (draft_id, _draft_cutoff()),
                ).fetchone()
                if draft_row is None:
                    raise HTTPException(409, detail={
                        "code": "PRESET_DRAFT_EXPIRED", "message": "这份预览已失效，请重新生成配置。",
                    })
                draft_bundle = json.loads(draft_row["preset"])
                preset_updates = {
                    k: draft_bundle[k]
                    for k in (
                        "chromium_platform",
                        "chromium_user_agent",
                        "chromium_webgl",
                        "chromium_screen",
                        "browser_window_size",
                        "chromium_hardware_concurrency",
                        "chromium_device_memory",
                        "chromium_canvas_noise",
                        "chromium_audio_noise",
                        "geolocation",
                        "webrtc_policy",
                    )
                    if k in draft_bundle and k not in payload.model_fields_set
                }
                effective = payload.model_copy(update=preset_updates)
                conn.execute("DELETE FROM profile_preset_drafts WHERE id=?", (draft_id,))

            _check_engine_options(effective.engine, effective.local_fonts, effective.fingerprint, effective)
            if effective.proxy_id:
                _check_chromium_proxy(conn, effective.proxy_id)
            if limit > 0 and conn.execute("SELECT COUNT(*) FROM profiles").fetchone()[0] >= limit:
                raise HTTPException(409, detail={
                    "code": "PROFILE_LIMIT", "message": f"环境数量已达上限（{limit}），可在设置中调整",
                })
            try:
                raw_sp = effective.social_platforms if effective.social_platforms is not None else effective.social_platform
                norm_plat = social_accounts.normalize_platform(raw_sp)
                clean_totp = ""
                if effective.totp_secret and effective.totp_secret.strip():
                    social_accounts.parse_totp_input(effective.totp_secret)
                    clean_totp = encrypt(effective.totp_secret.strip()) or ""
            except (ValueError, social_accounts.TOTPError) as exc:
                raise HTTPException(422, detail={"code": "INVALID_SOCIAL_ACCOUNT", "message": str(exc)}) from exc
            enc_acc_pwd = encrypt(effective.account_password) or "" if effective.account_password else ""
            can_auto_webrtc_ip = True
            try:
                cat_builds, cat_def, _ = chromium_native.build_catalog()
                sel_build = cat_builds.get(effective.chromium_version or cat_def or "")
                if sel_build is not None and chromium_native.WEBRTC_IP_CAPABILITY not in sel_build.capabilities:
                    can_auto_webrtc_ip = False
            except Exception:  # noqa: BLE001
                pass
            effective_webrtc = (
                "proxy"
                if (effective.proxy_id and effective.webrtc_policy == "standard" and can_auto_webrtc_ip)
                else effective.webrtc_policy
            )
            has_manual_locale = bool((effective.browser_timezone or "").strip() or (effective.browser_language or "").strip())
            locale_auto_val = 0 if has_manual_locale else 1
            eff_lang = effective.browser_language
            eff_tz = effective.browser_timezone
            if effective.proxy_id:
                p_geo = conn.execute("SELECT timezone, country FROM proxies WHERE id=?", (effective.proxy_id,)).fetchone()
                if p_geo is not None:
                    px_tz = p_geo["timezone"] or ""
                    px_lang = geoip.locale_for_country(p_geo["country"]) or ""
                    if locale_auto_val == 1:
                        eff_tz = px_tz
                        eff_lang = px_lang
                    elif (not eff_tz or eff_tz == px_tz) and (not eff_lang or eff_lang == px_lang):
                        locale_auto_val = 1
            try:
                conn.execute(
                    "INSERT INTO profiles(id, name, group_id, proxy_id, tags, remark, os, "
                    "fingerprint, user_data_dir, headless, status, created_at, updated_at, "
                    "engine, chromium_version, local_fonts, media_capture, geolocation, "
                    "geolocation_latitude, geolocation_longitude, geolocation_accuracy, webrtc_policy, "
                    "startup_page, startup_urls, block_images, "
                    "social_platform, account_username, account_password, totp_secret, "
                    "chromium_js_heap_mb, chromium_mute_audio, chromium_renderer_limit, "
                    "chromium_hardware_concurrency, chromium_device_memory, "
                    "browser_language, browser_timezone, locale_auto, browser_window_size, chromium_screen, chromium_platform, chromium_webgl, chromium_canvas_noise, chromium_audio_noise, chromium_user_agent, "
                    "preview_platform, preview_platform_version, preview_architecture, canvas_readback, webgl_debug_info, hardware_reporting) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'ready', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (profile_id, effective.name.strip(), effective.group_id or None, effective.proxy_id or None,
                     json.dumps(effective.tags, ensure_ascii=False), effective.remark,
                     "native",
                     "{}", str(user_data_dir), int(effective.headless),
                     ts, ts, "chromium", effective.chromium_version, effective.local_fonts, effective.media_capture, effective.geolocation,
                     effective.geolocation_latitude, effective.geolocation_longitude, float(effective.geolocation_accuracy or 0), effective_webrtc,
                     effective.startup_page, json.dumps(effective.startup_urls, ensure_ascii=False), int(effective.block_images),
                     norm_plat, (effective.account_username or "").strip(), enc_acc_pwd, clean_totp,
                     effective.chromium_js_heap_mb,
                     int(effective.chromium_mute_audio), effective.chromium_renderer_limit,
                     effective.chromium_hardware_concurrency, effective.chromium_device_memory,
                     eff_lang,
                     eff_tz, locale_auto_val, effective.browser_window_size, effective.chromium_screen, effective.chromium_platform, effective.chromium_webgl, int(effective.chromium_canvas_noise), int(effective.chromium_audio_noise), effective.chromium_user_agent,
                     effective.preview_platform, effective.preview_platform_version, effective.preview_architecture,
                     effective.canvas_readback, effective.webgl_debug_info, effective.hardware_reporting),
                )
            except sqlite3.IntegrityError as exc:
                raise HTTPException(409, detail={"code": "PROFILE_NAME_EXISTS", "message": "环境名称已存在"}) from exc
            user_data_dir.mkdir(mode=0o700)
            cleanup.callback(user_data_dir.rmdir)
        cleanup.pop_all()
    if effective.platform_credentials:
        try:
            secret_vault.sync_profile_platform_credentials(
                profile_id, effective.name.strip(), effective.platform_credentials
            )
        except (ValueError, social_accounts.TOTPError) as exc:
            raise HTTPException(422, detail={"code": "INVALID_SOCIAL_ACCOUNT", "message": str(exc)}) from exc
    with db.session() as conn:  # always write a row so the one-time inference never overrides this choice
        _set_profile_module(conn, profile_id, _normalize_modules(effective.modules, effective.module))
        next_ord = int(conn.execute("SELECT COALESCE(MAX(sort_order), 0) + 1 FROM profiles").fetchone()[0])
        conn.execute("UPDATE profiles SET sort_order=? WHERE id=?", (next_ord, profile_id))
    db.log("profile.create", profile_id, {"name": effective.name})
    return {"data": serialize_profile(get_profile_row(profile_id))}


@app.get("/api/v1/profiles/{profile_id}")
def get_profile(profile_id: str):
    return {"data": serialize_profile(get_profile_row(profile_id))}


@app.patch("/api/v1/profiles/{profile_id}")
def update_profile(profile_id: str, payload: ProfileUpdate):
    team_access.require_editable(profile_id)
    row = get_profile_row(profile_id)
    provided = payload.model_dump(exclude_unset=True)
    if "engine" in provided and provided["engine"] != row["engine"]:
        raise HTTPException(409, detail={"code": "ENGINE_IMMUTABLE", "message": "环境创建后不能更换内核"})
    policy_fields = (
        "chromium_version", "media_capture", "geolocation", "geolocation_latitude",
        "geolocation_longitude", "geolocation_accuracy", "webrtc_policy",
        "webgl_debug_info", "canvas_readback", "hardware_reporting",
    )
    window = payload
    if provided.keys() & set(policy_fields):
        window = payload.model_copy(update={key: row[key] for key in policy_fields if key not in provided})
    effective_startup_page = provided.get("startup_page", row["startup_page"])
    effective_startup_urls = (
        provided["startup_urls"]
        if "startup_urls" in provided and provided["startup_urls"] is not None
        else json.loads(row["startup_urls"] or "[]")
    )
    if effective_startup_page == "custom" and not effective_startup_urls:
        raise HTTPException(422, detail={"code": "INVALID_STARTUP_URLS", "message": "自定义启动页模式请至少填写一个网址"})
    _check_engine_options(row["engine"], provided.get("local_fonts", row["local_fonts"]),
                          provided.get("fingerprint"), window)
    if "os" in provided and provided["os"] != "native":
        raise HTTPException(422, detail={"code": "ENGINE_OPTIONS", "message": "Chromium 使用本机操作系统"})
    fields: dict[str, Any] = {}
    runtime_fields = ("chromium_version", "chromium_user_agent", "chromium_js_heap_mb", "chromium_mute_audio", "chromium_renderer_limit",
                      "chromium_hardware_concurrency", "chromium_device_memory",
                      "local_fonts", "media_capture", "geolocation", "geolocation_latitude", "geolocation_longitude", "geolocation_accuracy", "webrtc_policy",
                      "canvas_readback", "webgl_debug_info", "hardware_reporting",
                      "browser_language", "browser_timezone", "browser_window_size", "chromium_screen", "chromium_platform", "chromium_webgl",
                      "chromium_canvas_noise", "chromium_audio_noise",
                      "preview_platform", "preview_platform_version", "preview_architecture")
    for key in runtime_fields:
        if key in provided and provided[key] != row[key]:
            fields[key] = provided[key]
    for key in ("name", "group_id", "proxy_id", "remark", "os", "headless", "startup_page", "block_images"):
        if key in provided:
            value = provided[key]
            if key in ("group_id", "proxy_id") and value == "":
                value = None
            fields[key] = value
    if fields.get("proxy_id") and "webrtc_policy" not in provided and row["webrtc_policy"] == "standard":
        fields["webrtc_policy"] = "proxy"
    row_locale_auto = int(row["locale_auto"]) if "locale_auto" in row.keys() and row["locale_auto"] is not None else 1
    if "browser_timezone" in fields or "browser_language" in fields:
        next_tz = fields.get("browser_timezone", row["browser_timezone"]) or ""
        next_lang = fields.get("browser_language", row["browser_language"]) or ""
        fields["locale_auto"] = 1 if (not next_tz and not next_lang) else 0
    elif "proxy_id" in fields and fields["proxy_id"] != row["proxy_id"] and row_locale_auto == 1:
        if fields["proxy_id"]:
            with db.session() as conn:
                p_geo = conn.execute("SELECT timezone, country FROM proxies WHERE id=?", (fields["proxy_id"],)).fetchone()
            if p_geo is not None:
                fields["browser_timezone"] = p_geo["timezone"] or ""
                fields["browser_language"] = geoip.locale_for_country(p_geo["country"]) or ""
        else:
            fields["browser_timezone"] = ""
            fields["browser_language"] = ""
    if ("social_platforms" in provided and provided["social_platforms"] is not None) or (
        "social_platform" in provided and provided["social_platform"] is not None
    ):
        try:
            raw_sp = provided["social_platforms"] if provided.get("social_platforms") is not None else provided["social_platform"]
            fields["social_platform"] = social_accounts.normalize_platform(raw_sp)
        except ValueError as exc:
            raise HTTPException(422, detail={"code": "INVALID_SOCIAL_ACCOUNT", "message": str(exc)}) from exc
    if "account_username" in provided and provided["account_username"] is not None:
        fields["account_username"] = provided["account_username"].strip()
    if "account_password" in provided and provided["account_password"] is not None:
        raw_pwd = provided["account_password"]
        fields["account_password"] = (encrypt(raw_pwd) or "") if raw_pwd else ""
    if "totp_secret" in provided and provided["totp_secret"] is not None:
        raw_totp = provided["totp_secret"].strip()
        if raw_totp:
            try:
                social_accounts.parse_totp_input(raw_totp)
            except social_accounts.TOTPError as exc:
                raise HTTPException(422, detail={"code": "INVALID_TOTP_SECRET", "message": str(exc)}) from exc
            fields["totp_secret"] = encrypt(raw_totp) or ""
        else:
            fields["totp_secret"] = ""
    if "startup_urls" in provided and payload.startup_urls is not None:
        fields["startup_urls"] = json.dumps(payload.startup_urls, ensure_ascii=False)
    if "tags" in provided and payload.tags is not None:
        fields["tags"] = json.dumps(payload.tags, ensure_ascii=False)
    if payload.fingerprint is not None:
        if row["status"] == "running":
            raise HTTPException(
                409, detail={"code": "PROFILE_RUNNING", "message": "运行中的环境不能修改指纹"}
            )
        fields["fingerprint"] = json.dumps(payload.fingerprint, ensure_ascii=False)
    has_plat_creds = "platform_credentials" in provided and payload.platform_credentials is not None
    if has_plat_creds:
        try:
            for item in payload.platform_credentials or []:
                if isinstance(item, dict) and str(item.get("totp_secret") or "").strip():
                    social_accounts.parse_totp_input(str(item["totp_secret"]))
        except (ValueError, social_accounts.TOTPError) as exc:
            raise HTTPException(422, detail={"code": "INVALID_TOTP_SECRET", "message": str(exc)}) from exc

    module_changed = (
        ("modules" in provided and provided["modules"] is not None)
        or ("module" in provided and provided["module"] is not None)
    )
    if module_changed:
        with db.session() as conn:
            _set_profile_module(conn, profile_id, _normalize_modules(provided.get("modules"), provided.get("module")))
    if not fields and not has_plat_creds:
        if module_changed:
            db.log("profile.update", profile_id, {"fields": ["module"]})
        return {"data": serialize_profile(get_profile_row(profile_id))}

    if fields:
        fields["updated_at"] = db.now()
        assignments = ", ".join(f"{key}=?" for key in fields)
        try:
            with db.session() as conn:
                conn.execute("BEGIN IMMEDIATE")
                needs_stopped_profile = bool(fields.keys() & set(runtime_fields))
                if "proxy_id" in fields:
                    if fields["proxy_id"]:
                        _check_chromium_proxy(conn, fields["proxy_id"])
                    current = conn.execute("SELECT proxy_id FROM profiles WHERE id=?", (profile_id,)).fetchone()
                    if current and current["proxy_id"] != fields["proxy_id"]:
                        needs_stopped_profile = True
                if needs_stopped_profile and launcher._active_session(conn, profile_id):
                    raise HTTPException(409, detail={"code": "PROFILE_RUNNING", "message": "请先关闭环境再修改内核设置"})
                where = "id=?"
                expected = [profile_id]
                if fields.keys() & set(policy_fields):
                    for key in policy_fields:
                        if row[key] is None:
                            where += f" AND {key} IS NULL"
                        else:
                            where += f" AND {key}=?"
                            expected.append(row[key])
                if conn.execute(f"UPDATE profiles SET {assignments} WHERE {where}",
                                (*fields.values(), *expected)).rowcount == 0:
                    raise HTTPException(409, detail={"code": "PROFILE_CHANGED", "message": "环境设置已变更，请刷新后重试。"})
        except sqlite3.IntegrityError:
            raise HTTPException(409, detail={"code": "PROFILE_NAME_EXISTS", "message": "环境名称已存在"})

    if has_plat_creds:
        eff_name = str(fields.get("name") or row["name"]).strip()
        secret_vault.sync_profile_platform_credentials(
            profile_id, eff_name, payload.platform_credentials or []
        )
    db.log("profile.update", profile_id, {"fields": list(fields) + (["platform_credentials"] if has_plat_creds else []) + (["module"] if module_changed else [])})
    return {"data": serialize_profile(get_profile_row(profile_id))}


@app.post("/api/v1/profiles/{profile_id}/randomize-chromium")
def randomize_chromium_profile(
    profile_id: str,
    payload: ChromiumPresetRequest = Body(default_factory=ChromiumPresetRequest),
):
    team_access.require_editable(profile_id)
    row = get_profile_row(profile_id)
    px_country = ""
    px_timezone = ""
    bound_proxy_id = payload.proxy_id or row["proxy_id"]
    if bound_proxy_id:
        with db.session() as conn:
            p_geo = conn.execute("SELECT country, timezone FROM proxies WHERE id=?", (bound_proxy_id,)).fetchone()
        if p_geo is not None:
            px_country = p_geo["country"] or ""
            px_timezone = p_geo["timezone"] or ""
    try:
        preset = chromium_presets.generate_chromium_preset(
            payload.os_family,
            chromium_version=row["chromium_version"],
            seed=payload.seed,
            proxy_country=px_country,
            proxy_timezone=px_timezone,
        )
    except ValueError as exc:
        raise HTTPException(422, detail={"code": "INVALID_PRESET_REQUEST", "message": str(exc)}) from exc
    with db.session() as conn:
        conn.execute("BEGIN IMMEDIATE")
        if row["status"] == "running" or launcher._active_session(conn, profile_id):
            raise HTTPException(409, detail={"code": "PROFILE_RUNNING", "message": "请先关闭环境再重新生成画像"})
        next_locale_auto = 1 if (px_country or px_timezone) else 0
        conn.execute(
            "UPDATE profiles SET chromium_platform=?, chromium_user_agent=?, chromium_webgl=?, "
            "chromium_screen=?, browser_window_size=?, browser_language=?, browser_timezone=?, locale_auto=?, "
            "chromium_hardware_concurrency=?, chromium_device_memory=?, chromium_canvas_noise=?, "
            "chromium_audio_noise=?, geolocation=?, webrtc_policy=?, updated_at=? WHERE id=?",
            (
                preset["chromium_platform"],
                preset["chromium_user_agent"],
                preset["chromium_webgl"],
                preset["chromium_screen"],
                preset["browser_window_size"],
                preset["browser_language"],
                preset["browser_timezone"],
                next_locale_auto,
                preset["chromium_hardware_concurrency"],
                preset["chromium_device_memory"],
                int(preset["chromium_canvas_noise"]),
                int(preset["chromium_audio_noise"]),
                preset["geolocation"],
                preset["webrtc_policy"],
                db.now(),
                profile_id,
            ),
        )
    db.log("profile.randomize_chromium", profile_id, {"template": preset["template_label"]})
    return {"data": serialize_profile(get_profile_row(profile_id))}


@app.post("/api/v1/profiles/{profile_id}/reset-fingerprint")
def reset_fingerprint(
    profile_id: str,
    payload: ChromiumPresetRequest = Body(default_factory=ChromiumPresetRequest),
):
    """重新生成 Moltskin Chromium 自洽指纹画像（Cookie 与登录态保留）。"""
    team_access.require_editable(profile_id)
    return randomize_chromium_profile(profile_id, payload)


@app.get("/api/v1/trash/profiles")
def list_trashed_profiles():
    return {"data": recycle.list_profiles()}


@app.post("/api/v1/profiles/{profile_id}/trash")
def trash_profile(profile_id: str):
    team_access.require_editable(profile_id)
    return {"data": recycle.archive(profile_id)}


@app.post("/api/v1/trash/profiles/{profile_id}/restore")
def restore_trashed_profile(profile_id: str):
    recycle.restore(profile_id)
    return {"data": serialize_profile(get_profile_row(profile_id))}


@app.delete("/api/v1/trash/profiles/{profile_id}")
def purge_trashed_profile(profile_id: str):
    recycle.purge(profile_id)
    return {"data": {"id": profile_id, "deleted": True}}


@app.delete("/api/v1/profiles/{profile_id}")
def delete_profile(profile_id: str, delete_data: bool = False):
    team_access.require_editable(profile_id)
    with db.session() as conn:
        conn.execute("BEGIN IMMEDIATE")
        directory = recycle.remove_profile_record(conn, profile_id, delete_data)
    if directory is not None:
        shutil.rmtree(directory, ignore_errors=True)
    db.log("profile.delete", profile_id, {"delete_data": delete_data})
    return {"data": {"id": profile_id, "deleted": True}}


class DuplicateRequest(BaseModel):
    # Data to copy into the new profile in addition to its configuration; see state_sync.SYNC_PARTS.
    parts: list[str] = Field(default_factory=list)


@app.post("/api/v1/profiles/{profile_id}/duplicate")
def duplicate_profile(profile_id: str, payload: DuplicateRequest | None = None):
    team_access.require_editable(profile_id)
    parts: list[str] = []
    if payload is not None and payload.parts:
        try:
            parts = state_sync.parse_parts(payload.parts)
        except state_sync.StateSyncError as exc:
            raise HTTPException(exc.status, detail={"code": exc.code, "message": exc.message}) from exc
    new_profile_id = new_id("pf")
    reserved = [new_profile_id] + ([profile_id] if state_sync.needs_stopped_source(parts) else [])
    try:
        with launcher.reserve_profiles_for_data(reserved):
            created = _create_duplicate(profile_id, new_profile_id)
            if parts:
                _copy_duplicate_data(profile_id, new_profile_id, parts)
    except launcher.LaunchError as exc:
        raise HTTPException(exc.status, detail={"code": exc.code, "message": exc.message}) from exc
    db.log("profile.duplicate", new_profile_id, {"from": profile_id, "parts": parts})
    return {"data": created}


def _copy_duplicate_data(profile_id: str, new_profile_id: str, parts: list[str]) -> None:
    """Copy data into a fresh duplicate, removing the duplicate again if the copy fails."""
    try:
        state_sync.sync_pair(profile_id, new_profile_id, parts)
    except (state_sync.StateSyncError, cookie_store.CookieImportError, OSError) as exc:
        with db.session() as conn:
            conn.execute("BEGIN IMMEDIATE")
            directory = recycle.remove_profile_record(conn, new_profile_id, True)
        if directory is not None:
            shutil.rmtree(directory, ignore_errors=True)
        if isinstance(exc, state_sync.StateSyncError):
            raise HTTPException(exc.status, detail={"code": exc.code, "message": exc.message}) from exc
        if isinstance(exc, cookie_store.CookieImportError):
            raise
        raise HTTPException(500, detail={"code": "COPY_FAILED", "message": f"复制环境数据失败：{exc}"}) from exc


def _create_duplicate(profile_id: str, new_profile_id: str) -> dict:
    user_data_dir = config.PROFILES_DIR / new_profile_id
    ts = db.now()
    with ExitStack() as cleanup:
        with db.session() as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute("SELECT * FROM profiles WHERE id=?", (profile_id,)).fetchone()
            if row is None:
                raise HTTPException(404, detail={"code": "PROFILE_NOT_FOUND", "message": "环境不存在"})
            name = db.available_profile_name(conn, row["name"], " 副本")
            conn.execute(
                "INSERT INTO profiles(id, name, group_id, proxy_id, tags, remark, os, "
                "fingerprint, user_data_dir, headless, status, created_at, updated_at, engine, chromium_version, local_fonts, media_capture, "
                "geolocation, geolocation_latitude, geolocation_longitude, geolocation_accuracy, webrtc_policy, "
                "startup_page, startup_urls, block_images, chromium_js_heap_mb, chromium_mute_audio, chromium_renderer_limit, "
                "chromium_hardware_concurrency, chromium_device_memory, "
                "browser_language, browser_timezone, browser_window_size, chromium_screen, chromium_platform, chromium_webgl, chromium_canvas_noise, chromium_audio_noise, chromium_user_agent, "
                "preview_platform, preview_platform_version, preview_architecture, canvas_readback, webgl_debug_info, hardware_reporting) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'ready', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (new_profile_id, name, row["group_id"], row["proxy_id"], row["tags"], row["remark"], "native",
                 "{}", str(user_data_dir), row["headless"], ts, ts,
                 "chromium", row["chromium_version"], row["local_fonts"], row["media_capture"], row["geolocation"],
                 row["geolocation_latitude"], row["geolocation_longitude"], row["geolocation_accuracy"], row["webrtc_policy"],
                 row["startup_page"], row["startup_urls"], row["block_images"], row["chromium_js_heap_mb"], row["chromium_mute_audio"],
                 row["chromium_renderer_limit"], row["chromium_hardware_concurrency"], row["chromium_device_memory"],
                 row["browser_language"], row["browser_timezone"], row["browser_window_size"],
                 row["chromium_screen"], row["chromium_platform"], row["chromium_webgl"], row["chromium_canvas_noise"], row["chromium_audio_noise"], row["chromium_user_agent"], row["preview_platform"], row["preview_platform_version"], row["preview_architecture"],
                 row["canvas_readback"], row["webgl_debug_info"], row["hardware_reporting"]),
            )
            user_data_dir.mkdir(mode=0o700)
            cleanup.callback(user_data_dir.rmdir)
        cleanup.pop_all()
    with db.session() as conn:
        src = conn.execute("SELECT module FROM profile_modules WHERE profile_id=?", (profile_id,)).fetchone()
        _set_profile_module(conn, new_profile_id, src["module"] if src else "")
        next_ord = int(conn.execute("SELECT COALESCE(MAX(sort_order), 0) + 1 FROM profiles").fetchone()[0])
        conn.execute("UPDATE profiles SET sort_order=? WHERE id=?", (next_ord, new_profile_id))
    return serialize_profile(get_profile_row(new_profile_id))


@app.post("/api/v1/profiles/reorder")
def reorder_profiles(payload: ProfileReorderRequest):
    """Persist custom display order (序号) for profiles; supports reordering either all or a visible subset."""
    with db.session() as conn:
        rows = conn.execute(
            "SELECT id FROM profiles "
            "ORDER BY CASE WHEN sort_order > 0 THEN 0 ELSE 1 END, sort_order ASC, created_at ASC, id ASC"
        ).fetchall()
        current_order = [str(r["id"]) for r in rows]
        existing_set = set(current_order)
        requested: list[str] = []
        seen: set[str] = set()
        for pid in payload.ids:
            pid_s = str(pid).strip()
            if pid_s in existing_set and pid_s not in seen:
                seen.add(pid_s)
                requested.append(pid_s)
        if not requested:
            return {"data": {"order": current_order}}
        # Replace only the slots occupied by `requested` so filtered/paginated drags keep other rows in place.
        req_set = set(requested)
        req_iter = iter(requested)
        new_order = [next(req_iter) if pid in req_set else pid for pid in current_order]
        for idx, pid in enumerate(new_order, start=1):
            conn.execute("UPDATE profiles SET sort_order=? WHERE id=?", (idx, pid))
    db.log("profile.reorder", None, {"count": len(requested)})
    return {"data": {"order": new_order}}


@app.post("/api/v1/profiles/batch")
def batch_profiles(payload: BatchRequest):
    if len(payload.ids) > 500:
        raise HTTPException(422, detail={"code": "BATCH_TOO_LARGE", "message": "一次最多操作 500 个环境"})
    action = payload.action
    if action not in ("launch", "stop", "delete", "trash", "move", "module", "tag"):
        raise HTTPException(422, detail={"code": "INVALID_ACTION", "message": "不支持的操作"})

    results: list[dict[str, Any]] = []
    ids = list(payload.ids)
    if action not in ("launch", "stop"):
        restricted = team_access.use_only_ids(ids)
        results.extend(
            {"id": profile_id, "ok": False,
             "error": {"code": "PROFILE_USE_ONLY", "message": team_access.USE_ONLY_MESSAGE}}
            for profile_id in ids if profile_id in restricted
        )
        ids = [profile_id for profile_id in ids if profile_id not in restricted]

    if action == "launch":
        workers = max(1, int(db.get_setting("batch_concurrency", 5)))

        def run(profile_id: str) -> dict[str, Any]:
            try:
                launcher.launch(profile_id)
                return {"id": profile_id, "ok": True}
            except launcher.LaunchError as exc:
                return {"id": profile_id, "ok": False, "error": {"code": exc.code, "message": exc.message}}
            except Exception as exc:  # noqa: BLE001
                return {"id": profile_id, "ok": False, "error": {"code": "INTERNAL", "message": str(exc)}}

        with ThreadPoolExecutor(max_workers=workers) as pool:
            results = list(pool.map(run, ids))

    elif action == "stop":
        for profile_id in ids:
            with db.session() as conn:
                session = conn.execute(
                    "SELECT id FROM sessions WHERE profile_id=? AND state IN ('starting','running','stopping') "
                    "ORDER BY started_at DESC LIMIT 1",
                    (profile_id,),
                ).fetchone()
            if session is None:
                results.append({"id": profile_id, "ok": False,
                                "error": {"code": "NOT_RUNNING", "message": "该环境未在运行"}})
                continue
            try:
                launcher.stop(session["id"])
                results.append({"id": profile_id, "ok": True})
            except launcher.LaunchError as exc:
                results.append({"id": profile_id, "ok": False,
                                "error": {"code": exc.code, "message": exc.message}})

    elif action == "move":
        target_gid = (payload.group_id or "").strip() or None
        with db.session() as conn:
            if target_gid and not conn.execute("SELECT 1 FROM groups WHERE id=?", (target_gid,)).fetchone():
                raise HTTPException(404, detail={"code": "GROUP_NOT_FOUND", "message": "目标分组不存在"})
            for profile_id in ids:
                conn.execute(
                    "UPDATE profiles SET group_id=?, updated_at=? WHERE id=?",
                    (target_gid, db.now(), profile_id),
                )
                results.append({"id": profile_id, "ok": True})

    elif action == "module":
        target_module = _normalize_modules(payload.modules, payload.module)
        with db.session() as conn:
            for profile_id in ids:
                _set_profile_module(conn, profile_id, target_module)
                results.append({"id": profile_id, "ok": True})

    elif action == "tag":
        with db.session() as conn:
            for profile_id in ids:
                conn.execute(
                    "UPDATE profiles SET tags=?, updated_at=? WHERE id=?",
                    (json.dumps(payload.tags or [], ensure_ascii=False), db.now(), profile_id),
                )
                results.append({"id": profile_id, "ok": True})

    elif action == "trash":
        for profile_id in ids:
            try:
                recycle.archive(profile_id)
            except HTTPException as exc:
                results.append({"id": profile_id, "ok": False, "error": exc.detail})
            else:
                results.append({"id": profile_id, "ok": True})

    elif action == "delete":
        with db.session() as conn:
            conn.execute("BEGIN IMMEDIATE")
            for profile_id in ids:
                try:
                    directory = recycle.remove_profile_record(conn, profile_id, payload.delete_data)
                except HTTPException as exc:
                    results.append({"id": profile_id, "ok": False, "error": exc.detail})
                else:
                    if directory is not None:
                        shutil.rmtree(directory, ignore_errors=True)
                    results.append({"id": profile_id, "ok": True})

    db.log("profiles.batch", None, {"action": action, "count": len(payload.ids), "ok": sum(1 for r in results if r["ok"])})
    return {"data": {"results": results, "ok": sum(1 for r in results if r["ok"]), "failed": sum(1 for r in results if not r["ok"])}}


@app.post("/api/v1/profiles/{profile_id}/launch")
def launch_profile(profile_id: str, payload: dict[str, Any] | None = Body(default=None)):
    get_profile_row(profile_id)
    background = bool((payload or {}).get("background", False))
    try:
        result = launcher.launch(profile_id, background=background)
    except launcher.LaunchError as exc:
        raise_launch_error(exc)
    return {"data": result}


@app.post("/api/v1/profiles/{profile_id}/stop")
def stop_profile(profile_id: str):
    with db.session() as conn:
        row = conn.execute(
            "SELECT * FROM sessions WHERE profile_id=? AND state IN ('starting','running','stopping') "
            "ORDER BY started_at DESC LIMIT 1",
            (profile_id,),
        ).fetchone()
    if row is None:
        raise HTTPException(409, detail={"code": "NOT_RUNNING", "message": "该环境未在运行"})
    live_view.live_manager.stop(profile_id)
    try:
        result = launcher.stop(row["id"])
    except launcher.LaunchError as exc:
        raise_launch_error(exc)
    return {"data": result}


@app.get("/api/v1/profiles/{profile_id}/status")
def profile_status(profile_id: str):
    try:
        return {"data": launcher.status(profile_id)}
    except launcher.LaunchError as exc:
        raise_launch_error(exc)


def _ua_os(user_agent: str) -> str | None:
    ua = user_agent or ""
    if "Windows" in ua:
        return "windows"
    if "Macintosh" in ua or "Mac OS X" in ua:
        return "macos"
    if "Linux" in ua or "X11" in ua:
        return "linux"
    return None


def _runtime_checks(preview: dict, values: dict) -> list[dict]:
    fields = (
        ("user_agent", "User-Agent"), ("platform", "平台"), ("hardware_concurrency", "CPU 核数"),
        ("screen", "屏幕尺寸"), ("color_depth", "色深"), ("webgl_vendor", "WebGL 厂商"),
        ("webgl_renderer", "WebGL 渲染器"),
    )
    checks = []
    for key, name in fields:
        expected, observed = preview.get(key), values.get(key)
        if expected in (None, "") or observed in (None, ""):
            status, ok = "unverified", None
        elif str(expected) == str(observed):
            status, ok = "match", True
        else:
            status, ok = "mismatch", False
        checks.append({
            "name": name, "source": "runtime", "status": status, "ok": ok,
            "expected": expected, "observed": observed,
            "detail": f"预设 {expected if expected not in (None, '') else '—'} / "
                      f"实测 {observed if observed not in (None, '') else '未取得'}",
        })
    return checks


@app.post("/api/v1/profiles/{profile_id}/verify")
def verify_profile(profile_id: str):
    row = get_profile_row(profile_id)
    preview = chromium_fingerprint_preview(row)
    sample = observation.read_current(row)
    if sample is None and row["status"] == "running" and row["last_session_id"]:
        try:
            profile_dir = config.stored_profile_directory(row["id"], row["user_data_dir"])
            sample = observation.capture_chromium(profile_dir, row, row["last_session_id"], timeout=3.0)
        except Exception:  # noqa: BLE001
            sample = None
    checks = _runtime_checks(preview or {}, sample["values"] if sample else {})
    warnings: list[str] = []

    if preview:
        if preview.get("user_agent"):
            ua_os = _ua_os(preview["user_agent"])
            ok = ua_os == preview["os"]
            checks.append({
                "name": "系统 / UA",
                "source": "configuration",
                "ok": ok,
                "detail": f"画像系统 {preview['os']}，UA 系统为 {ua_os or '未知'}",
            })
            if not ok:
                warnings.append("自定义 UA 与平台画像系统不一致")
        else:
            checks.append({
                "name": "系统 / UA",
                "source": "configuration",
                "ok": True,
                "detail": f"画像系统 {preview['os']}（使用内核默认 UA）",
            })
    else:
        checks.append({"name": "指纹", "source": "configuration", "ok": False, "detail": "尚未配置自洽指纹画像"})
        warnings.append("尚未配置自洽指纹画像")

    proxy_result = None
    if not row["proxy_id"]:
        checks.append({"name": "代理", "source": "configuration", "ok": False, "detail": "环境未绑定代理"})
        warnings.append("环境未绑定代理")
    else:
        with db.session() as conn:
            proxy = conn.execute("SELECT * FROM proxies WHERE id=?", (row["proxy_id"],)).fetchone()
        if proxy is None:
            checks.append({"name": "代理", "source": "configuration", "ok": False, "detail": "代理记录不存在"})
            warnings.append("绑定的代理不存在")
        else:
            proxy_result = proxy_checker.check_and_save(dict(proxy))
            ok = proxy_result["status"] not in ("failed", "mismatch")
            detail = (
                f"{proxy_result.get('exit_ip')} · {proxy_result.get('country') or '?'} · "
                f"{proxy_result.get('latency_ms') or '?'}ms"
                if ok else f"不可用：{proxy_result.get('error') or proxy_result['status']}"
            )
            checks.append({"name": "代理连通", "source": "proxy", "ok": ok, "detail": detail})
            if not ok:
                warnings.append(f"代理不可用：{proxy_result.get('error') or proxy_result['status']}")

            explicit_tz = row["browser_timezone"] or ""
            proxy_tz = proxy_result.get("timezone")
            if explicit_tz and proxy_tz and explicit_tz != proxy_tz:
                checks.append({"name": "时区", "source": "proxy", "ok": False,
                               "detail": f"手动 {explicit_tz} / 代理 {proxy_tz}"})
                warnings.append("手动设置的时区与代理出口不一致")
            elif proxy_tz:
                checks.append({"name": "时区", "source": "proxy", "ok": True, "detail": f"代理出口时区 {proxy_tz}"})

            if proxy_result.get("locale"):
                checks.append({"name": "国家 / 语言", "source": "proxy", "ok": True,
                               "detail": f"{proxy_result.get('country') or '?'} · {proxy_result['locale']}"})

    ok = all(bool(check["ok"]) for check in checks)
    return {
        "data": {
            "profile_id": profile_id,
            "ok": ok,
            "measured_at": sample["measured_at"] if sample else None,
            "checks": checks,
            "warnings": warnings,
            "preview": preview,
            "proxy": proxy_result,
        }
    }


@app.post("/api/v1/profiles/{profile_id}/self-test")
def self_test(profile_id: str):
    with recycle.reserve_profile(profile_id):
        row = get_profile_row(profile_id)
        if row["status"] == "running":
            raise HTTPException(409, detail={"code": "PROFILE_RUNNING", "message": "请先关闭环境再运行自检"})
        proxy = None
        if row["proxy_id"]:
            with db.session() as conn:
                proxy_row = conn.execute("SELECT * FROM proxies WHERE id=?", (row["proxy_id"],)).fetchone()
            proxy = dict(proxy_row) if proxy_row else None
        try:
            result = selftest.run(dict(row), proxy)
        except Exception as exc:  # noqa: BLE001
            raise HTTPException(500, detail={"code": "SELF_TEST_FAILED", "message": str(exc)})
        db.log("profile.selftest", profile_id, {"image": result["image"]})
        return {"data": {**result, "image_url": f"/selftest/{result['image']}"}}


@app.get("/selftest/{name}")
def selftest_file(name: str):
    if "/" in name or ".." in name:
        raise HTTPException(404, detail={"code": "NOT_FOUND", "message": "文件不存在"})
    path = config.SELFTEST_DIR / name
    if not path.is_file():
        raise HTTPException(404, detail={"code": "NOT_FOUND", "message": "文件不存在"})
    media = "image/png" if name.endswith(".png") else "application/json"
    return FileResponse(path, media_type=media)


# ---------------------------------------------------------------------------
# 页面级控制（运行中的 Chromium 会话）
# ---------------------------------------------------------------------------


def _running_chromium_dir(profile_id: str) -> Path:
    launcher.reap_stale()
    row = get_profile_row(profile_id)
    with db.session() as conn:
        session = launcher._active_session(conn, profile_id)
    if session is None or session["state"] != "running":
        raise HTTPException(
            409, detail={"code": "NOT_RUNNING", "message": "该环境尚未启动，请先启动环境"}
        )
    try:
        return config.stored_profile_directory(row["id"], row["user_data_dir"])
    except (ValueError, OSError, RuntimeError) as exc:
        raise HTTPException(
            409, detail={"code": "INVALID_PROFILE_DIRECTORY", "message": "环境目录异常"}
        ) from exc


def _raise_cdp_error(exc: cdp.CDPError):
    raise HTTPException(exc.status, detail={"code": exc.code, "message": exc.message}) from exc


_SAFE_CACHE_RELPATHS = (
    ("Default", "Cache"),
    ("Default", "Code Cache"),
    ("Default", "GPUCache"),
    ("Default", "DawnGraphiteCache"),
    ("Default", "DawnWebGPUCache"),
    ("ShaderCache",),
    ("GrShaderCache",),
    ("GraphiteDawnCache",),
)


def _dir_size_bytes(path: Path) -> int:
    total = 0
    try:
        for root, _dirs, files in os.walk(path):
            for fname in files:
                try:
                    total += (Path(root) / fname).stat().st_size
                except OSError:
                    pass
    except OSError:
        pass
    return total


@app.post("/api/v1/profiles/clear-cache")
def clear_profiles_cache(payload: dict[str, Any] | None = None):
    """Safely delete disposable Chromium disk caches for stopped profiles while preserving Cookies & logins."""
    body = payload or {}
    req_ids = body.get("profile_ids")
    target_ids = {str(x).strip() for x in req_ids if str(x).strip()} if isinstance(req_ids, list) and req_ids else None

    with db.session() as conn:
        rows = conn.execute("SELECT id, name, status, user_data_dir FROM profiles").fetchall()

    cleaned_profiles = 0
    skipped_running = 0
    freed_bytes = 0

    for r in rows:
        if target_ids is not None and r["id"] not in target_ids:
            continue
        if r["status"] in ("running", "starting"):
            skipped_running += 1
            continue
        udir = Path(r["user_data_dir"] or "")
        if not udir.is_dir():
            continue
        profile_freed = 0
        for rel in _SAFE_CACHE_RELPATHS:
            target_dir = udir.joinpath(*rel)
            if target_dir.is_dir():
                profile_freed += _dir_size_bytes(target_dir)
                shutil.rmtree(target_dir, ignore_errors=True)
        freed_bytes += profile_freed
        cleaned_profiles += 1

    db.log(
        "profiles.clear_cache",
        None,
        {"cleaned_profiles": cleaned_profiles, "skipped_running": skipped_running, "freed_bytes": freed_bytes},
    )
    return {
        "data": {
            "cleaned_profiles": cleaned_profiles,
            "skipped_running": skipped_running,
            "freed_bytes": freed_bytes,
            "freed_mb": round(freed_bytes / (1024 * 1024), 2),
        }
    }


# ---------------------------------------------------------------------------
# 模块化业务域 APIRouter（已拆至 moltskin/services/routers/）
# ---------------------------------------------------------------------------

from ..routers import ALL_ROUTERS as _MOLTSKIN_DOMAIN_ROUTERS

for _domain_router in _MOLTSKIN_DOMAIN_ROUTERS:
    app.include_router(_domain_router)

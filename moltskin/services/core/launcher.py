"""Launcher：Moltskin Chromium 环境进程的启动、停止、状态回收。"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
import signal
import sqlite3
import subprocess
import sys
from threading import Lock, Thread
import time

from platforms import current as host_platform

from . import (
    bookmarks_warmup, cdp, chromium, config, cookies as cookie_store, db, extensions, geoip, observation, open_tabs,
    profile_sqlite, social_accounts,
)
from .proxy_bridge import ProxyBridge, ProxyBridgeError
from .proxy_settings import chromium_proxy_server
from .secret_store import decrypt

ACTIVE_STATES = ("starting", "running", "stopping")
EXITED_STATES = ("stopped", "killed", "crashed")
_active_bridges: dict[str, ProxyBridge] = {}
# Profiles whose browser files are being copied. Guarded by _data_operation_lock and only
# changed inside a BEGIN IMMEDIATE transaction, the same one launch() uses to reserve.
_data_operation_ids: set[str] = set()
_data_operation_lock = Lock()

# Extension points for account sync, so the launcher does not depend on it.
# A launch hook runs before a profile starts and may raise LaunchError to refuse the launch.
launch_hooks: list[Callable[[str], None]] = []
# A session-end hook runs after a browser session has ended, on the monitor or reaper thread.
session_end_hooks: list[Callable[[str], None]] = []


def _close_bridge(session_id: str) -> None:
    bridge = _active_bridges.pop(session_id, None)
    if bridge is not None:
        bridge.close()


class LaunchError(Exception):
    def __init__(self, code: str, message: str, status: int = 409):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


def _pid_alive(pid: int | None) -> bool:
    return host_platform.pid_alive(pid)


SESSION_QUERY = (
    "SELECT s.*, p.engine, p.user_data_dir FROM sessions s "
    "JOIN profiles p ON p.id=s.profile_id "
)


def _session_alive(session) -> bool:
    if not _pid_alive(session["pid"]):
        return False
    try:
        return chromium.matches_process(Path(session["user_data_dir"]), session["pid"])
    except OSError as exc:
        raise LaunchError("PROCESS_CHECK_FAILED", "无法确认浏览器进程归属，请稍后重试", 503) from exc


def _active_session(conn, profile_id: str):
    placeholders = ",".join("?" for _ in ACTIVE_STATES)
    return conn.execute(
        SESSION_QUERY + f"WHERE s.profile_id=? AND s.state IN ({placeholders}) "
        "ORDER BY started_at DESC LIMIT 1",
        (profile_id, *ACTIVE_STATES),
    ).fetchone()


@contextmanager
def reserve_profiles_for_data(profile_ids: Iterable[str]) -> Iterator[None]:
    """Keep stopped profiles from launching while their browser files are read or rewritten.

    The check and the reservation happen inside BEGIN IMMEDIATE, which launch() also holds
    while it publishes a session, so a launch either sees the reservation or has already
    published an active session that this check rejects. IDs without a profile row yet
    (a copy being created) are reserved too.
    """
    ids = set(profile_ids)
    with db.session() as conn:
        conn.execute("BEGIN IMMEDIATE")
        for profile_id in sorted(ids):
            row = conn.execute("SELECT * FROM profiles WHERE id=?", (profile_id,)).fetchone()
            if row is None:
                continue
            if _active_session(conn, profile_id) or chromium.chromium_owns_directory(_chromium_directory(row)):
                raise LaunchError("PROFILE_RUNNING", f"请先关闭环境「{row['name']}」")
        with _data_operation_lock:
            if ids & _data_operation_ids:
                raise LaunchError("PROFILE_BUSY", "环境正在同步数据，请稍后重试")
            _data_operation_ids.update(ids)
    try:
        yield
    finally:
        with _data_operation_lock:
            _data_operation_ids.difference_update(ids)


def _finish_session(
    session_id: str,
    profile_id: str,
    state: str,
    code: str | None = None,
    message: str | None = None,
    *,
    observed_exit: bool = False,
) -> None:
    _close_bridge(session_id)
    if state in EXITED_STATES:
        _fold_sqlite_logs(session_id, profile_id)
    with db.session() as conn:
        changed = conn.execute(
            "UPDATE sessions SET state=?, error_code=?, error_message=?, ended_at=COALESCE(ended_at, ?) "
            "WHERE id=? AND (state IN ('starting','running','stopping') OR (? AND error_code='EXIT_UNCONFIRMED'))",
            (state, code, message, db.now(), session_id, observed_exit),
        )
        if not changed.rowcount:
            return
        profile_status = "ready" if state in ("stopped", "killed") else "crashed"
        conn.execute(
            "UPDATE profiles SET status=?, updated_at=? WHERE id=? AND last_session_id=?",
            (profile_status, db.now(), profile_id, session_id),
        )
    for hook in session_end_hooks:
        try:
            hook(profile_id)
        except Exception as exc:  # noqa: BLE001 - a hook must not break session cleanup; it is logged instead
            db.log("session.end_hook_failed", profile_id, {"hook": getattr(hook, "__qualname__", ""), "error": str(exc)})


def _fold_sqlite_logs(session_id: str, profile_id: str) -> None:
    """Checkpoint the exited browser's SQLite logs before the profile can be launched again.

    The session is still active here, so no new browser can open the profile meanwhile; once
    another caller has finished it, the profile may already be running again and is left alone.
    """
    with db.session() as conn:
        row = conn.execute(
            SESSION_QUERY + f"WHERE s.id=? AND s.state IN ({','.join('?' for _ in ACTIVE_STATES)})",
            (session_id, *ACTIVE_STATES),
        ).fetchone()
    if row is None:
        return
    try:
        result = profile_sqlite.checkpoint_logs(_chromium_directory({"id": profile_id, "user_data_dir": row["user_data_dir"]}))
    except (LaunchError, OSError) as exc:
        db.log("session.sqlite_checkpoint_failed", profile_id, {"error": str(exc)})
        return
    if result["failed"]:
        db.log("session.sqlite_checkpoint_failed", profile_id, {"databases": result["failed"]})


def _recover_exit(session, code: str, message: str) -> None:
    sid, profile_id = session["id"], session["profile_id"]
    if session["state"] == "stopping":
        _finish_session(sid, profile_id, "stopped")
    else:
        # A restarted service cannot wait() on a browser started by its predecessor.
        _finish_session(sid, profile_id, "stopped", "EXIT_UNCONFIRMED", "浏览器进程已退出，未取得退出码")


def _monitor(
    session_id: str,
    profile_id: str,
    proc: subprocess.Popen,
    _unused: Path | None = None,
) -> None:
    code = proc.wait()
    state = "stopped" if code in (0, -signal.SIGTERM) else "crashed"
    if code in (-getattr(signal, "SIGKILL", 9), -signal.SIGINT):
        with db.session() as conn:
            session = conn.execute("SELECT state FROM sessions WHERE id=?", (session_id,)).fetchone()
        if session and session["state"] == "stopping":
            state = "killed" if code == -getattr(signal, "SIGKILL", 9) else "stopped"
    elif sys.platform == "win32" and state == "crashed":
        # Windows reports TerminateProcess as a positive exit code. A browser
        # that only exits after stop() asked it to is a killed session, not a
        # crash; sessions that died while starting/running keep "crashed".
        with db.session() as conn:
            session = conn.execute("SELECT state FROM sessions WHERE id=?", (session_id,)).fetchone()
        if session and session["state"] == "stopping":
            state = "killed"
    _finish_session(
        session_id,
        profile_id,
        state,
        None,
        f"进程退出码 {code}" if state == "crashed" else None,
        observed_exit=True,
    )


def _enabled_extension_ids(conn, profile_id: str) -> list[str]:
    return [
        row["ext_id"]
        for row in conn.execute(
            "SELECT pe.ext_id FROM profile_extensions pe "
            "JOIN extensions e ON e.id = pe.ext_id "
            "WHERE pe.profile_id=? AND e.enabled=1 ORDER BY e.created_at ASC, pe.ext_id ASC",
            (profile_id,),
        ).fetchall()
    ]


def _chromium_directory(profile) -> Path:
    try:
        return config.stored_profile_directory(profile["id"], profile["user_data_dir"])
    except (ValueError, OSError, RuntimeError) as exc:
        raise LaunchError("INVALID_PROFILE_DIRECTORY", "环境目录异常，请检查数据目录。") from exc


def capture_frontmost_pid() -> int:
    """Capture the frontmost process PID (distinguishes the panel from profile windows)."""
    if sys.platform == "win32":
        from platforms.windows import foreground_pid

        return foreground_pid()
    if sys.platform != "darwin":
        return 0
    try:
        out = subprocess.check_output(
            [
                "osascript",
                "-l",
                "JavaScript",
                "-e",
                'ObjC.import("AppKit"); $.NSWorkspace.sharedWorkspace.frontmostApplication.processIdentifier',
            ],
            text=True,
            timeout=1.5,
            stderr=subprocess.DEVNULL,
        ).strip()
        return int(out) if out.isdigit() else 0
    except Exception:
        return 0


_objc_activate_fn = None


def _activate_windows_panel() -> bool:
    """Raise the Windows control panel window for its manager profile."""
    from platforms.windows import WindowsPlatform

    try:
        pid = WindowsPlatform().find_profile_process(config.DATA_DIR / "manager-desktop")
        if pid is None:
            return False
        from platforms.windows import bring_process_to_front

        return bring_process_to_front(pid, timeout=0.4)
    except OSError:
        return False


def activate_panel_window_fast() -> bool:
    """Activate the Moltskin desktop panel in-process (<45ms, zero subprocess)."""
    global _objc_activate_fn
    if sys.platform == "win32":
        return _activate_windows_panel()
    if sys.platform != "darwin":
        return False
    try:
        lock = config.DATA_DIR / "manager-desktop" / "SingletonLock"
        if not lock.is_symlink():
            return False
        pid_str = os.readlink(lock).rsplit("-", 1)[-1]
        if not pid_str.isdigit():
            return False
        panel_pid = int(pid_str)
        if _objc_activate_fn is None:
            import ctypes
            ctypes.cdll.LoadLibrary("/System/Library/Frameworks/AppKit.framework/AppKit")
            objc = ctypes.cdll.LoadLibrary("/usr/lib/libobjc.A.dylib")
            objc.objc_getClass.restype = ctypes.c_void_p
            objc.objc_getClass.argtypes = [ctypes.c_char_p]
            objc.sel_registerName.restype = ctypes.c_void_p
            objc.sel_registerName.argtypes = [ctypes.c_char_p]
            cls = objc.objc_getClass(b"NSRunningApplication")
            sel_pid = objc.sel_registerName(b"runningApplicationWithProcessIdentifier:")
            sel_act = objc.sel_registerName(b"activateWithOptions:")
            msg_pid = ctypes.CFUNCTYPE(ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int)(("objc_msgSend", objc))
            msg_act = ctypes.CFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_ulong)(("objc_msgSend", objc))

            def _do_activate(pid: int) -> bool:
                app = msg_pid(cls, sel_pid, pid)
                return bool(msg_act(app, sel_act, 3)) if app else False

            _objc_activate_fn = _do_activate
        return _objc_activate_fn(panel_pid)
    except Exception:
        return False


def restore_frontmost_pid(pid: int, delay: float = 0.0) -> None:
    """Re-activate the exact frontmost PID without Accessibility permissions."""
    if sys.platform == "win32":
        if pid <= 0:
            return
        try:
            if delay > 0:
                time.sleep(delay)
            from platforms.windows import bring_process_to_front

            bring_process_to_front(pid, timeout=0.4)
        except OSError:
            pass
        return
    if sys.platform != "darwin" or pid <= 0:
        return
    try:
        if delay > 0:
            time.sleep(delay)
        subprocess.run(
            [
                "osascript",
                "-l",
                "JavaScript",
                "-e",
                f'ObjC.import("AppKit"); const a = $.NSRunningApplication.runningApplicationWithProcessIdentifier({int(pid)}); if (a) a.activateWithOptions(3);',
            ],
            timeout=1.8,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
    except Exception:
        pass


def _clear_crash_exit_type(profile_dir: Path) -> None:
    """Prevent Chromium from reopening a duplicate crash-restore window when not restoring session."""
    prefs_path = profile_dir / "Default" / "Preferences"
    if not prefs_path.is_file():
        return
    try:
        data = json.loads(prefs_path.read_text(encoding="utf-8"))
        prof_cfg = data.get("profile")
        if isinstance(prof_cfg, dict) and prof_cfg.get("exit_type") == "Crashed":
            prof_cfg["exit_type"] = "Normal"
            prefs_path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass


def _resolve_profile_credentials(profile_id: str) -> tuple[str, str, str]:
    """Return `(username, password, totp_secret)` from profile fields or bound Vault item."""
    try:
        with db.session() as conn:
            row = conn.execute(
                "SELECT account_username, account_password, totp_secret FROM profiles WHERE id = ?",
                (profile_id,),
            ).fetchone()
            if row is None:
                return ("", "", "")
            u = str(row["account_username"] or "").strip()
            p = (decrypt(row["account_password"]) or "") if row["account_password"] else ""
            t = (decrypt(row["totp_secret"]) or "") if row["totp_secret"] else ""
            if u or p or t:
                return (u, p, t)
            try:
                vrow = conn.execute(
                    "SELECT username, password_enc, totp_secret_enc FROM vault_items WHERE profile_id = ? "
                    "ORDER BY updated_at DESC LIMIT 1",
                    (profile_id,),
                ).fetchone()
            except Exception:  # noqa: BLE001
                vrow = None
            if vrow is not None:
                vu = str(vrow["username"] or "").strip()
                vp = (decrypt(vrow["password_enc"]) or "") if vrow["password_enc"] else ""
                vt = (decrypt(vrow["totp_secret_enc"]) or "") if vrow["totp_secret_enc"] else ""
                return (vu, vp, vt)
    except Exception:  # noqa: BLE001
        pass
    return ("", "", "")


def _auto_autofill_watcher(profile_id: str, profile_dir: Path, proc: subprocess.Popen) -> None:
    """Automatically fill login/password/2FA inputs whenever a login form appears in the window."""
    from . import vault as secret_vault

    seen_keys: set[str] = set()
    delays = [1.8, 2.2, 3.0, 4.0]
    step = 0
    while proc.poll() is None:
        wait_s = delays[step] if step < len(delays) else 4.5
        step += 1
        time.sleep(wait_s)
        if proc.poll() is None:
            try:
                (u, p, t), plat_map = secret_vault.resolve_profile_credentials_map(profile_id)
            except Exception:  # noqa: BLE001
                u, p, t, plat_map = "", "", "", {}
        else:
            break
        if not (u or p or t or plat_map):
            if step >= len(delays):
                time.sleep(5.5)
            continue
        try:
            filled = social_accounts.auto_autofill_open_tabs(
                str(profile_dir),
                username=u,
                password=p,
                totp_secret=t,
                platform_credentials=plat_map,
                seen_keys=seen_keys,
            )
            if filled:
                db.log("profile.autofill", profile_id, {"filled": filled, "auto": True})
        except Exception:  # noqa: BLE001
            pass


def launch(profile_id: str, actor: str = "local", *, background: bool = False) -> dict:
    for hook in launch_hooks:
        hook(profile_id)
    with db.session() as conn:
        profile = conn.execute("SELECT * FROM profiles WHERE id=?", (profile_id,)).fetchone()
        if profile is None:
            raise LaunchError("PROFILE_NOT_FOUND", "环境不存在", 404)
        profile_dir = _chromium_directory(profile)
        planned_ext_ids = _enabled_extension_ids(conn, profile_id)
        seq_row = conn.execute(
            "SELECT COUNT(*) AS seq FROM profiles WHERE created_at < ? OR (created_at = ? AND id <= ?)",
            (profile["created_at"], profile["created_at"], profile_id),
        ).fetchone()
        window_seq = int(seq_row["seq"]) if seq_row and seq_row["seq"] else 1

        session = _active_session(conn, profile_id)
        if session:
            if _session_alive(session):
                raise LaunchError("PROFILE_LOCKED", "该环境正在运行", 409)
            _recover_exit(session, "STALE_SESSION", "上次会话已失效")

        proxy = None
        if profile["proxy_id"]:
            row = conn.execute("SELECT * FROM proxies WHERE id=?", (profile["proxy_id"],)).fetchone()
            if row is None:
                raise LaunchError("PROXY_FAILED", "绑定的代理不存在", 422)
            # 坏代理一定要拦：带着坏代理打开环境会直接暴露本机 IP
            if row["status"] in ("failed", "mismatch"):
                raise LaunchError("PROXY_FAILED", "代理不可用，请先重新检测", 422)
            if db.get_setting("require_proxy_ok", False) and row["status"] not in ("ok", "slow"):
                raise LaunchError(
                    "PROXY_UNCHECKED", "严格模式下代理必须先检测通过", 422
                )
            proxy = dict(row)
            proxy["_raw_password"] = row["password"]
            try:
                proxy["password"] = decrypt(proxy.get("password"))
            except ValueError as exc:
                raise LaunchError("PROXY_CREDENTIAL", str(exc), 422) from exc

        from . import ai_web_ops, ecommerce_ops
        ecommerce_ops.check_pre_launch_store_guard(conn, profile, proxy)
        ai_web_ops.check_pre_launch_ai_guard(conn, profile, proxy)

    from . import memory_governor
    memory_governor.ensure_capacity_for_launch(profile_id)

    session_id = f"ss_{os.urandom(6).hex()}"
    log_path = config.RUN_DIR / f"{session_id}.log"
    headless = config.FORCE_HEADLESS or bool(profile["headless"]) or bool(db.get_setting("headless", False))

    bridge = None
    try:
        if proxy and (proxy.get("username") or proxy.get("password")):
            bridge = ProxyBridge(proxy).start()
            _active_bridges[session_id] = bridge
            proxy_server = bridge.url
        else:
            proxy_server = chromium_proxy_server(proxy) if proxy else None
    except (ValueError, OSError, ProxyBridgeError) as exc:
        if bridge is not None:
            _close_bridge(session_id)
        raise LaunchError("INVALID_CHROMIUM_PROXY", f"无法建立本地代理桥：{exc}", 422) from exc

    effective_timezone = profile["browser_timezone"]
    effective_language = profile["browser_language"]
    if proxy:
        effective_timezone = effective_timezone or proxy.get("timezone") or ""
        effective_language = effective_language or geoip.locale_for_country(proxy.get("country"))

    geolocation_coords: tuple[float, float, float] | None = None
    if profile["geolocation"] == "custom":
        lat = profile["geolocation_latitude"]
        lon = profile["geolocation_longitude"]
        if lat is None or lon is None:
            _close_bridge(session_id)
            raise LaunchError("INVALID_GEOLOCATION", "自定义定位模式必须填写经度和纬度", 422)
        acc = float(profile["geolocation_accuracy"] or 25.0)
        geolocation_coords = (float(lat), float(lon), acc)
    elif profile["geolocation"] == "auto" and proxy:
        geolocation_coords = geoip.coordinates_for_profile_proxy(proxy, profile_id)

    webrtc_policy = profile["webrtc_policy"] or "standard"
    webrtc_public_ip = ""
    if webrtc_policy == "proxy" and proxy:
        candidate_ip = (proxy.get("exit_ip") or "").strip()
        if candidate_ip:
            webrtc_public_ip = candidate_ip
    startup_urls = json.loads(profile["startup_urls"] or "[]")
    hibernated_tabs_raw = json.loads(profile["hibernated_tabs"] or "[]") if profile["hibernated_at"] else []
    restored_hib_urls = [
        str(t.get("url")).strip()
        for t in hibernated_tabs_raw
        if isinstance(t, dict) and str(t.get("url") or "").strip().startswith(("http://", "https://"))
    ]
    # Tabs that came with a snapshot from another device reopen like hibernated ones.
    synced_tab_urls = [] if restored_hib_urls else open_tabs.pending_restore(profile_id)
    restored_hib_urls = restored_hib_urls or synced_tab_urls
    effective_custom_urls = (
        startup_urls
        if profile["startup_page"] == "custom"
        else restored_hib_urls
    )
    pending_session_cookies = cookie_store.read_pending_session_cookies(profile_dir)
    # Pending session cookies must be set before the pages load, and headless Chromium takes a
    # single start URL ("Multiple targets are not supported"); both open the pages over CDP.
    deferred_startup_urls = (
        list(effective_custom_urls)
        if effective_custom_urls and (pending_session_cookies or (headless and len(effective_custom_urls) > 1))
        else []
    )

    try:
        front_pid = capture_frontmost_pid() if (background and not headless) else 0
        process_env = chromium.launch_environment(effective_timezone)
        store_gate_active = (
            not headless
            and not restored_hib_urls
            and config.OPEN_MANAGER
            and ecommerce_ops.should_open_store_gate_by_id(profile_id)
        )
        open_workbench = store_gate_active or (
            not headless
            and not restored_hib_urls
            and config.OPEN_MANAGER
            and profile["startup_page"] == "default"
            and db.get_setting("open_manager_on_launch", True)
        )
        workbench_button_url = chromium.workbench_url(session_id)
        command, browser_version = chromium.prepare_launch(
            profile_dir,
            profile["local_fonts"],
            headless,
            chromium_version=profile["chromium_version"],
            chromium_user_agent=profile["chromium_user_agent"],
            proxy_server=proxy_server,
            open_dashboard=config.OPEN_MANAGER and profile["startup_page"] == "dashboard",
            workbench_session=session_id if open_workbench else None,
            workbench_button_url=workbench_button_url,
            block_images=bool(profile["block_images"]),
            chromium_js_heap_mb=profile["chromium_js_heap_mb"],
            chromium_mute_audio=bool(profile["chromium_mute_audio"]),
            chromium_renderer_limit=profile["chromium_renderer_limit"],
            media_capture=profile["media_capture"],
            geolocation=profile["geolocation"],
            hardware_reporting=profile["hardware_reporting"],
            canvas_readback=profile["canvas_readback"],
            webgl_debug_info=profile["webgl_debug_info"],
            browser_language=effective_language,
            browser_window_size=profile["browser_window_size"],
            chromium_screen=profile["chromium_screen"],
            chromium_platform=profile["chromium_platform"],
            chromium_webgl=profile["chromium_webgl"],
            canvas_noise_seed=chromium.canvas_noise_seed(profile["id"]) if profile["chromium_canvas_noise"] else 0,
            client_rects_noise_seed=chromium.client_rects_noise_seed(profile["id"]) if profile["chromium_canvas_noise"] else 0,
            audio_noise_seed=chromium.audio_noise_seed(profile["id"]) if profile["chromium_audio_noise"] else 0,
            hardware_concurrency=profile["chromium_hardware_concurrency"],
            device_memory=profile["chromium_device_memory"],
            hardware_seed=chromium.hardware_seed(profile["id"]),
            geolocation_coords=geolocation_coords,
            webrtc_policy=webrtc_policy,
            webrtc_public_ip=webrtc_public_ip,
            restore_last_session=profile["startup_page"] == "restore",
            startup_urls=(
                ()
                if store_gate_active
                else (effective_custom_urls if (effective_custom_urls and not deferred_startup_urls) else ())
            ),
            extension_dirs=extensions.paths_for(planned_ext_ids, engine="chromium"),
            dock_badge=str(window_seq),
            port_scan_protection=bool(db.get_setting("port_scan_protection", True)),
            port_scan_allowlist=str(db.get_setting("port_scan_allowlist", "") or ""),
        )
    except BlockingIOError as exc:
        _close_bridge(session_id)
        raise LaunchError("PROFILE_LOCKED", str(exc)) from exc
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        _close_bridge(session_id)
        raise LaunchError("CHROMIUM_UNAVAILABLE", f"无法启动 Moltskin Chromium：{exc}", 503) from exc

    # Serialize reservation and PID publication across API, batch, and scheduled launches.
    with db.session() as conn:
        conn.execute("BEGIN IMMEDIATE")
        current = conn.execute("SELECT * FROM profiles WHERE id=?", (profile_id,)).fetchone()
        if current is None:
            _close_bridge(session_id)
            raise LaunchError("PROFILE_NOT_FOUND", "环境不存在", 404)
        if _active_session(conn, profile_id):
            _close_bridge(session_id)
            raise LaunchError("PROFILE_LOCKED", "该环境正在启动或运行")
        with _data_operation_lock:
            syncing_data = profile_id in _data_operation_ids
        if syncing_data:
            _close_bridge(session_id)
            raise LaunchError("PROFILE_BUSY", "该环境正在同步数据，请稍后再启动")
        launch_fields = (
            "engine", "chromium_version", "local_fonts", "media_capture", "geolocation",
            "geolocation_latitude", "geolocation_longitude", "geolocation_accuracy", "webrtc_policy",
            "headless", "chromium_user_agent", "chromium_js_heap_mb", "chromium_mute_audio",
            "chromium_renderer_limit", "hardware_reporting", "canvas_readback", "webgl_debug_info",
            "proxy_id", "startup_page", "startup_urls", "block_images", "browser_language",
            "browser_timezone", "browser_window_size", "chromium_screen", "chromium_platform",
            "chromium_webgl", "chromium_canvas_noise", "chromium_audio_noise",
            "chromium_hardware_concurrency", "chromium_device_memory",
        )
        if any(current[k] != profile[k] for k in launch_fields):
            _close_bridge(session_id)
            raise LaunchError("PROFILE_CHANGED", "环境设置已更新，请重新启动")
        if proxy:
            endpoint = conn.execute("SELECT * FROM proxies WHERE id=?", (current["proxy_id"],)).fetchone()
            if (
                not endpoint
                or any(endpoint[k] != proxy[k] for k in ("host", "port", "protocol", "username"))
                or endpoint["password"] != proxy.get("_raw_password")
                or endpoint["status"] in ("failed", "mismatch")
            ):
                _close_bridge(session_id)
                raise LaunchError("PROFILE_CHANGED", "指定代理已更新，请重新启动")
        if _chromium_directory(current) != profile_dir:
            _close_bridge(session_id)
            raise LaunchError("INVALID_PROFILE_DIRECTORY", "环境目录已变更，请检查数据目录。")
        if _enabled_extension_ids(conn, profile_id) != planned_ext_ids:
            _close_bridge(session_id)
            raise LaunchError("PROFILE_CHANGED", "环境扩展设置已更新，请重新启动")

        try:
            ecommerce_ops.check_pre_launch_store_guard(conn, current, proxy)
            ai_web_ops.check_pre_launch_ai_guard(conn, current, proxy)
        except LaunchError:
            _close_bridge(session_id)
            raise

        try:
            chromium.check_profile_version(profile_dir, browser_version, current["browser_version"])
        except (ValueError, OSError) as exc:
            _close_bridge(session_id)
            raise LaunchError("CHROMIUM_PROFILE_VERSION", str(exc), 409) from exc

        active_count = conn.execute(
            "SELECT COUNT(*) AS n FROM sessions WHERE state IN ('starting','running','stopping')"
        ).fetchone()["n"]
        max_concurrent = int(db.get_setting("max_concurrent", 10))
        if active_count >= max_concurrent:
            _close_bridge(session_id)
            raise LaunchError(
                "MAX_CONCURRENCY",
                f"已达到并发上限（{max_concurrent}），请先关闭其他环境",
                429,
            )

        daily_limit = int(db.get_setting("daily_open_limit", 20000))
        if daily_limit > 0:
            opened_today = db.count_launches_since(conn, db.today_start_utc())
            if opened_today >= daily_limit:
                _close_bridge(session_id)
                raise LaunchError(
                    "DAILY_LIMIT",
                    f"今日打开次数已达上限（{daily_limit}），可在设置中调整",
                    429,
                )

        conn.execute(
            "INSERT INTO sessions(id, profile_id, state, started_at, browser_version) VALUES (?, ?, 'starting', ?, ?)",
            (session_id, profile_id, db.now(), browser_version),
        )
        conn.execute(
            "UPDATE profiles SET status='running', last_session_id=?, last_opened_at=?, "
            "open_count=COALESCE(open_count, 0) + 1, updated_at=? WHERE id=?",
            (session_id, db.now(), db.now(), profile_id),
        )
        try:
            profile_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
            (profile_dir / "DevToolsActivePort").unlink(missing_ok=True)
            if current["startup_page"] != "restore":
                _clear_crash_exit_type(profile_dir)
            bm_rows = conn.execute(
                "SELECT id, title, url, folder FROM bookmarks "
                "WHERE group_id IS NULL OR group_id=? ORDER BY sort_order, created_at",
                (current["group_id"],),
            ).fetchall()
            if bm_rows:
                bookmarks_warmup.sync_bookmarks_to_chromium_profile(
                    profile_dir, [dict(r) for r in bm_rows]
                )
            with log_path.open("w", encoding="utf-8") as log_handle:
                preview = {
                    key: current[key]
                    for key in ("preview_platform", "preview_platform_version", "preview_architecture")
                }
                if any(preview.values()):
                    print(json.dumps({"saved_local_compatibility_preview": preview}), file=log_handle, flush=True)
                proc = subprocess.Popen(
                    command,
                    cwd=config.ROOT,
                    stdout=log_handle,
                    stderr=subprocess.STDOUT,
                    env=process_env,
                    **host_platform.process_start_kwargs(),
                )
        except OSError as exc:
            _close_bridge(session_id)
            raise LaunchError("LAUNCH_FAILED", f"无法启动浏览器进程：{exc}", 500) from exc
        conn.execute("UPDATE sessions SET pid=? WHERE id=?", (proc.pid, session_id))

    timeout = float(db.get_setting("launch_timeout_sec", 30))
    deadline = time.time() + timeout
    state = None
    while time.time() < deadline:
        if chromium.owns_lock(profile_dir, proc.pid):
            state = "running"
        if state == "running" or proc.poll() is not None:
            break
        time.sleep(0.1)

    if proc.poll() is not None:
        message = f"浏览器在启动完成前退出（{proc.returncode}）"
        with db.session() as conn:
            row = conn.execute("SELECT state FROM sessions WHERE id=?", (session_id,)).fetchone()
        if row and row["state"] in ("stopping", "stopped", "killed"):
            _finish_session(session_id, profile_id, "stopped")
            raise LaunchError("LAUNCH_CANCELLED", "启动已取消")
        _finish_session(session_id, profile_id, "failed", "LAUNCH_FAILED", message)
        raise LaunchError("LAUNCH_FAILED", message, 500)

    if state != "running":
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
        _finish_session(session_id, profile_id, "failed", "LAUNCH_TIMEOUT", "启动超时")
        raise LaunchError("LAUNCH_TIMEOUT", f"启动超时（{timeout} 秒）", 504)

    with db.session() as conn:
        started = conn.execute(
            "UPDATE sessions SET state='running', browser_version=? WHERE id=? AND state='starting'",
            (browser_version, session_id),
        ).rowcount
        if started:
            conn.execute(
                "UPDATE profiles SET browser_version=?, hibernated_at=NULL, hibernated_tabs='[]' WHERE id=? AND last_session_id=?",
                (browser_version, profile_id, session_id),
            )
    memory_governor.touch_activity(profile_id)

    Thread(target=_monitor, args=(session_id, profile_id, proc, None), daemon=True).start()
    if started:
        if synced_tab_urls and profile["startup_page"] != "custom":
            open_tabs.restored(profile_id)
        open_tabs.watch(profile_id, profile_dir, proc)

    if not started:
        raise LaunchError("LAUNCH_CANCELLED", "启动已取消")

    if background and not headless:
        def _keep_background_silent(pid_to_keep: int, pdir: Path) -> None:
            if pid_to_keep > 0:
                restore_frontmost_pid(pid_to_keep, 0.15)
            if not os.environ.get("PYTEST_CURRENT_TEST"):
                try:
                    cdp.minimize_browser_window(pdir)
                except Exception:  # noqa: BLE001
                    pass
            if pid_to_keep > 0:
                restore_frontmost_pid(pid_to_keep, 0.35)
                restore_frontmost_pid(pid_to_keep, 0.70)

        Thread(target=_keep_background_silent, args=(front_pid, profile_dir), daemon=True).start()

    if pending_session_cookies or deferred_startup_urls:
        try:
            cdp.apply_session_cookies_and_open(
                profile_dir,
                pending_session_cookies,
                deferred_startup_urls,
                timeout=8.0,
            )
            if pending_session_cookies:
                cookie_store.clear_pending_session_cookies(profile_dir)
        except Exception:  # noqa: BLE001 - fake test binaries without CDP still start cleanly
            pass

    Thread(
        target=observation.capture_chromium,
        args=(profile_dir, dict(profile), session_id),
        kwargs={"headless": headless, "timeout": 3.0},
        daemon=True,
    ).start()

    if not os.environ.get("PYTEST_CURRENT_TEST"):
        Thread(
            target=_auto_autofill_watcher,
            args=(profile_id, profile_dir, proc),
            daemon=True,
        ).start()

    db.log("profile.launch", profile_id, {"session_id": session_id}, actor=actor)
    return {
        "session_id": session_id,
        "profile_id": profile_id,
        "state": "running",
        "browser_version": browser_version,
    }


def stop_profile(profile_id: str, actor: str = "local") -> dict:
    """按环境关闭：找到该环境当前活跃的会话再停。"""
    with db.session() as conn:
        row = conn.execute(
            "SELECT id FROM sessions WHERE profile_id=? AND state IN ('starting','running','stopping') "
            "ORDER BY started_at DESC LIMIT 1",
            (profile_id,),
        ).fetchone()
    if row is None:
        raise LaunchError("NOT_RUNNING", "该环境未在运行", 409)
    return stop(row["id"], actor=actor)


def stop(session_id: str, actor: str = "local") -> dict:
    with db.session() as conn:
        conn.execute("BEGIN IMMEDIATE")
        session = conn.execute(
            SESSION_QUERY + "WHERE s.id=?", (session_id,),
        ).fetchone()
        if session is None:
            raise LaunchError("SESSION_NOT_FOUND", "会话不存在", 404)
        if session["state"] not in ACTIVE_STATES:
            return {"session_id": session_id, "state": session["state"]}
        pid = session["pid"]
        alive = _session_alive(session)
        if alive:
            if not chromium.owns_lock(Path(session["user_data_dir"]), pid):
                if session["state"] == "starting":
                    raise LaunchError("PROFILE_STARTING", "浏览器正在初始化，请稍后再关闭")
                if session["state"] == "stopping":
                    return {"session_id": session_id, "state": "stopping"}
                raise LaunchError("PROCESS_CHANGED", "进程与当前环境不匹配，未发送关闭信号")
            conn.execute("UPDATE sessions SET state='stopping' WHERE id=?", (session_id,))

    forced = False
    if not alive:
        _recover_exit(session, "PROCESS_GONE", "进程已退出")
    elif _session_alive(session):
        try:
            live_cookies = cdp.export_live_cookies(Path(session["user_data_dir"]))
            if live_cookies:
                persistent_live = [c for c in live_cookies if c.get("expires", -1) != -1]
                cookie_store.save_portable_chromium_cookies(
                    Path(session["user_data_dir"]), persistent_live
                )
        except Exception:  # noqa: BLE001 - best-effort portable cookie snapshot
            pass
        try:
            open_tabs.record_now(session["profile_id"], Path(session["user_data_dir"]))
        except sqlite3.Error as exc:  # the periodic sample stays; closing must go on
            db.log("cloud.tabs_capture_failed", session["profile_id"], {"error": str(exc)}, actor=actor)
        # CDP Browser.close is graceful on every platform and is the only
        # graceful option for headless profiles, which have no window to close.
        cdp.close_browser(Path(session["user_data_dir"]))
        graceful_deadline = time.monotonic() + 2.0
        while _session_alive(session) and time.monotonic() < graceful_deadline:
            time.sleep(0.1)
        if _session_alive(session):
            host_platform.send_stop(pid, "chromium")
        timeout = float(db.get_setting("stop_timeout_sec", 8))
        deadline = time.monotonic() + timeout
        while _session_alive(session) and time.monotonic() < deadline:
            time.sleep(0.1)
        if _session_alive(session) and chromium.owns_lock(Path(session["user_data_dir"]), pid):
            host_platform.send_kill(pid)
            forced = True

    if alive and not _session_alive(session):
        _finish_session(session_id, session["profile_id"], "killed" if forced else "stopped")
    db.log("session.stop", session["profile_id"], {"session_id": session_id}, actor=actor)
    with db.session() as conn:
        result = conn.execute("SELECT state FROM sessions WHERE id=?", (session_id,)).fetchone()
    return {"session_id": session_id, "state": result["state"] if result else "stopped"}


def stop_all_active(actor: str = "shutdown") -> dict:
    """Gracefully stop all running browser environments and checkpoint SQLite."""
    with db.session() as conn:
        rows = conn.execute(
            "SELECT id, profile_id FROM sessions WHERE state IN ('starting', 'running', 'stopping') ORDER BY started_at DESC"
        ).fetchall()
    stopped_ids: list[str] = []
    errors: list[dict[str, str]] = []
    for row in rows:
        sid = row["id"]
        try:
            stop(sid, actor=actor)
            stopped_ids.append(sid)
        except Exception as exc:  # noqa: BLE001
            errors.append({"session_id": sid, "error": str(exc)})
    try:
        with db.session() as conn:
            conn.execute("PRAGMA wal_checkpoint(PASSIVE)")
    except Exception:  # noqa: BLE001
        pass
    return {"stopped_count": len(stopped_ids), "stopped_sessions": stopped_ids, "errors": errors}


def status(profile_id: str) -> dict:
    with db.session() as conn:
        profile = conn.execute("SELECT * FROM profiles WHERE id=?", (profile_id,)).fetchone()
        if profile is None:
            raise LaunchError("PROFILE_NOT_FOUND", "环境不存在", 404)
        session = _active_session(conn, profile_id)
        if session and not _session_alive(session):
            _recover_exit(session, "PROCESS_GONE", "进程已退出")
            profile = conn.execute("SELECT * FROM profiles WHERE id=?", (profile_id,)).fetchone()
            session = None
    return {
        "profile_id": profile_id,
        "status": profile["status"],
        "session_id": session["id"] if session else None,
        "pid": session["pid"] if session else None,
        "browser_version": session["browser_version"] if session else None,
        "state": session["state"] if session else None,
    }


def cleanup_browser_orphans() -> int:
    """Stop orphaned Moltskin Chromium main processes whose profile has no active session."""
    try:
        processes = host_platform.process_list()
    except OSError:
        return 0

    root_prefix = str(config.PROFILES_DIR.resolve())
    owned_profile = re.compile(
        r' --user-data-dir="?(' + re.escape(root_prefix) + r'[\\/][^\\/\s"]+)"? '
        r"--no-first-run --no-default-browser-check(?: |$)"
    )
    cleaned = 0
    for pid, command_line in processes:
        if " --type=" in command_line:
            continue
        match = owned_profile.search(command_line)
        if not match:
            continue
        profile_dir = Path(match.group(1))
        profile_id = profile_dir.name
        with db.session() as conn:
            conn.execute("BEGIN IMMEDIATE")
            profile = conn.execute("SELECT id, user_data_dir FROM profiles WHERE id=?", (profile_id,)).fetchone()
            if not profile or _active_session(conn, profile["id"]):
                continue
            try:
                if not chromium.owns_lock(profile_dir, pid):
                    continue
                current = host_platform.process_command(pid)
                if current != command_line:
                    continue
                host_platform.send_stop(pid, "chromium")
                cleaned += 1
            except (OSError, NotImplementedError):
                continue
    return cleaned


def _reap_missing(code: str, message: str) -> int:
    with db.session() as conn:
        rows = conn.execute(SESSION_QUERY + "WHERE s.state IN ('starting','running','stopping')").fetchall()
    cleaned = 0
    for row in rows:
        if not _session_alive(row):
            _recover_exit(row, code, message)
            cleaned += 1
    return cleaned


def reap_stale() -> int:
    """回收失效会话；保留新启动的会话及其环境状态。"""
    return _reap_missing("PROCESS_GONE", "进程已退出")


def cleanup_orphans() -> int:
    """服务启动时清理上次异常退出留下的会话。"""
    return _reap_missing("ORPHAN", "服务重启时发现进程已不存在")

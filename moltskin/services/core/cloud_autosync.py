"""Automatic profile sync for the signed-in account.

Only profiles this device already syncs (uploaded or downloaded once) take part:

- Before one launches, its cloud lease is claimed so other devices see it in use, and a
  newer revision uploaded from the same operating system is downloaded first.
- After it closes, it is uploaded in the background. Settings edits are uploaded too.
- A background loop retries failed uploads, keeps the leases of running profiles alive,
  releases the others, and downloads newer revisions as well as profiles that another
  device on the same operating system uploaded for the first time.

A revision uploaded from another operating system is never applied automatically: fonts,
voices and other system traits would change, so the user confirms that download by hand.
A revision in a snapshot format this version cannot read waits until Moltskin is upgraded;
it is not downloaded just to find that out.
Changes on both sides are a conflict the user resolves by choosing which copy to keep.

Each workspace the account belongs to (personal space, teams) is reconciled on its own.
A team profile this account can no longer reach (unassigned, deleted, removed from the
team, or the team deleted) is deleted from this device, except on the team owner's
devices. That cleanup runs even with auto sync off.
"""

from __future__ import annotations

from threading import Event, Lock, Thread
import time
from typing import Any

import httpx

from . import cloud_account, cloud_transfer, db, launcher
from .cloud_account import Account, CloudError, Workspace

PULL_SECONDS = 300
TICK_SECONDS = 30
LEASE_RENEW_SECONDS = 240  # the server keeps a lease for 600 s
RETRY_SECONDS = 120
CLOSE_RETRY_SECONDS = 10  # the browser may still hold the profile files just after closing
# Launching waits for this check, so an unreachable server must not stall it for long.
LAUNCH_TIMEOUT = httpx.Timeout(8.0, connect=4.0)

CONFLICT = ("CLOUD_CONFLICT", "本机和云端都有新的改动，请选择保留哪一份")
OTHER_OS = ("CLOUD_NEWER_OTHER_OS", "云端有在其他操作系统上更新的版本，需要手动确认下载")
NEEDS_UPGRADE = ("CLIENT_TOO_OLD", "云端有更新版本的 Moltskin 上传的版本，请升级后再同步")

_lock = Lock()
_leases: dict[str, tuple[str, float]] = {}  # profile_id -> (workspace_id, monotonic time last claimed)
_retry_at: dict[str, float] = {}  # profile_id -> monotonic time an upload may be tried again
_wake = Event()
_thread: Thread | None = None
_next_pull = 0.0
_status: dict[str, Any] = {"last_run_at": None, "last_error": None}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _signed_in() -> Account | None:
    try:
        return cloud_account.current()
    except CloudError:
        return None  # keys unreadable: the settings card asks the user to sign in again


def _auto_account() -> Account | None:
    account = _signed_in()
    return account if account is not None and cloud_account.auto_sync_enabled() else None


def _keeps_local_copies(role: str, kind: str) -> bool:
    """Whether profiles that disappear from this workspace stay on this device (only stop syncing)."""
    return kind == "personal" or role == "owner"


def _running_ids() -> set[str]:
    placeholders = ",".join("?" for _ in launcher.ACTIVE_STATES)
    with db.session() as conn:
        return {
            row["profile_id"]
            for row in conn.execute(
                f"SELECT DISTINCT profile_id FROM sessions WHERE state IN ({placeholders})", launcher.ACTIVE_STATES
            )
        }


def _claimed(workspace_id: str, profile_id: str) -> None:
    with _lock:
        _leases[profile_id] = (workspace_id, time.monotonic())


def _release(account: Account, profile_id: str) -> None:
    with _lock:
        held = _leases.pop(profile_id, None)
    if held is None:
        return
    try:
        cloud_transfer.release_lease(account, held[0], profile_id)
    except CloudError:
        pass  # an unreleased lease expires on the server by itself


def status() -> dict[str, Any]:
    return {**_status, "running": _thread is not None and _thread.is_alive()}


def wake() -> None:
    """Run a sync pass now (after signing in, toggling auto sync or a manual request)."""
    global _next_pull
    _next_pull = 0.0
    _wake.set()


# ---------------------------------------------------------------------------
# Launcher hooks
# ---------------------------------------------------------------------------


def before_launch(profile_id: str) -> None:
    account = _auto_account()
    if account is None:
        return
    workspace_id = cloud_transfer.tracked_in(profile_id)
    if workspace_id is None or profile_id in _running_ids():
        return
    sync = cloud_transfer.tracked(workspace_id)[profile_id]
    try:
        lease = cloud_transfer.acquire_lease(account, workspace_id, profile_id, timeout=LAUNCH_TIMEOUT)
    except CloudError as exc:
        if exc.code == "PROFILE_IN_USE":
            raise launcher.LaunchError("PROFILE_IN_USE", exc.message, 409) from exc
        if exc.code in ("PROFILE_NOT_FOUND", "WORKSPACE_NOT_FOUND"):
            known = cloud_account.known_workspaces().get(workspace_id)
            if known is not None and not _keeps_local_copies(known["role"], known["kind"]):
                # Unassigned or removed from the team: the next pass deletes the local copy.
                wake()
                raise launcher.LaunchError("TEAM_ACCESS_REVOKED", "你已不能使用这个团队环境", 403) from exc
            # Deleted from the cloud on another device: this one stops syncing it.
            cloud_transfer.forget(workspace_id, profile_id)
            return
        # Offline or server trouble: open the local copy. The upload after closing finds out
        # whether the cloud moved on meanwhile and reports a conflict instead of overwriting.
        cloud_transfer.record_error(workspace_id, profile_id, exc.code, exc.message)
        return
    _claimed(workspace_id, profile_id)
    if lease["revision"] <= sync["revision"]:
        return
    local = cloud_transfer.local_profiles().get(profile_id)
    if local is not None and cloud_transfer.is_dirty(sync, local):
        _release(account, profile_id)
        cloud_transfer.record_error(workspace_id, profile_id, *CONFLICT)
        raise launcher.LaunchError(
            "CLOUD_CONFLICT", "这个环境在本机和其他设备上都有新的改动，请先在设置的账号同步里选择保留哪一份", 409
        )
    try:
        ws = cloud_transfer.find_workspace(account, workspace_id)
        cloud_transfer.download(account, ws, profile_id, actor="autosync")
    except CloudError as exc:
        _release(account, profile_id)
        if exc.code == "CLIENT_TOO_OLD":
            cloud_transfer.record_error(workspace_id, profile_id, *NEEDS_UPGRADE)
            raise launcher.LaunchError(
                "CLOUD_NEEDS_UPGRADE",
                "云端有更新版本的 Moltskin 上传的版本，请先升级 Moltskin，或在设置的账号同步里上传本机版本覆盖云端",
                409,
            ) from exc
        if exc.code == "CROSS_OS_CONFIRM_REQUIRED":
            cloud_transfer.record_error(workspace_id, profile_id, *OTHER_OS)
            raise launcher.LaunchError(
                "CLOUD_NEWER_OTHER_OS",
                "云端有在其他操作系统上更新的版本，请先在设置的账号同步里确认下载，或上传本机版本覆盖云端",
                409,
            ) from exc
        raise launcher.LaunchError("CLOUD_DOWNLOAD_FAILED", f"无法下载云端的新版本：{exc.message}", 502) from exc
    except launcher.LaunchError:
        _release(account, profile_id)
        raise


def after_session(profile_id: str) -> None:
    account = _signed_in()
    if account is None:
        return
    # Flag the change even with auto sync off, so a later pull never overwrites it.
    workspace_id = cloud_transfer.tracked_in(profile_id)
    if workspace_id is not None and cloud_transfer.mark_pending(workspace_id, profile_id):
        with _lock:
            _retry_at.pop(profile_id, None)
        _wake.set()


# ---------------------------------------------------------------------------
# Sync pass
# ---------------------------------------------------------------------------


def _due(profile_id: str) -> bool:
    with _lock:
        return _retry_at.get(profile_id, 0.0) <= time.monotonic()


def _retry_later(profile_id: str, seconds: float) -> None:
    with _lock:
        _retry_at[profile_id] = time.monotonic() + seconds


def _upload(account: Account, ws: Workspace, profile_id: str) -> None:
    try:
        cloud_transfer.upload(account, ws, profile_id, actor="autosync")
    except launcher.LaunchError:
        _retry_later(profile_id, CLOSE_RETRY_SECONDS)  # still open, or files busy
    except CloudError as exc:
        if exc.code == "REVISION_CONFLICT":
            cloud_transfer.record_error(ws.id, profile_id, *CONFLICT)
        else:
            cloud_transfer.record_error(ws.id, profile_id, exc.code, exc.message)
        _retry_later(profile_id, RETRY_SECONDS)
        if exc.code == "CLOUD_SIGNED_OUT":
            raise
    else:
        with _lock:
            _retry_at.pop(profile_id, None)


def _download(account: Account, ws: Workspace, remote: dict[str, Any]) -> None:
    profile_id = remote["id"]
    try:
        cloud_transfer.download(account, ws, profile_id, remote=remote, actor="autosync")
    except launcher.LaunchError:
        pass  # opened meanwhile; the next pass tries again
    except CloudError as exc:
        if exc.code == "CLOUD_SIGNED_OUT":
            raise
        if cloud_transfer.tracked(ws.id).get(profile_id) is not None:
            cloud_transfer.record_error(ws.id, profile_id, exc.code, exc.message)
        else:
            # A new profile has no sync record to hold the error yet; the card shows it.
            _status["last_error"] = {"code": exc.code, "message": exc.message, "profile_id": profile_id}


def sync_once(account: Account, *, pull: bool = True, transfer: bool = True) -> None:
    """Reconcile every workspace with this device once, then keep or release leases.

    ``pull=False`` (a pass woken by a closed browser) only uploads. ``transfer=False`` (auto
    sync off) only removes team profiles this account can no longer reach.
    """
    known = cloud_account.known_workspaces()
    workspaces = cloud_account.workspaces(account)
    present = {ws.id for ws in workspaces}
    for workspace_id, row in known.items():
        if workspace_id not in present:
            _drop_workspace(row)
    # Profiles a pass stopped syncing with one workspace (moved into a team elsewhere), with
    # their last record, so the same pass can pick up the team copy.
    released: dict[str, Any] = {}
    for ws in workspaces:  # the personal space comes first
        if ws.key is not None:
            _sync_workspace(account, ws, pull=pull, transfer=transfer, released=released)
    if transfer:
        _keep_leases(account, _running_ids(), cloud_transfer.local_profiles())


def _drop_workspace(row) -> None:
    """A workspace the account left: remove team copies (unless owner), then its records."""
    if not _keeps_local_copies(row["role"], row["kind"]):
        running = _running_ids()
        for profile_id in cloud_transfer.tracked(row["id"]):
            if profile_id in running:
                return  # removed once the browser closes
            _remove_team_profile(profile_id)
    cloud_account.forget_workspace(row["id"])


def _remove_team_profile(profile_id: str) -> bool:
    try:
        cloud_transfer.remove_local(profile_id)
    except launcher.LaunchError:
        return False  # opened meanwhile; the next pass tries again
    with _lock:
        _leases.pop(profile_id, None)
    return True


def _sync_workspace(account: Account, ws: Workspace, *, pull: bool, transfer: bool, released: dict[str, Any]) -> None:
    remote = cloud_transfer.remote_profiles(account, ws.id)
    host_os = cloud_account.host_os()
    running = _running_ids()
    syncs = cloud_transfer.tracked(ws.id)
    local = cloud_transfer.local_profiles()
    remote_ids = {row["id"] for row in remote}

    for profile_id in set(syncs) - remote_ids:
        if _keeps_local_copies(ws.role, ws.kind):
            # Deleted from the cloud (or moved into a team) on another device: stop syncing;
            # the local profile stays. Only a pull pass may let go of the record, because only
            # a pull pass can pick up the team copy with it.
            if not pull:
                continue
            released[profile_id] = syncs[profile_id]
            cloud_transfer.forget(ws.id, profile_id)
        elif profile_id not in running:
            _remove_team_profile(profile_id)
    if not transfer:
        return

    for row in remote:
        profile_id = row["id"]
        sync = syncs.get(profile_id)
        if profile_id in running:
            continue
        try:
            meta = cloud_transfer.remote_meta(ws, row)
        except CloudError:
            continue  # unreadable copy: shown in the list, never touched automatically
        same_os = not meta.get("os") or meta["os"] == host_os
        readable = not cloud_transfer.needs_newer_client(meta)  # otherwise listed as needing an upgrade
        if profile_id not in local:
            # New on another device: bring it here. A sync record without the local profile
            # means the user deleted it on this device, so it stays deleted.
            if pull and sync is None and same_os and readable:
                _download(account, ws, row)
            continue
        if sync is None:
            previous = released.get(profile_id)
            if (pull and same_os and readable and previous is not None
                    and not cloud_transfer.is_dirty(previous, local[profile_id])):
                _download(account, ws, row)  # moved into this team on another device
            continue  # otherwise a local profile never linked to this cloud copy: the user decides
        dirty = cloud_transfer.is_dirty(sync, local[profile_id])
        if row["revision"] > sync["revision"]:
            if not readable:
                cloud_transfer.record_error(ws.id, profile_id, *NEEDS_UPGRADE)
            elif dirty:
                cloud_transfer.record_error(ws.id, profile_id, *CONFLICT)
            elif not same_os:
                cloud_transfer.record_error(ws.id, profile_id, *OTHER_OS)
            elif pull:
                _download(account, ws, row)
        elif row["revision"] == sync["revision"] and dirty and _due(profile_id):
            _upload(account, ws, profile_id)


def _keep_leases(account: Account, running: set[str], local: dict[str, Any]) -> None:
    now = time.monotonic()
    with _lock:
        held = dict(_leases)
    syncs = cloud_transfer.all_tracked()
    for profile_id in running & set(syncs):
        workspace_id = syncs[profile_id]["workspace_id"]
        if now - held.get(profile_id, ("", -LEASE_RENEW_SECONDS))[1] < LEASE_RENEW_SECONDS:
            continue
        try:
            cloud_transfer.acquire_lease(account, workspace_id, profile_id)
        except CloudError as exc:
            # PROFILE_IN_USE here means another device opened it while this one was offline.
            cloud_transfer.record_error(workspace_id, profile_id, exc.code, exc.message)
            continue
        _claimed(workspace_id, profile_id)
    for profile_id in set(held) - running:
        sync = syncs.get(profile_id)
        if sync is not None and profile_id in local and cloud_transfer.is_dirty(sync, local[profile_id]):
            # Not uploaded yet: keep other devices from opening the older cloud copy. Without
            # renewal the lease still expires on the server if the upload keeps failing.
            continue
        _release(account, profile_id)


# ---------------------------------------------------------------------------
# Background loop
# ---------------------------------------------------------------------------


def run_pass() -> None:
    """Run one pass; the loop calls this, and so does "sync now".

    With auto sync off, only the team access cleanup runs, at the pull interval.
    """
    global _next_pull
    now = time.monotonic()
    account = _signed_in()
    if account is None:
        _next_pull = now + TICK_SECONDS  # checked again on the next tick or wake()
        return
    auto = cloud_account.auto_sync_enabled()
    pull = now >= _next_pull
    if not auto and not pull:
        return
    try:
        sync_once(account, pull=pull, transfer=auto)
    except CloudError as exc:
        _status["last_error"] = {"code": exc.code, "message": exc.message}
        _next_pull = time.monotonic() + RETRY_SECONDS  # offline: do not hammer the server
        return
    finally:
        _status["last_run_at"] = db.now()
    if pull:
        _status["last_error"] = None
        _next_pull = time.monotonic() + PULL_SECONDS


def _next_wait() -> float:
    now = time.monotonic()
    with _lock:
        retries = [at - now for at in _retry_at.values() if at > now]
    return max(1.0, min([TICK_SECONDS, _next_pull - now, *retries]))


def _loop(stop_event: Event) -> None:
    while not stop_event.is_set():
        try:
            run_pass()
        except Exception as exc:  # noqa: BLE001 - the loop must survive; the failure is shown in the settings card
            _status["last_error"] = {"code": "AUTOSYNC_FAILED", "message": str(exc)}
            db.log("cloud.autosync_failed", None, {"error": str(exc)})
        _wake.wait(_next_wait())
        _wake.clear()


def register_hooks() -> None:
    if before_launch not in launcher.launch_hooks:
        launcher.launch_hooks.append(before_launch)
    if after_session not in launcher.session_end_hooks:
        launcher.session_end_hooks.append(after_session)


def start(stop_event: Event) -> None:
    """Register the launcher hooks and start the background loop (once per process)."""
    global _thread
    register_hooks()
    if _thread is not None and _thread.is_alive():
        return
    _thread = Thread(target=_loop, args=(stop_event,), name="cloud-autosync", daemon=True)
    _thread.start()

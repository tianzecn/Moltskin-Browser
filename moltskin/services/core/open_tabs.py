"""Open tabs of cloud-synced profiles: record them while the browser runs, reopen them elsewhere.

Chromium's own session files are tied to the machine and browser build, so tabs travel as
a list of URLs instead. While a synced profile runs, its tabs are read over CDP every few
seconds and once more right before Moltskin stops it; the snapshot carries the last list.
Downloading a snapshot marks its tabs for the next launch on that device.
"""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
from threading import Thread
import time
from typing import Any

from . import cdp, db

POLL_SECONDS = 15.0
SYNC_TAB_LIMIT = 50


def capture(profile_dir: Path, *, limit: int = SYNC_TAB_LIMIT) -> list[dict[str, str]] | None:
    """The open HTTP(S) tabs, or None when the browser cannot be reached."""
    try:
        pages = cdp.list_pages(profile_dir, timeout=1.8)
    except (cdp.CDPError, OSError):
        return None
    tabs: list[dict[str, str]] = []
    seen: set[str] = set()
    for page in pages:
        url = str(page.get("url") or "").strip()
        if not url.startswith(("http://", "https://")) or url in seen:
            continue
        if "/workbench/" in url and ("127.0.0.1" in url or "localhost" in url):
            continue  # Moltskin's own workbench page
        seen.add(url)
        tabs.append({"url": url, "title": str(page.get("title") or "").strip()[:140]})
        if len(tabs) >= limit:
            break
    return tabs


def clean(raw: Any) -> list[dict[str, str]]:
    """Tabs from a snapshot, keeping only well-formed HTTP(S) entries."""
    if not isinstance(raw, list):
        return []
    tabs = []
    for item in raw[:SYNC_TAB_LIMIT]:
        if not isinstance(item, dict):
            continue
        url = str(item.get("url") or "").strip()
        if url.startswith(("http://", "https://")) and len(url) <= 8192:
            tabs.append({"url": url, "title": str(item.get("title") or "")[:140]})
    return tabs


def _is_synced(profile_id: str) -> bool:
    with db.session() as conn:
        return conn.execute("SELECT 1 FROM cloud_profiles WHERE profile_id=?", (profile_id,)).fetchone() is not None


def _save(profile_id: str, tabs: list[dict[str, str]], *, restore: bool) -> None:
    with db.session() as conn:
        conn.execute(
            "INSERT INTO profile_open_tabs(profile_id, tabs, captured_at, restore_pending) VALUES (?, ?, ?, ?) "
            "ON CONFLICT(profile_id) DO UPDATE SET tabs=excluded.tabs, captured_at=excluded.captured_at, "
            "restore_pending=excluded.restore_pending",
            (profile_id, json.dumps(tabs, ensure_ascii=False), db.now(), int(restore)),
        )


def record_now(profile_id: str, profile_dir: Path) -> None:
    """Remember the profile's current tabs if it syncs to the cloud and its browser answers."""
    if not _is_synced(profile_id):
        return
    tabs = capture(profile_dir)
    if tabs is not None:
        _save(profile_id, tabs, restore=False)


def watch(profile_id: str, profile_dir: Path, proc: subprocess.Popen) -> Thread:
    """Record the tabs of a running browser until its process exits."""

    def run() -> None:
        while True:
            time.sleep(POLL_SECONDS)
            if proc.poll() is not None:
                return
            try:
                record_now(profile_id, profile_dir)
            except Exception as exc:  # noqa: BLE001 - one failed sample must not end the watch
                db.log("cloud.tabs_capture_failed", profile_id, {"error": str(exc)}, actor="autosync")

    thread = Thread(target=run, name=f"open-tabs-{profile_id}", daemon=True)
    thread.start()
    return thread


def saved(profile_id: str) -> list[dict[str, str]]:
    with db.session() as conn:
        row = conn.execute("SELECT tabs FROM profile_open_tabs WHERE profile_id=?", (profile_id,)).fetchone()
    return clean(json.loads(row["tabs"])) if row else []


def received(profile_id: str, tabs: list[dict[str, str]]) -> None:
    """Tabs downloaded with a snapshot: they become this device's list and open on next launch."""
    _save(profile_id, tabs, restore=bool(tabs))


def pending_restore(profile_id: str) -> list[str]:
    with db.session() as conn:
        row = conn.execute(
            "SELECT tabs FROM profile_open_tabs WHERE profile_id=? AND restore_pending=1", (profile_id,)
        ).fetchone()
    return [tab["url"] for tab in clean(json.loads(row["tabs"]))] if row else []


def restored(profile_id: str) -> None:
    with db.session() as conn:
        conn.execute("UPDATE profile_open_tabs SET restore_pending=0 WHERE profile_id=?", (profile_id,))

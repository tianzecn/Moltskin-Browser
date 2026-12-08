"""Fold the SQLite write-ahead logs a browser leaves in its profile back into the databases.

Chromium keeps Local/Session Storage, IndexedDB metadata and other state in SQLite databases
in WAL mode and can exit without checkpointing them: the newest pages then exist only in the
``-wal`` file, and the main file alone may even be inconsistent. A leftover log is also
dangerous on its own, because SQLite replays it onto whatever database later appears at the
same path (a restored backup, a downloaded snapshot, data copied from another profile).

Checkpointing right after the browser has exited makes every database self-contained again.
Call it only while no browser process can open the profile.
"""

from __future__ import annotations

from contextlib import closing
import os
from pathlib import Path
import sqlite3

LOCK_WAIT_SECONDS = 0.5


def _checkpoint(database: Path) -> bool:
    """True when the log was folded in completely (closing the connection then removes it)."""
    with closing(sqlite3.connect(database, timeout=LOCK_WAIT_SECONDS, isolation_level=None)) as conn:
        busy, _log_pages, _moved = conn.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()
    return not busy


def checkpoint_logs(profile_dir: Path) -> dict[str, list[str]]:
    """Checkpoint every database with a ``-wal`` file; returns the folded and the failed ones."""
    from .state_sync import CHROMIUM_EXCLUDED_SUBDIRS  # state_sync imports the launcher, which calls this

    folded: list[str] = []
    failed: list[str] = []
    for root, dirs, names in os.walk(profile_dir):
        dirs[:] = [name for name in dirs if name not in CHROMIUM_EXCLUDED_SUBDIRS]
        for name in names:
            if not name.endswith("-wal"):
                continue
            database = Path(root) / name[: -len("-wal")]
            rel = database.relative_to(profile_dir).as_posix()
            if database.is_symlink() or Path(root, name).is_symlink():
                continue
            if not database.is_file():
                # A log without its database holds nothing recoverable and would be replayed
                # onto a database created at this path later.
                for suffix in ("-wal", "-shm"):
                    Path(f"{database}{suffix}").unlink(missing_ok=True)
                continue
            try:
                (folded if _checkpoint(database) else failed).append(rel)
            except sqlite3.Error:
                failed.append(rel)  # locked or not a database; the log stays and travels with it
    return {"folded": folded, "failed": failed}

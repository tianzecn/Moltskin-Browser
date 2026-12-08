"""Offline pytest fixtures. Live-service checks run via their script entry points."""

from contextlib import closing
from pathlib import Path
import sqlite3
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

collect_ignore = ["test_m0.py", "test_edge.py", "test_e2e.py", "test_runtime.py"]


@pytest.fixture
def data_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("MOLTSKIN_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("MOLTSKIN_DISABLE_STARTER_GROUPS", "1")
    from moltskin.services.core import config

    for name in ("DB_PATH", "PROFILES_DIR", "RUN_DIR", "LOG_DIR", "SELFTEST_DIR", "TOKEN_PATH"):
        monkeypatch.setattr(config, name, tmp_path / getattr(config, name).name)
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    return tmp_path


def _write_unflushed_sqlite(path: Path, value: str) -> None:
    """A WAL database whose last write is only in its -wal file, as Chromium can leave Local Storage on exit."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path)) as conn:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA wal_autocheckpoint=0")
        conn.execute("CREATE TABLE items(key TEXT PRIMARY KEY, value TEXT)")
        conn.commit()
        conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        conn.execute("INSERT INTO items VALUES ('token', ?)", (value,))
        conn.commit()
        files = {suffix: Path(f"{path}{suffix}").read_bytes() for suffix in ("", "-wal")}
    # Closing checkpoints and removes the log; put the files back as they were before that.
    for suffix, data in files.items():
        Path(f"{path}{suffix}").write_bytes(data)


def _read_sqlite_token(path: Path) -> str | None:
    with closing(sqlite3.connect(path)) as conn:
        row = conn.execute("SELECT value FROM items WHERE key='token'").fetchone()
    return row[0] if row else None


@pytest.fixture
def unflushed_sqlite():
    """(write, read): leave a database with its last write only in the -wal file, and read it back."""
    return _write_unflushed_sqlite, _read_sqlite_token

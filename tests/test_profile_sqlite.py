"""Folding the SQLite write-ahead logs an exited browser leaves in its profile."""

from contextlib import closing
from pathlib import Path
import sqlite3

from fastapi.testclient import TestClient

from moltskin.services.core import db, launcher, main, profile_sqlite
from moltskin.services.core.security import get_token


def test_logs_are_folded_into_their_databases_and_orphans_dropped(tmp_path, unflushed_sqlite):
    write, read = unflushed_sqlite
    local = tmp_path / "Default" / "LocalStorage"
    indexed = tmp_path / "Default" / "IndexedDB" / "https_shop.example_0" / "db"
    write(local, "local-value")
    write(indexed, "indexeddb-value")
    orphan = tmp_path / "Default" / "SessionStorage-wal"
    orphan.write_bytes(b"left behind")

    result = profile_sqlite.checkpoint_logs(tmp_path)

    assert sorted(result["folded"]) == ["Default/IndexedDB/https_shop.example_0/db", "Default/LocalStorage"]
    assert result["failed"] == []
    for database in (local, indexed):
        assert not Path(f"{database}-wal").exists() and not Path(f"{database}-shm").exists()
    assert read(local) == "local-value" and read(indexed) == "indexeddb-value"
    assert not orphan.exists()


def test_a_database_still_locked_keeps_its_log(tmp_path, unflushed_sqlite):
    write, read = unflushed_sqlite
    local = tmp_path / "Default" / "LocalStorage"
    write(local, "local-value")
    with closing(sqlite3.connect(local, isolation_level=None)) as holder:
        holder.execute("PRAGMA locking_mode=EXCLUSIVE")
        holder.execute("BEGIN EXCLUSIVE")
        result = profile_sqlite.checkpoint_logs(tmp_path)
        holder.execute("ROLLBACK")
    assert result == {"folded": [], "failed": ["Default/LocalStorage"]}
    assert read(local) == "local-value"


def test_a_session_folds_the_logs_when_it_ends_but_not_after(data_dir, unflushed_sqlite):
    write, _read = unflushed_sqlite
    with TestClient(main.app, headers={"Authorization": f"Bearer {get_token()}"}) as client:
        profile = client.post("/api/v1/profiles", json={"name": "关闭整理", "engine": "chromium"}).json()["data"]
    local = Path(profile["user_data_dir"]) / "Default" / "LocalStorage"
    with db.session() as conn:
        conn.execute("INSERT INTO sessions(id, profile_id, state, started_at) VALUES ('ss_fold', ?, 'stopping', ?)",
                     (profile["id"], db.now()))
    write(local, "before-close")
    launcher._finish_session("ss_fold", profile["id"], "stopped")
    assert not Path(f"{local}-wal").exists()

    # Once the session is over the profile may be running again; its files are left alone.
    session_storage = local.with_name("SessionStorage")
    write(session_storage, "next-session")
    launcher._finish_session("ss_fold", profile["id"], "stopped", observed_exit=True)
    assert Path(f"{session_storage}-wal").exists()

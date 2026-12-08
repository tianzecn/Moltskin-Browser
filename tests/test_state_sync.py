"""Profile-to-profile sync: parts, one-to-many targets, duplicate with data, and launch reservations."""

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from moltskin.services.core import db, launcher, main, memory_governor
from moltskin.services.core.security import get_token


@pytest.fixture
def client(data_dir):
    with TestClient(main.app, headers={"Authorization": f"Bearer {get_token()}"}) as api:
        yield api


def create(client, name, **fields):
    result = client.post("/api/v1/profiles", json={"name": name, "engine": "chromium", **fields})
    result.raise_for_status()
    return result.json()["data"]


def write_bookmarks(profile, title):
    path = Path(profile["user_data_dir"]) / "Default" / "Bookmarks"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"roots": {"bookmark_bar": {"children": [{"name": title}]}}}), encoding="utf-8")
    return path


def add_extension(ext_id, *profile_ids):
    with db.session() as conn:
        conn.execute("INSERT INTO extensions(id, name, created_at) VALUES (?, ?, ?)", (ext_id, ext_id, db.now()))
        conn.executemany(
            "INSERT INTO profile_extensions(profile_id, ext_id) VALUES (?, ?)",
            [(profile_id, ext_id) for profile_id in profile_ids],
        )


def extension_ids(profile_id):
    with db.session() as conn:
        rows = conn.execute(
            "SELECT ext_id FROM profile_extensions WHERE profile_id=? ORDER BY ext_id", (profile_id,)
        ).fetchall()
    return [row["ext_id"] for row in rows]


def mark_running(profile_id):
    with db.session() as conn:
        conn.execute(
            "INSERT INTO sessions(id, profile_id, state, started_at) VALUES (?, ?, 'running', ?)",
            (f"ss_{profile_id}", profile_id, db.now()),
        )


def test_sync_to_copies_selected_parts_and_skips_running_targets(client):
    source = create(client, "源", startup_page="custom", startup_urls=["https://example.com/"])
    first = create(client, "目标一")
    second = create(client, "目标二")
    running = create(client, "运行中")
    write_bookmarks(source, "源书签")
    stale_backup = Path(first["user_data_dir"]) / "Default" / "Bookmarks.bak"
    write_bookmarks(first, "旧书签").rename(stale_backup)
    add_extension("ext_a", source["id"])
    add_extension("ext_b", first["id"], running["id"])
    mark_running(running["id"])

    result = client.post(
        f"/api/v1/profiles/{source['id']}/sync-to",
        json={"target_ids": [first["id"], second["id"], running["id"]], "parts": ["startup", "bookmarks", "extensions"]},
    ).raise_for_status().json()["data"]

    assert result["parts"] == ["bookmarks", "extensions", "startup"]
    assert (result["succeeded"], result["failed"]) == (2, 1)
    by_id = {item["id"]: item for item in result["results"]}
    assert by_id[running["id"]]["code"] == "PROFILE_RUNNING"
    for target in (first, second):
        assert by_id[target["id"]]["ok"] is True
        copied = Path(target["user_data_dir"]) / "Default" / "Bookmarks"
        assert json.loads(copied.read_text(encoding="utf-8"))["roots"]["bookmark_bar"]["children"][0]["name"] == "源书签"
        assert extension_ids(target["id"]) == ["ext_a"]
        profile = client.get(f"/api/v1/profiles/{target['id']}").raise_for_status().json()["data"]
        assert profile["startup_page"] == "custom"
        assert profile["startup_urls"] == ["https://example.com/"]
    assert not stale_backup.exists()
    assert extension_ids(running["id"]) == ["ext_b"]
    assert not (Path(running["user_data_dir"]) / "Default" / "Bookmarks").exists()


def test_storage_copy_keeps_writes_still_in_the_write_ahead_log(client, unflushed_sqlite):
    write, read = unflushed_sqlite
    source, target = create(client, "源"), create(client, "目标")
    write(Path(source["user_data_dir"]) / "Default" / "LocalStorage", "from-the-source")
    write(Path(target["user_data_dir"]) / "Default" / "LocalStorage", "stale-on-the-target")
    result = client.post(f"/api/v1/profiles/{source['id']}/sync-to",
                         json={"target_ids": [target["id"]], "parts": ["storage"]})
    assert result.status_code == 200, result.text
    assert read(Path(target["user_data_dir"]) / "Default" / "LocalStorage") == "from-the-source"


def test_sync_to_rejects_unknown_parts_and_the_source_as_target(client):
    source = create(client, "源")
    target = create(client, "目标")
    url = f"/api/v1/profiles/{source['id']}/sync-to"

    unknown = client.post(url, json={"target_ids": [target["id"]], "parts": ["history"]})
    assert unknown.status_code == 422
    assert unknown.json()["error"]["code"] == "INVALID_SYNC_PARTS"
    itself = client.post(url, json={"target_ids": [source["id"]], "parts": ["bookmarks"]})
    assert itself.status_code == 422
    assert itself.json()["error"]["code"] == "SAME_PROFILE"


def test_file_parts_require_a_stopped_source_but_settings_do_not(client):
    source = create(client, "源")
    target = create(client, "目标")
    add_extension("ext_a", source["id"])
    mark_running(source["id"])
    url = f"/api/v1/profiles/{source['id']}/sync-to"

    blocked = client.post(url, json={"target_ids": [target["id"]], "parts": ["bookmarks"]})
    assert blocked.status_code == 409
    assert blocked.json()["error"]["code"] == "PROFILE_RUNNING"
    allowed = client.post(url, json={"target_ids": [target["id"]], "parts": ["extensions"]}).raise_for_status()
    assert allowed.json()["data"]["succeeded"] == 1
    assert extension_ids(target["id"]) == ["ext_a"]


def test_single_target_sync_from_keeps_its_response_shape(client):
    source = create(client, "源")
    target = create(client, "目标")
    write_bookmarks(source, "源书签")

    data = client.post(
        f"/api/v1/profiles/{target['id']}/sync-from/{source['id']}", params={"parts": "bookmarks"}
    ).raise_for_status().json()["data"]
    assert data["parts"] == ["bookmarks"]
    assert data["bookmarks"] is True

    mark_running(target["id"])
    busy = client.post(f"/api/v1/profiles/{target['id']}/sync-from/{source['id']}", params={"parts": "bookmarks"})
    assert busy.status_code == 409


def test_duplicate_can_copy_data_and_extensions(client):
    source = create(client, "源")
    write_bookmarks(source, "源书签")
    add_extension("ext_a", source["id"])

    plain = client.post(f"/api/v1/profiles/{source['id']}/duplicate").raise_for_status().json()["data"]
    assert list(Path(plain["user_data_dir"]).iterdir()) == []
    assert extension_ids(plain["id"]) == []

    copy = client.post(
        f"/api/v1/profiles/{source['id']}/duplicate", json={"parts": ["bookmarks", "extensions"]}
    ).raise_for_status().json()["data"]
    assert (Path(copy["user_data_dir"]) / "Default" / "Bookmarks").is_file()
    assert extension_ids(copy["id"]) == ["ext_a"]


def test_duplicate_with_data_refuses_a_running_source_without_leaving_a_copy(client):
    source = create(client, "源")
    mark_running(source["id"])

    response = client.post(f"/api/v1/profiles/{source['id']}/duplicate", json={"parts": ["cookies"]})
    assert response.status_code == 409
    with db.session() as conn:
        names = [row["name"] for row in conn.execute("SELECT name FROM profiles").fetchall()]
    assert names == ["源"]


def test_data_reservation_is_exclusive_and_released(client):
    profile = create(client, "源")
    with launcher.reserve_profiles_for_data([profile["id"]]):
        with pytest.raises(launcher.LaunchError) as busy:
            with launcher.reserve_profiles_for_data([profile["id"]]):
                pass
        assert busy.value.code == "PROFILE_BUSY"
    with launcher.reserve_profiles_for_data([profile["id"]]):
        pass


def test_hibernate_tab_capture_reads_real_pages(monkeypatch, tmp_path):
    class FakeSession:
        def __init__(self, profile_dir, timeout=30.0):
            assert timeout == 1.8

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

        def page_targets(self):
            return [
                {"url": "https://example.com/a", "title": "A"},
                {"url": "https://example.com/a", "title": "A again"},
                {"url": "chrome://newtab/", "title": "New tab"},
                {"url": "http://127.0.0.1:8000/workbench/ss_1/sig", "title": "Workbench"},
            ]

    monkeypatch.setattr(memory_governor.cdp, "CDPBrowserSession", FakeSession)
    assert memory_governor.capture_open_tabs(tmp_path) == [{"url": "https://example.com/a", "title": "A"}]

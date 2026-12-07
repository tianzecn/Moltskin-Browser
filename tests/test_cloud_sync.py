"""Account sync: sign-in, encrypted upload/download between devices, revisions and safety checks.

The sync server lives in a separate repository, so these tests run the client against an
in-memory server that follows the same protocol (revisions, leases, invites, device tokens).
"""

import base64
import hashlib
import io
import json
from pathlib import Path
import secrets
import shutil
import tarfile

import httpx
import pytest
from fastapi.testclient import TestClient

from moltskin.services.core import cloud_account, cloud_snapshot, cookies, db, main, recycle, secret_store
from moltskin.services.core.security import get_token

SERVER = "https://sync.test"
INVITE = "MSK-TEST01-TEST01"
PASSWORD = "correct horse battery"


class FakeSyncServer:
    """Just enough of the sync server protocol, keeping only what a real server would see."""

    def __init__(self):
        self.invites = {INVITE}
        self.users: dict[str, dict] = {}
        self.devices: dict[str, dict] = {}
        self.workspaces: dict[str, dict] = {}
        self.profiles: dict[tuple[str, str], dict] = {}
        self.uploads: dict[str, dict] = {}
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        request.read()
        self.requests.append(request)
        path = request.url.path
        body = json.loads(request.content) if request.headers.get("content-type") == "application/json" else None
        method = request.method
        if path == "/api/v1/auth/prelogin":
            user = self.users.get(body["email"])
            kdf = user["kdf"] if user else {"alg": "argon2id", "memory_kib": 65536, "iterations": 3, "lanes": 4,
                                            "salt": base64.b64encode(hashlib.sha256(body["email"].encode()).digest()[:16]).decode()}
            return self.ok({"kdf": kdf})
        if path == "/api/v1/auth/register":
            if body["invite_code"] not in self.invites:
                return self.error(403, "INVALID_INVITE", "邀请码无效或已被使用")
            self.invites.discard(body["invite_code"])
            workspace_id = f"ws_{len(self.workspaces) + 1}"
            self.users[body["email"]] = {**body, "id": f"usr_{len(self.users) + 1}"}
            self.workspaces[workspace_id] = {"owner": body["email"], "wrapped": body["wrapped_workspace_key"]}
            return self.ok({**self.issue(body["email"], body["device"]), "user": {"email": body["email"]}})
        if path == "/api/v1/auth/login":
            user = self.users.get(body["email"])
            if user is None or user["auth_key"] != body["auth_key"]:
                return self.error(401, "INVALID_CREDENTIALS", "邮箱或密码错误")
            return self.ok({**self.issue(body["email"], body["device"]), "user": {"email": body["email"]},
                            "kdf": user["kdf"], "wrapped_account_key": user["wrapped_account_key"]})
        device = self.devices.get(request.headers.get("authorization", "")[7:])
        if device is None:
            return self.error(401, "UNAUTHORIZED", "登录已失效，请重新登录")
        if path == "/api/v1/auth/logout":
            self.devices = {token: d for token, d in self.devices.items() if d is not device}
            return self.ok({"logged_out": True})
        if path == "/api/v1/account":
            workspaces = [{"id": ws, "name": "个人空间", "role": "owner", "wrapped_workspace_key": w["wrapped"]}
                          for ws, w in self.workspaces.items() if w["owner"] == device["email"]]
            used = sum(len(p["blob"]) for p in self.profiles.values())
            return self.ok({"device_id": device["id"], "quota_bytes": 2 << 30, "used_bytes": used, "workspaces": workspaces})
        parts = path.split("/")  # /api/v1/workspaces/{ws}/profiles[/{id}[/blob|/commit]]
        workspace_id = parts[4]
        if self.workspaces[workspace_id]["owner"] != device["email"]:
            return self.error(404, "WORKSPACE_NOT_FOUND", "空间不存在")
        if len(parts) == 6:
            return self.ok([self.view(pid, row, device) for (ws, pid), row in self.profiles.items() if ws == workspace_id])
        profile_id = parts[6]
        action = parts[7] if len(parts) > 7 else ""
        row = self.profiles.get((workspace_id, profile_id))
        if action == "blob" and method == "PUT":
            upload_id = f"up_{secrets.token_hex(4)}"
            self.uploads[upload_id] = {"profile": profile_id, "device": device["id"], "data": request.content}
            return self.ok({"upload_id": upload_id, "size": len(request.content)})
        if action == "blob":
            return httpx.Response(200, content=row["blob"],
                                  headers={"X-Revision": str(row["revision"]), "X-Blob-Sha256": row["sha"]})
        if action == "commit":
            upload = self.uploads.pop(body["upload_id"])
            current = row["revision"] if row else 0
            if current != body["base_revision"]:
                return self.error(409, "REVISION_CONFLICT", "云端已有更新的版本，请先同步下来", current_revision=current)
            if row and row.get("lease") and row["lease"] != device["id"]:
                return self.error(409, "PROFILE_IN_USE", "该环境正在设备「其他电脑」上使用")
            self.profiles[(workspace_id, profile_id)] = {
                "revision": current + 1, "wrapped_key": body["wrapped_key"], "meta": body["meta"],
                "blob": upload["data"], "sha": hashlib.sha256(upload["data"]).hexdigest(),
                "updated_by": device["name"], "lease": row.get("lease") if row else None,
            }
            return self.ok(self.view(profile_id, self.profiles[(workspace_id, profile_id)], device))
        if method == "DELETE":
            del self.profiles[(workspace_id, profile_id)]
            return self.ok({"deleted": profile_id})
        raise AssertionError(f"unexpected request {method} {path}")

    def issue(self, email, device):
        token = secrets.token_urlsafe(16)
        self.devices[token] = {"id": f"dev_{len(self.devices) + 1}", "email": email, "name": device["name"]}
        return {"token": token, "device_id": self.devices[token]["id"]}

    def view(self, profile_id, row, device):
        lease = row.get("lease")
        return {"id": profile_id, "revision": row["revision"], "wrapped_key": row["wrapped_key"], "meta": row["meta"],
                "blob_size": len(row["blob"]), "blob_sha256": row["sha"], "updated_at": "2026-12-07T00:00:00+00:00",
                "updated_by": {"device_name": row["updated_by"]},
                "lease": {"device_name": "其他电脑", "mine": lease == device["id"]} if lease else None}

    @staticmethod
    def ok(data):
        return httpx.Response(200, json={"data": data})

    @staticmethod
    def error(status, code, message, **extra):
        return httpx.Response(status, json={"error": {"code": code, "message": message, **extra}})


@pytest.fixture
def server(monkeypatch):
    fake = FakeSyncServer()
    monkeypatch.setattr(cloud_account, "transport", httpx.MockTransport(fake))
    return fake


@pytest.fixture
def client(data_dir, server):
    with TestClient(main.app, headers={"Authorization": f"Bearer {get_token()}"}) as api:
        yield api


def register(client):
    response = client.post("/api/v1/cloud/register", json={
        "server_url": SERVER, "invite_code": INVITE, "email": "ops@example.com", "password": PASSWORD,
    })
    assert response.status_code == 200, response.text
    return response.json()["data"]


def create_profile(client, name, **fields):
    response = client.post("/api/v1/profiles", json={"name": name, "engine": "chromium", **fields})
    response.raise_for_status()
    return response.json()["data"]


def seed_browser_state(profile):
    base = Path(profile["user_data_dir"])
    (base / "Default" / "Local Storage" / "leveldb").mkdir(parents=True, exist_ok=True)
    (base / "Default" / "Local Storage" / "leveldb" / "000003.log").write_bytes(b"local-storage-secret")
    (base / "Default" / "Bookmarks").write_text(json.dumps({"roots": {"bookmark_bar": {"children": [
        {"name": "Seller Central Bookmark", "type": "url", "url": "https://sellercentral.example/"}]}}}))
    cookies.write_chromium_cookies(base, [
        {"name": "session", "value": "cookie-secret-value", "domain": ".shop.example", "path": "/",
         "expires": 4102444800, "secure": True, "httpOnly": True, "sameSite": "lax"},
    ])


def add_extension(profile_id, ext_id="ext_cloudtest1"):
    from moltskin.services.core import extensions

    root = extensions.addon_dir(ext_id)
    root.mkdir(parents=True, exist_ok=True)
    (root / "manifest.json").write_text(json.dumps({"name": "Helper", "version": "1.2", "manifest_version": 3}))
    (root / "content.js").write_text("console.log('helper')")
    with db.session() as conn:
        conn.execute("INSERT INTO extensions(id, name, version, created_at) VALUES (?, 'Helper', '1.2', ?)", (ext_id, db.now()))
        conn.execute("INSERT INTO profile_extensions(profile_id, ext_id) VALUES (?, ?)", (profile_id, ext_id))


def forget_locally(profile_id, ext_id="ext_cloudtest1"):
    """Make this installation look like a new device that has never had the profile."""
    from moltskin.services.core import extensions

    with db.session() as conn:
        conn.execute("BEGIN IMMEDIATE")
        directory = recycle.remove_profile_record(conn, profile_id, True)
        conn.execute("DELETE FROM extensions WHERE id=?", (ext_id,))
        conn.execute("DELETE FROM proxies")
        conn.execute("DELETE FROM groups")
    shutil.rmtree(directory)
    shutil.rmtree(extensions.addon_dir(ext_id))


def mark_running(profile_id):
    with db.session() as conn:
        conn.execute("INSERT INTO sessions(id, profile_id, state, started_at) VALUES (?, ?, 'running', ?)",
                     (f"ss_{profile_id}", profile_id, db.now()))


def test_register_sign_in_and_out_keep_the_password_and_keys_off_the_server(client, server):
    registered = register(client)
    assert registered["account"]["signed_in"] and registered["account"]["email"] == "ops@example.com"
    assert len(registered["recovery_code"].replace("-", "")) == 26

    with db.session() as conn:
        row = conn.execute("SELECT * FROM cloud_account").fetchone()
    assert secret_store.is_encrypted(row["device_token"]) and secret_store.is_encrypted(row["workspace_key"])
    sent = b"".join(request.content for request in server.requests)
    assert PASSWORD.encode() not in sent and registered["recovery_code"].encode() not in sent

    assert client.get("/api/v1/settings").text.find(row["device_token"]) == -1
    assert client.post("/api/v1/cloud/logout").json()["data"] == {"signed_out": True, "server_signed_out": True}
    assert not server.devices
    assert client.get("/api/v1/cloud/account").json()["data"]["signed_in"] is False

    wrong = client.post("/api/v1/cloud/login", json={"server_url": SERVER, "email": "ops@example.com", "password": "nope"})
    assert wrong.status_code == 401 and wrong.json()["error"]["code"] == "INVALID_CREDENTIALS"
    again = client.post("/api/v1/cloud/login", json={"server_url": SERVER, "email": "ops@example.com", "password": PASSWORD})
    assert again.status_code == 200 and again.json()["data"]["usage"]["quota_bytes"] == 2 << 30


def test_recovery_code_sets_a_new_password(client, server):
    recovery_code = register(client)["recovery_code"]
    client.post("/api/v1/cloud/logout")
    server_recover = {}

    def recover_routes(request):
        request.read()
        body = json.loads(request.content) if request.content else {}
        user = server.users.get(body.get("email", ""))
        if request.url.path == "/api/v1/auth/recover/start":
            assert user["recovery_auth_key"] == body["recovery_auth_key"]
            return server.ok({"recovery_wrapped_key": user["recovery_wrapped_key"]})
        if request.url.path == "/api/v1/auth/recover/finish":
            server_recover.update(body)
            user.update(kdf=body["kdf"], auth_key=body["auth_key"], wrapped_account_key=body["wrapped_account_key"])
            return server.ok({**server.issue(body["email"], body["device"]), "user": {"email": body["email"]}})
        return server(request)

    cloud_account.transport = httpx.MockTransport(recover_routes)
    response = client.post("/api/v1/cloud/recover", json={
        "server_url": SERVER, "email": "ops@example.com", "recovery_code": recovery_code.lower(), "new_password": "a brand new one",
    })
    assert response.status_code == 200, response.text
    client.post("/api/v1/cloud/logout")
    login = client.post("/api/v1/cloud/login", json={"server_url": SERVER, "email": "ops@example.com", "password": "a brand new one"})
    assert login.status_code == 200, login.text


def test_upload_then_download_on_a_new_device_restores_the_whole_profile(client, server):
    register(client)
    group = client.post("/api/v1/groups", json={"name": "TikTok 美区"}).json()["data"]
    proxy = client.post("/api/v1/proxies", json={
        "name": "US Residential", "protocol": "socks5", "host": "203.0.113.9", "port": 1080,
        "username": "user1", "password": "proxy-secret",
    }).json()["data"]
    profile = create_profile(client, "美区主号", group_id=group["id"], proxy_id=proxy["id"],
                             startup_page="custom", startup_urls=["https://www.tiktok.com/"])
    seed_browser_state(profile)
    add_extension(profile["id"])

    uploaded = client.post(f"/api/v1/cloud/profiles/{profile['id']}/upload")
    assert uploaded.status_code == 200, uploaded.text
    assert uploaded.json()["data"]["revision"] == 1 and uploaded.json()["data"]["cookies"] == 1
    stored = server.profiles[next(iter(server.profiles))]
    for secret in (b"cookie-secret-value", b"local-storage-secret", b"Seller Central Bookmark", b"proxy-secret",
                   "美区主号".encode()):
        assert secret not in stored["blob"] and secret not in stored["meta"].encode()

    forget_locally(profile["id"])
    listed = client.get("/api/v1/cloud/profiles").json()["data"]["items"]
    assert [(item["name"], item["state"]) for item in listed] == [("美区主号", "not_downloaded")]

    downloaded = client.post(f"/api/v1/cloud/profiles/{profile['id']}/download")
    assert downloaded.status_code == 200, downloaded.text
    assert downloaded.json()["data"]["created"] is True

    restored = client.get(f"/api/v1/profiles/{profile['id']}").json()["data"]
    assert restored["name"] == "美区主号" and restored["group"]["name"] == "TikTok 美区"
    assert restored["startup_urls"] == ["https://www.tiktok.com/"]
    base = Path(restored["user_data_dir"])
    assert b"Seller Central Bookmark" in (base / "Default" / "Bookmarks").read_bytes()
    assert (base / "Default" / "Local Storage" / "leveldb" / "000003.log").read_bytes() == b"local-storage-secret"
    assert [c["value"] for c in cookies.read_chromium_cookies(base)] == ["cookie-secret-value"]
    with db.session() as conn:
        proxy_row = conn.execute("SELECT * FROM proxies WHERE id=?", (restored["proxy"]["id"],)).fetchone()
        ext_ids = [r[0] for r in conn.execute("SELECT ext_id FROM profile_extensions WHERE profile_id=?", (profile["id"],))]
    assert proxy_row["host"] == "203.0.113.9" and secret_store.decrypt(proxy_row["password"]) == "proxy-secret"
    from moltskin.services.core import extensions
    assert ext_ids == ["ext_cloudtest1"] and (extensions.addon_dir("ext_cloudtest1") / "content.js").is_file()
    assert client.get("/api/v1/cloud/profiles").json()["data"]["items"][0]["state"] == "synced"


def test_an_upload_based_on_an_old_revision_is_refused_until_forced(client, server):
    register(client)
    profile = create_profile(client, "共享号")
    assert client.post(f"/api/v1/cloud/profiles/{profile['id']}/upload").status_code == 200
    row = next(iter(server.profiles.values()))
    row["revision"] = 2  # another device uploaded meanwhile
    assert client.get("/api/v1/cloud/profiles").json()["data"]["items"][0]["state"] == "cloud_newer"

    stale = client.post(f"/api/v1/cloud/profiles/{profile['id']}/upload")
    assert stale.status_code == 409 and stale.json()["error"]["code"] == "REVISION_CONFLICT"
    assert row["revision"] == 2

    forced = client.post(f"/api/v1/cloud/profiles/{profile['id']}/upload", json={"force": True})
    assert forced.status_code == 200 and forced.json()["data"]["revision"] == 3

    row = next(iter(server.profiles.values()))
    row["lease"] = "dev_other"
    held = client.post(f"/api/v1/cloud/profiles/{profile['id']}/upload")
    assert held.status_code == 409 and held.json()["error"]["code"] == "PROFILE_IN_USE"
    assert client.get("/api/v1/cloud/profiles").json()["data"]["items"][0]["in_use_by"] == "其他电脑"


def test_downloading_a_profile_from_another_os_needs_confirmation(client, server, monkeypatch):
    register(client)
    profile = create_profile(client, "Windows 号")
    other_os = "windows" if cloud_account.host_os() != "windows" else "macos"
    with monkeypatch.context() as patched:
        patched.setattr(cloud_account, "host_os", lambda: other_os)
        assert client.post(f"/api/v1/cloud/profiles/{profile['id']}/upload").status_code == 200

    refused = client.post(f"/api/v1/cloud/profiles/{profile['id']}/download")
    assert refused.status_code == 409
    assert refused.json()["error"]["code"] == "CROSS_OS_CONFIRM_REQUIRED"
    assert refused.json()["error"]["profile_os"] == other_os
    confirmed = client.post(f"/api/v1/cloud/profiles/{profile['id']}/download", json={"confirm_cross_os": True})
    assert confirmed.status_code == 200 and confirmed.json()["data"]["created"] is False


def test_a_running_profile_is_neither_uploaded_nor_overwritten(client, server):
    register(client)
    profile = create_profile(client, "运行中")
    assert client.post(f"/api/v1/cloud/profiles/{profile['id']}/upload").status_code == 200
    mark_running(profile["id"])
    for action in ("upload", "download"):
        response = client.post(f"/api/v1/cloud/profiles/{profile['id']}/{action}")
        assert response.status_code == 409 and response.json()["error"]["code"] == "PROFILE_RUNNING", action


def test_a_device_signed_out_on_the_server_is_signed_out_here(client, server):
    register(client)
    server.devices.clear()
    response = client.get("/api/v1/cloud/profiles")
    assert response.status_code == 401 and response.json()["error"]["code"] == "CLOUD_SIGNED_OUT"
    assert client.get("/api/v1/cloud/account").json()["data"]["signed_in"] is False


def test_deleting_a_cloud_profile_keeps_the_local_one(client, server):
    register(client)
    profile = create_profile(client, "临时号")
    client.post(f"/api/v1/cloud/profiles/{profile['id']}/upload")
    assert client.delete(f"/api/v1/cloud/profiles/{profile['id']}").status_code == 200
    assert not server.profiles
    assert client.get(f"/api/v1/profiles/{profile['id']}").status_code == 200
    assert client.post(f"/api/v1/cloud/profiles/{profile['id']}/upload").json()["data"]["revision"] == 1


def _tar(members: dict[str, bytes], *, symlink: str = "") -> bytes:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as tar:
        for name, data in members.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
        if symlink:
            info = tarfile.TarInfo(symlink)
            info.type = tarfile.SYMTYPE
            info.linkname = "/etc/passwd"
            tar.addfile(info)
    return buffer.getvalue()


VALID = {"profile.json": json.dumps({"format": 1, "os": "macos", "profile": {"name": "x"}, "extensions": []}).encode(),
         "cookies.json": b"[]"}


@pytest.mark.parametrize("archive", [
    _tar({**VALID, "data/../../escape": b"x"}),
    _tar({**VALID, "data/Default/Login Data": b"x"}),
    _tar({**VALID, "data/Local State": b"x"}),
    _tar({**VALID, "extensions/../evil/manifest.json": b"x"}),
    _tar({**VALID, "notes.txt": b"x"}),
    _tar(VALID, symlink="data/Default/Bookmarks"),
    _tar({"cookies.json": b"[]"}),
    _tar({**VALID, "profile.json": json.dumps({"format": 99, "profile": {}, "extensions": []}).encode()}),
    _tar({**VALID, "profile.json": json.dumps({"format": 1, "profile": {}, "extensions": [{"id": "ext_gone"}]}).encode()}),
])
def test_snapshots_with_unsafe_or_unexpected_content_are_rejected(tmp_path, archive):
    source = tmp_path / "snapshot.tgz"
    source.write_bytes(archive)
    with pytest.raises(cloud_snapshot.SnapshotError):
        cloud_snapshot.unpack(source, tmp_path / "out")
    assert not (tmp_path / "escape").exists()


@pytest.mark.parametrize("url, ok", [
    ("https://sync.example.com", True),
    ("http://127.0.0.1:8080", True),
    ("http://sync.example.com", False),
    ("ftp://sync.example.com", False),
    ("https://user:pw@sync.example.com", False),
])
def test_server_address_must_use_https_except_on_this_machine(url, ok):
    if ok:
        assert cloud_account.normalize_server(url + "/") == url
    else:
        with pytest.raises(cloud_account.CloudError):
            cloud_account.normalize_server(url)

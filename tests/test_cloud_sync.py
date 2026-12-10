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
import time

import httpx
import pytest
from fastapi.testclient import TestClient

from moltskin.services.core import cloud_account, cloud_snapshot, cookies, db, main, open_tabs, recycle, secret_store
from moltskin.services.core.security import get_token

SERVER = "https://sync.test"
INVITE = "MSK-TEST01-TEST01"
PASSWORD = "correct horse battery"


class FakeSyncServer:
    """Just enough of the sync server protocol, keeping only what a real server would see.

    Workspaces have members with roles; members and use-only members reach only the
    profiles assigned to them, as on the real server.
    """

    MANAGERS = ("owner", "admin")

    def __init__(self):
        self.invites = {INVITE}
        self.users: dict[str, dict] = {}
        self.devices: dict[str, dict] = {}
        self.workspaces: dict[str, dict] = {}
        self.profiles: dict[tuple[str, str], dict] = {}
        self.access: set[tuple[str, str, str]] = set()  # (workspace, profile, email)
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
            self.users[body["email"]] = {**body, "id": f"usr_{len(self.users) + 1}"}
            self.add_workspace("个人空间", "personal", body["email"], body["wrapped_workspace_key"])
            return self.ok({**self.issue(body["email"], body["device"]), "user": self.user_view(body["email"])})
        if path == "/api/v1/auth/login":
            user = self.users.get(body["email"])
            if user is None or user["auth_key"] != body["auth_key"]:
                return self.error(401, "INVALID_CREDENTIALS", "邮箱或密码错误")
            return self.ok({**self.issue(body["email"], body["device"]), "user": self.user_view(body["email"]),
                            "kdf": user["kdf"], "wrapped_account_key": user["wrapped_account_key"]})
        device = self.devices.get(request.headers.get("authorization", "")[7:])
        if device is None:
            return self.error(401, "UNAUTHORIZED", "登录已失效，请重新登录")
        email = device["email"]
        if path == "/api/v1/auth/logout":
            self.devices = {token: d for token, d in self.devices.items() if d is not device}
            return self.ok({"logged_out": True})
        if path == "/api/v1/account":
            return self.ok(self.account_view(device))
        if path == "/api/v1/account/keypair":
            self.users[email]["keypair"] = body
            return self.ok({"public_key": body["public_key"]})
        if path == "/api/v1/workspaces":
            workspace_id = self.add_workspace(body["name"], "team", email, body["wrapped_workspace_key"])
            return self.ok({"id": workspace_id, "name": body["name"], "kind": "team", "role": "owner"})
        parts = path.split("/")  # /api/v1/workspaces/{ws}[/profiles|/members ...]
        workspace_id = parts[4]
        ws = self.workspaces.get(workspace_id)
        member = ws["members"].get(email) if ws else None
        if member is None:
            return self.error(404, "WORKSPACE_NOT_FOUND", "空间不存在")
        role = member["role"]
        if len(parts) == 5 and method == "DELETE":
            del self.workspaces[workspace_id]
            self.profiles = {key: row for key, row in self.profiles.items() if key[0] != workspace_id}
            return self.ok({"deleted": workspace_id})
        if parts[5] == "members":
            return self.members_route(method, parts, body, workspace_id, ws, email, role)
        if len(parts) == 6:
            return self.ok([self.view(pid, row, device) for (wid, pid), row in self.profiles.items()
                            if wid == workspace_id and self.reaches(workspace_id, pid, email, role)])
        profile_id = parts[6]
        action = parts[7] if len(parts) > 7 else ""
        row = self.profiles.get((workspace_id, profile_id))
        if row is not None and not self.reaches(workspace_id, profile_id, email, role):
            return self.error(404, "PROFILE_NOT_FOUND", "云端没有这个环境")
        if row is None and action in ("blob", "commit") and role == "use_only":
            return self.error(403, "FORBIDDEN", "仅使用权限不能向团队上传新环境")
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
            if row is None and role not in self.MANAGERS:
                self.access.add((workspace_id, profile_id, email))
            return self.ok(self.view(profile_id, self.profiles[(workspace_id, profile_id)], device))
        if row is None:
            return self.error(404, "PROFILE_NOT_FOUND", "云端没有这个环境")
        if action == "lease":
            if method == "POST":
                if row.get("lease") and row["lease"] != device["id"] and not body.get("force"):
                    return self.error(409, "PROFILE_IN_USE", "该环境正在设备「其他电脑」上使用")
                row["lease"] = device["id"]
                return self.ok({"expires_at": "2026-12-07T00:10:00+00:00", "revision": row["revision"], "taken_over": None})
            if row.get("lease") == device["id"]:
                row["lease"] = None
            return self.ok({"released": True})
        if method == "DELETE":
            if role not in self.MANAGERS:
                return self.error(403, "FORBIDDEN", "只有团队拥有者和管理员可以删除云端环境")
            del self.profiles[(workspace_id, profile_id)]
            return self.ok({"deleted": profile_id})
        raise AssertionError(f"unexpected request {method} {path}")

    def members_route(self, method, parts, body, workspace_id, ws, email, role):
        target = next((e for e, u in self.users.items() if len(parts) > 6 and u["id"] == parts[6]), None)
        if method == "DELETE" and target == email:
            del ws["members"][email]  # leaving
            return self.ok({"removed": self.users[email]["id"]})
        if role not in self.MANAGERS:
            return self.error(403, "FORBIDDEN", "只有团队拥有者和管理员可以管理成员")
        if len(parts) == 6 and method == "GET":
            return self.ok([
                {"user_id": self.users[e]["id"], "email": e, "role": m["role"], "self": e == email,
                 "profile_ids": sorted(p for w, p, who in self.access if w == workspace_id and who == e)}
                for e, m in ws["members"].items()
            ])
        if parts[-1] == "lookup":
            user = self.users.get(body["email"])
            if user is None:
                return self.error(404, "USER_NOT_FOUND", "这个邮箱还没有注册 Moltskin 同步账号")
            return self.ok({"user_id": user["id"], "email": body["email"], "public_key": user["keypair"]["public_key"]})
        if len(parts) == 6 and method == "POST":
            new = next(e for e, u in self.users.items() if u["id"] == body["user_id"])
            ws["members"][new] = {"role": body["role"], "wrapped": body["wrapped_workspace_key"], "key_wrapping": "public"}
            return self.ok({"user_id": body["user_id"], "email": new, "role": body["role"]})
        if parts[-1] == "profiles":
            self.access = {a for a in self.access if not (a[0] == workspace_id and a[2] == target)}
            self.access |= {(workspace_id, pid, target) for pid in body["profile_ids"]}
            return self.ok({"user_id": parts[6], "profile_ids": body["profile_ids"]})
        if method == "PATCH":
            ws["members"][target]["role"] = body["role"]
            return self.ok({"user_id": parts[6], "role": body["role"]})
        if method == "DELETE":
            del ws["members"][target]
            return self.ok({"removed": parts[6]})
        raise AssertionError(f"unexpected members request {method} {parts}")

    def add_workspace(self, name, kind, owner, wrapped):
        workspace_id = f"ws_{len(self.workspaces) + 1}"
        self.workspaces[workspace_id] = {"name": name, "kind": kind, "owner": owner,
                                         "members": {owner: {"role": "owner", "wrapped": wrapped, "key_wrapping": "account"}}}
        return workspace_id

    def reaches(self, workspace_id, profile_id, email, role):
        return role in self.MANAGERS or (workspace_id, profile_id, email) in self.access

    def user_view(self, email):
        return {"id": self.users[email]["id"], "email": email}

    def account_view(self, device):
        email = device["email"]
        workspaces = [
            {"id": wid, "name": ws["name"], "kind": ws["kind"], "role": ws["members"][email]["role"],
             "wrapped_workspace_key": ws["members"][email]["wrapped"], "key_wrapping": ws["members"][email]["key_wrapping"],
             "owner_email": ws["owner"], "member_count": len(ws["members"])}
            for wid, ws in self.workspaces.items() if email in ws["members"]
        ]
        used = sum(len(p["blob"]) for (wid, _), p in self.profiles.items() if self.workspaces[wid]["owner"] == email)
        return {"user": self.user_view(email), "device_id": device["id"], "keypair": self.users[email].get("keypair"),
                "quota_bytes": 2 << 30, "used_bytes": used, "workspaces": workspaces}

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
        # A new device has no sync record either (a record without the profile means "deleted here").
        conn.execute("DELETE FROM cloud_profiles WHERE profile_id=?", (profile_id,))
        conn.execute("CREATE TABLE IF NOT EXISTS vault_items(id TEXT PRIMARY KEY)")  # created lazily by the vault
        conn.execute("DELETE FROM vault_items WHERE profile_id=?", (profile_id,))
    shutil.rmtree(directory)
    if extensions.addon_dir(ext_id).exists():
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
    assert secret_store.is_encrypted(row["device_token"]) and secret_store.is_encrypted(row["account_key"])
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
                             startup_page="custom", startup_urls=["https://www.tiktok.com/"],
                             modules=["social", "ecommerce"])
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
    assert restored["modules"] == ["social", "ecommerce"]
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


def test_the_list_names_local_profiles_not_yet_uploaded_and_flags_same_named_cloud_copies(client, server):
    """Upload all works from this list; a same-named cloud copy came from another device."""
    register(client)
    uploaded = create_profile(client, "已上传")
    client.post(f"/api/v1/cloud/profiles/{uploaded['id']}/upload").raise_for_status()
    elsewhere = create_profile(client, "TikTok Main")
    client.post(f"/api/v1/cloud/profiles/{elsewhere['id']}/upload").raise_for_status()
    forget_locally(elsewhere["id"])  # now only in the cloud, as if uploaded by another device
    same_name = create_profile(client, "TikTok Main ")
    local_only = create_profile(client, "只在本机")

    unsynced = client.get("/api/v1/cloud/profiles").json()["data"]["unsynced"]
    mine = {item["id"]: item for item in unsynced if item["id"] in {uploaded["id"], elsewhere["id"], same_name["id"], local_only["id"]}}
    assert set(mine) == {same_name["id"], local_only["id"]}
    assert mine[same_name["id"]]["cloud_copy"]["id"] == elsewhere["id"]
    assert mine[same_name["id"]]["cloud_copy"]["on_this_device"] is False
    assert mine[local_only["id"]]["cloud_copy"] is None

    # Auto sync brings the other device's copy here; it stays the match, now on this device.
    client.post(f"/api/v1/cloud/profiles/{elsewhere['id']}/download").raise_for_status()
    unsynced = client.get("/api/v1/cloud/profiles").json()["data"]["unsynced"]
    match = next(item for item in unsynced if item["id"] == same_name["id"])["cloud_copy"]
    assert match["id"] == elsewhere["id"] and match["on_this_device"] is True

    client.post(f"/api/v1/cloud/profiles/{local_only['id']}/upload").raise_for_status()
    unsynced = client.get("/api/v1/cloud/profiles").json()["data"]["unsynced"]
    assert local_only["id"] not in {item["id"] for item in unsynced}


def test_a_local_profile_under_the_id_of_another_devices_upload_moves_aside_with_its_data(client, server):
    """Starter profiles have the same fixed IDs on every install; this device's own copy is kept whole."""
    register(client)
    profile = create_profile(client, "TikTok · 短视频主号", account_username="cloud@example.com")
    pid = profile["id"]
    base = Path(profile["user_data_dir"])
    (base / "Default").mkdir(parents=True, exist_ok=True)
    (base / "Default" / "History").write_bytes(b"cloud-history")
    client.post(f"/api/v1/cloud/profiles/{pid}/upload").raise_for_status()
    # As on a second device: its own profile under the same ID, never linked to the cloud copy.
    cloud_transfer.forget(client.get("/api/v1/cloud/profiles").json()["data"]["items"][0]["workspace_id"], pid)
    client.patch(f"/api/v1/profiles/{pid}", json={"account_username": "local@example.com",
                                                   "account_password": "local-pass"}).raise_for_status()
    (base / "Default" / "History").write_bytes(b"local-history")
    with db.session() as conn:
        sort_order = conn.execute("SELECT sort_order FROM profiles WHERE id=?", (pid,)).fetchone()["sort_order"]

    item = next(i for i in client.get("/api/v1/cloud/profiles").json()["data"]["unsynced"] if i["id"] == pid)
    assert item["cloud_copy"]["id"] == pid
    assert item["cloud_copy"]["same_id"] is True and item["cloud_copy"]["on_this_device"] is False

    detached = client.post(f"/api/v1/cloud/profiles/{pid}/detach")
    assert detached.status_code == 200, detached.text
    new_id = detached.json()["data"]["id"]
    assert new_id != pid
    with db.session() as conn:
        assert conn.execute("SELECT 1 FROM profiles WHERE id=?", (pid,)).fetchone() is None
        row = conn.execute("SELECT * FROM profiles WHERE id=?", (new_id,)).fetchone()
    assert row["name"] == "TikTok · 短视频主号" and row["sort_order"] == sort_order
    assert row["account_username"] == "local@example.com"
    assert secret_store.decrypt(row["account_password"]) == "local-pass"
    assert (Path(row["user_data_dir"]) / "Default" / "History").read_bytes() == b"local-history"
    assert not base.exists()

    # Now an ordinary same-named profile; the cloud copy can come here next to it.
    item = next(i for i in client.get("/api/v1/cloud/profiles").json()["data"]["unsynced"] if i["id"] == new_id)
    assert item["cloud_copy"]["id"] == pid and item["cloud_copy"]["same_id"] is False
    client.post(f"/api/v1/cloud/profiles/{pid}/download").raise_for_status()
    with db.session() as conn:
        cloud_row = conn.execute("SELECT * FROM profiles WHERE id=?", (pid,)).fetchone()
    assert cloud_row["account_username"] == "cloud@example.com"
    assert (Path(cloud_row["user_data_dir"]) / "Default" / "History").read_bytes() == b"cloud-history"

    refused = client.post(f"/api/v1/cloud/profiles/{pid}/detach")
    assert refused.status_code == 409 and refused.json()["error"]["code"] == "ALREADY_SYNCED"


TOTP_SECRET = "JBSWY3DPEHPK3PXP"


def test_logins_vault_entries_open_tabs_and_history_travel_with_the_profile(client, server, monkeypatch):
    register(client)
    profile = create_profile(client, "带账号的号", account_username="seller@example.com",
                             account_password="account-pass-1", totp_secret=TOTP_SECRET)
    pid = profile["id"]
    entry = client.post("/api/v1/vault", json={
        "title": "Seller Central", "platform": "amazon", "username": "seller-2",
        "password": "vault-pass-2", "totp_secret": TOTP_SECRET, "profile_id": pid,
    }).json()["data"]
    unbound = client.post("/api/v1/vault", json={"title": "Personal mail", "password": "not-synced"}).json()["data"]
    base = Path(profile["user_data_dir"])
    (base / "Default").mkdir(parents=True, exist_ok=True)
    (base / "Default" / "History").write_bytes(b"history-visited-shop")
    assert client.post(f"/api/v1/cloud/profiles/{pid}/upload").status_code == 200

    # While the browser runs, its web tabs are recorded (not Moltskin's workbench or internal pages).
    monkeypatch.setattr(open_tabs.cdp, "list_pages", lambda directory, timeout: [
        {"url": "https://sellercentral.example/orders", "title": "Orders"},
        {"url": "chrome://newtab/", "title": "New Tab"},
        {"url": "http://127.0.0.1:8765/workbench/abc", "title": "Workbench"},
        {"url": "https://sellercentral.example/orders", "title": "Orders again"},
        {"url": "https://shop.example/", "title": "Shop"},
    ])
    open_tabs.record_now(pid, base)
    uploaded = client.post(f"/api/v1/cloud/profiles/{pid}/upload")
    assert uploaded.status_code == 200, uploaded.text
    assert uploaded.json()["data"]["tabs"] == 2 and uploaded.json()["data"]["vault_items"] == 1
    blob = server.profiles[next(iter(server.profiles))]["blob"]
    for secret in (b"account-pass-1", b"vault-pass-2", TOTP_SECRET.encode(), b"history-visited-shop", b"sellercentral"):
        assert secret not in blob

    forget_locally(pid)
    downloaded = client.post(f"/api/v1/cloud/profiles/{pid}/download")
    assert downloaded.status_code == 200, downloaded.text
    assert downloaded.json()["data"]["vault_items"] == 1 and downloaded.json()["data"]["tabs"] == 2

    with db.session() as conn:
        row = conn.execute("SELECT * FROM profiles WHERE id=?", (pid,)).fetchone()
        entries = conn.execute("SELECT * FROM vault_items ORDER BY id").fetchall()
    assert row["account_username"] == "seller@example.com"
    assert secret_store.decrypt(row["account_password"]) == "account-pass-1"
    assert secret_store.decrypt(row["totp_secret"]) == TOTP_SECRET
    by_id = {e["id"]: e for e in entries}
    assert by_id[entry["id"]]["profile_id"] == pid and by_id[entry["id"]]["username"] == "seller-2"
    assert secret_store.decrypt(by_id[entry["id"]]["password_enc"]) == "vault-pass-2"
    assert unbound["id"] in by_id  # entries not bound to the profile are left alone
    assert (Path(row["user_data_dir"]) / "Default" / "History").read_bytes() == b"history-visited-shop"
    # The downloaded tabs open on the next launch here, once.
    assert open_tabs.pending_restore(pid) == ["https://sellercentral.example/orders", "https://shop.example/"]
    open_tabs.restored(pid)
    assert open_tabs.pending_restore(pid) == []
    assert client.get("/api/v1/cloud/profiles").json()["data"]["items"][0]["state"] == "synced"


def test_a_snapshot_without_logins_or_tabs_leaves_them_untouched(client, server, tmp_path):
    register(client)
    profile = create_profile(client, "旧快照", account_username="keep@example.com", account_password="keep-me")
    snapshot = cloud_snapshot.Snapshot(root=tmp_path, manifest={"profile": {}, "extensions": []}, cookies=[])
    cloud_snapshot.apply(snapshot, profile["id"], Path(profile["user_data_dir"]))
    with db.session() as conn:
        row = conn.execute("SELECT account_password FROM profiles WHERE id=?", (profile["id"],)).fetchone()
    assert secret_store.decrypt(row["account_password"]) == "keep-me"
    assert open_tabs.pending_restore(profile["id"]) == []


def test_storage_databases_travel_with_their_write_ahead_logs(client, server, tmp_path, unflushed_sqlite):
    write, read = unflushed_sqlite
    source, target = create_profile(client, "写入方"), create_profile(client, "接收方")
    source_dir, target_dir = Path(source["user_data_dir"]), Path(target["user_data_dir"])
    write(source_dir / "Default" / "LocalStorage", "from-the-source")
    write(source_dir / "Default" / "IndexedDB" / "https_shop.example_0" / "db", "indexeddb-from-the-source")
    # The receiving device's own leftover log would otherwise be replayed onto the new database.
    write(target_dir / "Default" / "LocalStorage", "stale-on-the-target")
    write(target_dir / "Default" / "SessionStorage", "stale-session")
    opfs = Path("Default", "File System", "000", "t", "00", "00000001")
    (source_dir / opfs).parent.mkdir(parents=True)
    (source_dir / opfs).write_bytes(b"origin-private-file")

    archive = tmp_path / "snapshot.tar.gz"
    with archive.open("wb") as out:
        cloud_snapshot.pack(source["id"], source_dir, {}, "macos", out)
    snapshot = cloud_snapshot.unpack(archive, tmp_path / "unpacked")
    assert {"Default/LocalStorage", "Default/LocalStorage-wal"} <= set(snapshot.data_files)
    cloud_snapshot.apply(snapshot, target["id"], target_dir)

    assert read(target_dir / "Default" / "LocalStorage") == "from-the-source"
    assert (target_dir / opfs).read_bytes() == b"origin-private-file"
    assert read(target_dir / "Default" / "IndexedDB" / "https_shop.example_0" / "db") == "indexeddb-from-the-source"
    assert not (target_dir / "Default" / "SessionStorage").exists()
    assert not Path(f"{target_dir / 'Default' / 'SessionStorage'}-wal").exists()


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
    _tar({**VALID, "credentials.json": b"not json"}),
    _tar({**VALID, "credentials.json": json.dumps({"account": {}, "vault": [{"title": "no id"}]}).encode()}),
    _tar({**VALID, "data/Default/History-shm": b"x"}),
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


# ---------------------------------------------------------------------------
# Auto sync
# ---------------------------------------------------------------------------

from moltskin.services.core import cloud_autosync, cloud_transfer, launcher  # noqa: E402


@pytest.fixture
def autosync(client):
    """Fresh auto-sync state with the launcher hooks registered for the test."""
    cloud_autosync._leases.clear()
    cloud_autosync._retry_at.clear()
    cloud_autosync._next_pull = 0.0
    cloud_autosync.register_hooks()
    yield cloud_autosync
    launcher.launch_hooks.remove(cloud_autosync.before_launch)
    launcher.session_end_hooks.remove(cloud_autosync.after_session)


def account():
    return cloud_account.current()


def set_cookie(profile, value):
    cookies.write_chromium_cookies(Path(profile["user_data_dir"]), [
        {"name": "session", "value": value, "domain": ".shop.example", "path": "/", "expires": 4102444800},
    ], mode="replace")


def cookie_values(profile):
    return [c["value"] for c in cookies.read_chromium_cookies(Path(profile["user_data_dir"]))]


def sync_row(profile_id):
    with db.session() as conn:
        return conn.execute("SELECT * FROM cloud_profiles WHERE profile_id=?", (profile_id,)).fetchone()


def synced_profile(client, name="自动同步号"):
    profile = create_profile(client, name)
    set_cookie(profile, "v1")
    assert client.post(f"/api/v1/cloud/profiles/{profile['id']}/upload").status_code == 200
    return profile


def another_device_uploads(client, profile, value):
    """Leave the cloud one revision ahead with ``value``, and this device clean at the old revision."""
    set_cookie(profile, value)
    assert client.post(f"/api/v1/cloud/profiles/{profile['id']}/upload").status_code == 200
    set_cookie(profile, "v1")
    local = cloud_transfer.local_profiles()[profile["id"]]
    with db.session() as conn:
        conn.execute("UPDATE cloud_profiles SET revision=revision-1, pending_upload=0, synced_at=?, state_digest=? "
                     "WHERE profile_id=?",
                     ("9999-01-01T00:00:00+00:00", cloud_transfer.current_digest(local), profile["id"]))


def test_closing_a_synced_profile_uploads_it_and_releases_the_lease(client, server, autosync):
    register(client)
    profile = synced_profile(client)
    untouched = create_profile(client, "没上传过的")
    mark_running(profile["id"])
    mark_running(untouched["id"])
    autosync.sync_once(account())
    row = server.profiles[(account().personal_workspace_id, profile["id"])]
    assert row["lease"] is not None  # a running synced profile holds the lease

    set_cookie(profile, "v2")
    launcher._finish_session(f"ss_{profile['id']}", profile["id"], "stopped")
    launcher._finish_session(f"ss_{untouched['id']}", untouched["id"], "stopped")
    assert sync_row(profile["id"])["pending_upload"] == 1 and sync_row(untouched["id"]) is None

    autosync.sync_once(account())
    assert row is not server.profiles[(account().personal_workspace_id, profile["id"])]
    row = server.profiles[(account().personal_workspace_id, profile["id"])]
    assert row["revision"] == 2 and row["lease"] is None
    assert sync_row(profile["id"])["revision"] == 2 and sync_row(profile["id"])["pending_upload"] == 0
    assert len([key for key in server.profiles if key[1] == untouched["id"]]) == 0


def test_a_settings_edit_is_uploaded_on_the_next_pass(client, server, autosync):
    register(client)
    profile = synced_profile(client)
    autosync.sync_once(account())
    assert server.profiles[(account().personal_workspace_id, profile["id"])]["revision"] == 1  # nothing changed

    renamed = client.patch(f"/api/v1/profiles/{profile['id']}", json={"name": "改过名字"})
    assert renamed.status_code == 200, renamed.text
    autosync.sync_once(account())
    assert server.profiles[(account().personal_workspace_id, profile["id"])]["revision"] == 2


def test_a_module_change_is_uploaded_on_the_next_pass(client, server, autosync):
    register(client)
    profile = synced_profile(client)
    autosync.sync_once(account())

    moved = client.post("/api/v1/profiles/batch", json={"action": "module", "ids": [profile["id"]], "modules": ["ai_web"]})
    assert moved.status_code == 200, moved.text
    autosync.sync_once(account())
    assert sync_row(profile["id"])["revision"] == 2
    autosync.sync_once(account())  # setting the same modules again is not a change
    client.post("/api/v1/profiles/batch", json={"action": "module", "ids": [profile["id"]], "modules": ["ai_web"]})
    autosync.sync_once(account())
    assert sync_row(profile["id"])["revision"] == 2


def test_a_vault_entry_edited_for_a_synced_profile_is_uploaded(client, server, autosync):
    register(client)
    profile = synced_profile(client)
    autosync.sync_once(account())
    entry = client.post("/api/v1/vault", json={"title": "Shop", "password": "p1", "profile_id": profile["id"]})
    assert entry.status_code == 201
    autosync.sync_once(account())
    assert sync_row(profile["id"])["revision"] == 2
    client.patch(f"/api/v1/vault/{entry.json()['data']['id']}", json={"password": "p2"})
    autosync.sync_once(account())
    assert sync_row(profile["id"])["revision"] == 3


def test_changes_made_while_closed_are_uploaded(client, server, autosync):
    register(client)
    profile = synced_profile(client)
    autosync.sync_once(account())
    assert server.profiles[(account().personal_workspace_id, profile["id"])]["revision"] == 1

    imported = client.put(f"/api/v1/profiles/{profile['id']}/cookies", json={
        "cookies": [{"name": "imported", "value": "x", "domain": ".shop.example", "path": "/", "expires": 4102444800}],
        "mode": "merge",
    })
    assert imported.status_code == 200, imported.text
    assert client.get("/api/v1/cloud/profiles").json()["data"]["items"][0]["state"] == "pending_upload"
    autosync.sync_once(account())
    assert server.profiles[(account().personal_workspace_id, profile["id"])]["revision"] == 2
    autosync.sync_once(account())
    assert server.profiles[(account().personal_workspace_id, profile["id"])]["revision"] == 2  # nothing more to send


def test_launching_downloads_a_newer_revision_first_and_takes_the_lease(client, server, autosync):
    register(client)
    profile = synced_profile(client)
    another_device_uploads(client, profile, "from-other-device")
    assert cookie_values(profile) == ["v1"]

    autosync.before_launch(profile["id"])
    assert cookie_values(profile) == ["from-other-device"]
    assert sync_row(profile["id"])["revision"] == 2
    assert server.profiles[(account().personal_workspace_id, profile["id"])]["lease"] is not None


def test_launching_is_refused_while_another_device_uses_the_profile(client, server, autosync):
    register(client)
    profile = synced_profile(client)
    server.profiles[(account().personal_workspace_id, profile["id"])]["lease"] = "dev_other"
    with pytest.raises(launcher.LaunchError) as refused:
        launcher.launch(profile["id"])
    assert refused.value.code == "PROFILE_IN_USE" and "其他电脑" in refused.value.message


def test_changes_on_both_sides_are_a_conflict_and_nothing_is_overwritten(client, server, autosync):
    register(client)
    profile = synced_profile(client)
    another_device_uploads(client, profile, "from-other-device")
    set_cookie(profile, "local-change")
    cloud_autosync.after_session(profile["id"])

    autosync.sync_once(account())
    assert cookie_values(profile) == ["local-change"]
    assert server.profiles[(account().personal_workspace_id, profile["id"])]["revision"] == 2
    assert sync_row(profile["id"])["error_code"] == "CLOUD_CONFLICT"
    listed = client.get("/api/v1/cloud/profiles").json()["data"]["items"]
    assert listed[0]["state"] == "conflict" and listed[0]["error"]["code"] == "CLOUD_CONFLICT"
    with pytest.raises(launcher.LaunchError) as refused:
        autosync.before_launch(profile["id"])
    assert refused.value.code == "CLOUD_CONFLICT"
    assert server.profiles[(account().personal_workspace_id, profile["id"])]["lease"] is None

    # Keeping this device's copy resolves it.
    assert client.post(f"/api/v1/cloud/profiles/{profile['id']}/upload", json={"force": True}).status_code == 200
    assert sync_row(profile["id"])["error_code"] is None


def test_revisions_from_another_os_wait_for_a_manual_download(client, server, autosync, monkeypatch):
    register(client)
    other_os = "windows" if cloud_account.host_os() != "windows" else "macos"
    profile = create_profile(client, "跨系统")
    set_cookie(profile, "v1")
    client.post(f"/api/v1/cloud/profiles/{profile['id']}/upload")
    with monkeypatch.context() as patched:
        patched.setattr(cloud_account, "host_os", lambda: other_os)
        another_device_uploads(client, profile, "from-windows")

    autosync.sync_once(account())
    assert cookie_values(profile) == ["v1"]
    assert sync_row(profile["id"])["error_code"] == "CLOUD_NEWER_OTHER_OS"
    with pytest.raises(launcher.LaunchError) as refused:
        autosync.before_launch(profile["id"])
    assert refused.value.code == "CLOUD_NEWER_OTHER_OS"


def test_revisions_from_a_newer_version_wait_for_an_upgrade_without_downloading(client, server, autosync, monkeypatch):
    register(client)
    profile = synced_profile(client, "新版本上传")
    fresh = create_profile(client, "新版本新建")
    with monkeypatch.context() as patched:
        patched.setattr(cloud_snapshot, "FORMAT", 2)
        another_device_uploads(client, profile, "from-a-newer-version")
        assert client.post(f"/api/v1/cloud/profiles/{fresh['id']}/upload").status_code == 200
    forget_locally(fresh["id"])
    monkeypatch.setattr(cloud_transfer, "_download_sealed", lambda *args, **kwargs: pytest.fail("downloaded"))

    autosync.sync_once(account())
    assert cookie_values(profile) == ["v1"]
    assert sync_row(profile["id"])["error_code"] == "CLIENT_TOO_OLD"
    states = {item["id"]: item["state"] for item in client.get("/api/v1/cloud/profiles").json()["data"]["items"]}
    assert states == {profile["id"]: "needs_upgrade", fresh["id"]: "needs_upgrade"}
    refused = client.post(f"/api/v1/cloud/profiles/{profile['id']}/download")
    assert refused.status_code == 409 and refused.json()["error"]["code"] == "CLIENT_TOO_OLD"
    with pytest.raises(launcher.LaunchError) as blocked:
        autosync.before_launch(profile["id"])
    assert blocked.value.code == "CLOUD_NEEDS_UPGRADE"


def test_a_snapshot_in_a_newer_format_is_refused_before_its_unknown_files(tmp_path):
    source = tmp_path / "newer.tgz"
    source.write_bytes(_tar({
        "profile.json": json.dumps({"format": 2, "profile": {}, "extensions": []}).encode(),
        "data/Default/Something New": b"x",
    }))
    with pytest.raises(cloud_snapshot.SnapshotTooNew):
        cloud_snapshot.unpack(source, tmp_path / "out")


def test_a_newer_version_still_reads_snapshots_in_earlier_formats(client, server, tmp_path, monkeypatch):
    register(client)
    profile = create_profile(client, "旧格式")
    archive = tmp_path / "older.tgz"
    with archive.open("wb") as out:
        cloud_snapshot.pack(profile["id"], Path(profile["user_data_dir"]), {"name": "旧格式"}, "macos", out)
    monkeypatch.setattr(cloud_snapshot, "FORMAT", cloud_snapshot.FORMAT + 1)
    assert cloud_snapshot.unpack(archive, tmp_path / "out").profile == {"name": "旧格式"}


def test_after_an_upgrade_a_digest_from_the_old_version_is_not_mistaken_for_a_change(client, server, autosync):
    register(client)
    untouched, edited = synced_profile(client, "升级后未改动"), synced_profile(client, "升级后改过")
    for profile in (untouched, edited):
        another_device_uploads(client, profile, "from-another-device")
        # What an older Moltskin recorded: a bare digest over a different set of files.
        with db.session() as conn:
            conn.execute("UPDATE cloud_profiles SET state_digest=?, synced_at=? WHERE profile_id=?",
                         ("ab" * 32, db.now(), profile["id"]))
    time.sleep(0.02)
    set_cookie(edited, "changed-after-the-last-sync")

    autosync.sync_once(account())

    assert cookie_values(untouched) == ["from-another-device"]
    assert sync_row(untouched["id"])["state_digest"].startswith(f"{cloud_snapshot.DIGEST_VERSION}:")
    assert cookie_values(edited) == ["changed-after-the-last-sync"]
    assert sync_row(edited["id"])["error_code"] == "CLOUD_CONFLICT"


def test_new_cloud_profiles_arrive_but_profiles_deleted_here_stay_deleted(client, server, autosync):
    register(client)
    profile = synced_profile(client, "另一台电脑上的")
    forget_locally(profile["id"])  # this installation now looks like a second device

    autosync.sync_once(account())
    assert client.get(f"/api/v1/profiles/{profile['id']}").status_code == 200
    assert cookie_values(profile) == ["v1"]

    with db.session() as conn:
        conn.execute("BEGIN IMMEDIATE")
        directory = recycle.remove_profile_record(conn, profile["id"], True)
    shutil.rmtree(directory)
    autosync.sync_once(account())
    assert client.get(f"/api/v1/profiles/{profile['id']}").status_code == 404
    assert client.get("/api/v1/cloud/profiles").json()["data"]["items"][0]["state"] == "deleted_locally"


def test_a_profile_deleted_from_the_cloud_stops_syncing_and_stays_here(client, server, autosync):
    register(client)
    profile = synced_profile(client)
    del server.profiles[(account().personal_workspace_id, profile["id"])]
    autosync.sync_once(account())
    assert sync_row(profile["id"]) is None
    assert client.get(f"/api/v1/profiles/{profile['id']}").status_code == 200


def test_auto_sync_off_still_records_local_changes(client, server, autosync):
    register(client)
    profile = synced_profile(client)
    assert client.put("/api/v1/cloud/settings", json={"auto_sync": False}).json()["data"] == {"auto_sync": False}
    assert client.get("/api/v1/cloud/account").json()["data"]["auto_sync"] is False
    assert client.post("/api/v1/cloud/sync-now").json()["error"]["code"] == "AUTO_SYNC_OFF"

    before = len(server.requests)
    autosync.before_launch(profile["id"])
    autosync.run_pass()
    # Only the team access check runs: it reads, and neither uploads nor claims leases.
    assert {r.method for r in server.requests[before:]} == {"GET"}
    assert server.profiles[(account().personal_workspace_id, profile["id"])]["lease"] is None
    autosync.after_session(profile["id"])
    assert sync_row(profile["id"])["pending_upload"] == 1


def test_an_unreachable_server_does_not_block_launching(client, server, autosync, monkeypatch):
    register(client)
    profile = synced_profile(client)

    def offline(request):
        raise httpx.ConnectError("offline", request=request)

    monkeypatch.setattr(cloud_account, "transport", httpx.MockTransport(offline))
    autosync.before_launch(profile["id"])
    assert sync_row(profile["id"])["error_code"] == "CLOUD_UNREACHABLE"
    autosync.run_pass()
    assert cloud_autosync.status()["last_error"]["code"] == "CLOUD_UNREACHABLE"


def test_signing_back_in_keeps_sync_records_but_another_account_drops_them(client, server, autosync):
    register(client)
    profile = synced_profile(client)
    client.post("/api/v1/cloud/logout")
    assert sync_row(profile["id"]) is not None
    client.post("/api/v1/cloud/login", json={"server_url": SERVER, "email": "ops@example.com", "password": PASSWORD})
    assert sync_row(profile["id"])["revision"] == 1

    client.post("/api/v1/cloud/logout")
    server.invites.add("MSK-OTHER0-OTHER0")
    client.post("/api/v1/cloud/register", json={
        "server_url": SERVER, "invite_code": "MSK-OTHER0-OTHER0", "email": "second@example.com", "password": PASSWORD,
    })
    autosync.sync_once(account())
    assert sync_row(profile["id"]) is None
    assert client.get(f"/api/v1/profiles/{profile['id']}").status_code == 200, "personal profiles stay on the device"


def test_old_sync_records_are_migrated(data_dir):
    db.init_db()
    with db.session() as conn:
        conn.execute("DROP TABLE cloud_profiles")
        conn.execute("CREATE TABLE cloud_profiles (profile_id TEXT PRIMARY KEY, revision INTEGER NOT NULL, synced_at TEXT NOT NULL)")
        conn.execute("INSERT INTO cloud_profiles VALUES ('pf_old', 3, '2026-01-01')")
    db.init_db()
    with db.session() as conn:
        columns = {row["name"] for row in conn.execute("PRAGMA table_info(cloud_profiles)")}
        account_columns = {row["name"] for row in conn.execute("PRAGMA table_info(cloud_account)")}
    assert {"workspace_id", "pending_upload", "error_code"} <= columns and "auto_sync" in account_columns


def test_an_account_saved_before_teams_is_signed_out_but_keeps_its_sync_records(data_dir):
    db.init_db()
    with db.session() as conn:
        conn.execute("DROP TABLE cloud_account")
        conn.execute("CREATE TABLE cloud_account (id INTEGER PRIMARY KEY, server_url TEXT, email TEXT, device_id TEXT, "
                     "device_name TEXT, workspace_id TEXT, device_token TEXT, workspace_key TEXT, signed_in_at TEXT, "
                     "auto_sync INTEGER)")
        conn.execute("INSERT INTO cloud_account VALUES (1, 'https://x', 'a@example.com', 'dev', 'Mac', 'ws_1', 't', 'k', "
                     "'2026-01-01', 1)")
        conn.execute("INSERT INTO cloud_profiles(workspace_id, profile_id, revision, synced_at) "
                     "VALUES ('ws_1', 'pf_kept', 2, '2026-01-01')")
    db.init_db()
    with db.session() as conn:
        account_columns = {row["name"] for row in conn.execute("PRAGMA table_info(cloud_account)")}
        assert conn.execute("SELECT COUNT(*) FROM cloud_account").fetchone()[0] == 0
        assert conn.execute("SELECT revision FROM cloud_profiles WHERE profile_id='pf_kept'").fetchone()[0] == 2
    assert {"account_key", "user_id", "personal_workspace_id"} <= account_columns


# ---------------------------------------------------------------------------
# Teams
# ---------------------------------------------------------------------------


def sign_up(client, server, email):
    """Sign this installation out and register another account."""
    client.post("/api/v1/cloud/logout")
    code = f"MSK-{secrets.token_hex(3).upper()}-TEAM00"
    server.invites.add(code)
    response = client.post("/api/v1/cloud/register", json={
        "server_url": SERVER, "invite_code": code, "email": email, "password": PASSWORD,
    })
    assert response.status_code == 200, response.text


def sign_in(client, email):
    client.post("/api/v1/cloud/logout")
    response = client.post("/api/v1/cloud/login", json={"server_url": SERVER, "email": email, "password": PASSWORD})
    assert response.status_code == 200, response.text


def create_team(client, email, role):
    team = client.post("/api/v1/cloud/teams", json={"name": "运营一组"}).json()["data"]
    added = client.post(f"/api/v1/cloud/teams/{team['id']}/members", json={"email": email, "role": role})
    assert added.status_code == 200, added.text
    return team["id"]


def test_a_use_only_member_gets_assigned_profiles_and_cannot_change_or_export_them(client, server, autosync):
    sign_up(client, server, "member@example.com")
    client.post("/api/v1/cloud/logout")
    register(client)  # the team owner, ops@example.com
    team = create_team(client, "member@example.com", "use_only")
    assert server.workspaces[team]["members"]["member@example.com"]["key_wrapping"] == "public"

    shop = synced_profile(client, "店铺主号")
    client.patch(f"/api/v1/profiles/{shop['id']}", json={"account_username": "shop@example.com",
                                                         "account_password": "shop-pass"})
    vault_entry = client.post("/api/v1/vault", json={
        "title": "店铺后台", "username": "shop-admin", "password": "vault-pass", "profile_id": shop["id"],
    }).json()["data"]
    personal = account().personal_workspace_id
    moved = client.post(f"/api/v1/cloud/profiles/{shop['id']}/upload", json={"workspace_id": team})
    assert moved.status_code == 200, moved.text
    assert (personal, shop["id"]) not in server.profiles and (team, shop["id"]) in server.profiles
    assert sync_row(shop["id"])["workspace_id"] == team
    other = create_profile(client, "不分配的")
    assert client.post(f"/api/v1/cloud/profiles/{other['id']}/upload", json={"workspace_id": team}).status_code == 200
    members = client.get(f"/api/v1/cloud/teams/{team}/members").json()["data"]
    member_id = next(m["user_id"] for m in members if m["email"] == "member@example.com")
    assigned = client.put(f"/api/v1/cloud/teams/{team}/members/{member_id}/profiles", json={"profile_ids": [shop["id"]]})
    assert assigned.status_code == 200, assigned.text

    # The member's own computer: it has never had these profiles.
    forget_locally(shop["id"])
    forget_locally(other["id"])
    sign_in(client, "member@example.com")
    autosync.sync_once(account())
    assert cookie_values(shop) == ["v1"]
    assert client.get(f"/api/v1/profiles/{other['id']}").status_code == 404
    listed = client.get("/api/v1/cloud/profiles").json()["data"]
    assert {(w["kind"], w["role"]) for w in listed["workspaces"]} == {("personal", "owner"), ("team", "use_only")}
    assert [(i["name"], i["workspace_id"], i["state"]) for i in listed["items"]] == [("店铺主号", team, "synced")]

    pid = shop["id"]
    for method, path, body in (
        ("PATCH", f"/api/v1/profiles/{pid}", {"name": "改名"}),
        ("GET", f"/api/v1/profiles/{pid}/cookies", None),
        ("GET", f"/api/v1/profiles/{pid}/cookies/export", None),
        ("DELETE", f"/api/v1/profiles/{pid}", None),
        ("POST", f"/api/v1/profiles/{pid}/duplicate", {}),
        ("POST", f"/api/v1/profiles/{pid}/sync-to", {"target_ids": ["pf_elsewhere"], "parts": ["cookies"]}),
        ("POST", "/api/v1/export/profiles", {"ids": [pid]}),
    ):
        response = client.request(method, path, json=body)
        assert response.status_code == 403, (path, response.text)
        assert response.json()["error"]["code"] == "PROFILE_USE_ONLY"
    # Saved logins arrive and can be filled in, but not shown, changed or filled into another profile.
    entries = client.get("/api/v1/vault").json()["data"]
    assert [(e["id"], e["use_only"]) for e in entries] == [(vault_entry["id"], True)]
    mine = create_profile(client, "自己的号")
    for method, path, body in (
        ("GET", f"/api/v1/profiles/{pid}/credentials", None),
        ("POST", f"/api/v1/vault/{vault_entry['id']}/reveal", None),
        ("PATCH", f"/api/v1/vault/{vault_entry['id']}", {"password": "changed"}),
        ("DELETE", f"/api/v1/vault/{vault_entry['id']}", None),
        ("POST", "/api/v1/vault", {"title": "新增", "password": "x", "profile_id": pid}),
        ("POST", f"/api/v1/vault/{vault_entry['id']}/autofill", {"profile_id": mine["id"]}),
    ):
        response = client.request(method, path, json=body)
        assert response.status_code == 403, (path, response.text)
        assert response.json()["error"]["code"] == "PROFILE_USE_ONLY"
    with db.session() as conn:
        row = conn.execute("SELECT account_username, account_password FROM profiles WHERE id=?", (pid,)).fetchone()
    assert row["account_username"] == "shop@example.com" and secret_store.decrypt(row["account_password"]) == "shop-pass"
    assert client.post("/api/v1/vault/import-from-profiles").json()["data"]["imported"] == 0

    batch = client.post("/api/v1/profiles/batch", json={"ids": [pid], "action": "delete"}).json()["data"]
    assert batch["failed"] == 1 and batch["results"][0]["error"]["code"] == "PROFILE_USE_ONLY"
    exported = client.get("/api/v1/export/profiles").json()
    assert pid not in json.dumps(exported, ensure_ascii=False)

    # Using it is allowed, and the login state flows back to the team.
    autosync.before_launch(pid)
    assert server.profiles[(team, pid)]["lease"] is not None
    set_cookie(shop, "member-login")
    autosync.after_session(pid)
    autosync.sync_once(account())
    assert server.profiles[(team, pid)]["revision"] == 2 and server.profiles[(team, pid)]["lease"] is None

    # Unassigned: launching is refused and the next pass deletes the local copy.
    server.access.clear()
    with pytest.raises(launcher.LaunchError) as refused:
        autosync.before_launch(pid)
    assert refused.value.code == "TEAM_ACCESS_REVOKED"
    autosync.sync_once(account())
    assert client.get(f"/api/v1/profiles/{pid}").status_code == 404
    assert sync_row(pid) is None
    assert client.get("/api/v1/vault").json()["data"] == []  # its saved logins left with it


def test_leaving_a_team_removes_its_profiles_but_the_owner_keeps_them(client, server, autosync):
    sign_up(client, server, "admin@example.com")
    client.post("/api/v1/cloud/logout")
    register(client)
    team = create_team(client, "admin@example.com", "admin")
    shop = create_profile(client, "团队新号")
    set_cookie(shop, "team")
    assert client.post(f"/api/v1/cloud/profiles/{shop['id']}/upload", json={"workspace_id": team}).status_code == 200

    forget_locally(shop["id"])
    sign_in(client, "admin@example.com")
    autosync.sync_once(account())
    assert cookie_values(shop) == ["team"]  # admins reach every team profile without assignment

    # Removed while the browser is open: the copy goes once it closes.
    mark_running(shop["id"])
    del server.workspaces[team]["members"]["admin@example.com"]
    autosync.sync_once(account())
    assert client.get(f"/api/v1/profiles/{shop['id']}").status_code == 200
    with db.session() as conn:
        conn.execute("UPDATE sessions SET state='stopped' WHERE profile_id=?", (shop["id"],))
    autosync.sync_once(account())
    assert client.get(f"/api/v1/profiles/{shop['id']}").status_code == 404
    with db.session() as conn:
        assert conn.execute("SELECT COUNT(*) FROM cloud_workspaces WHERE id=?", (team,)).fetchone()[0] == 0

    # The owner deletes the team: the owner's own copy stays and just stops syncing.
    sign_in(client, "ops@example.com")
    autosync.sync_once(account())
    assert cookie_values(shop) == ["team"]
    assert client.delete(f"/api/v1/cloud/teams/{team}").status_code == 200
    autosync.sync_once(account())
    assert client.get(f"/api/v1/profiles/{shop['id']}").status_code == 200 and sync_row(shop["id"]) is None


def test_a_profile_moved_into_a_team_follows_on_the_owners_other_device(client, server, autosync):
    register(client)
    shop = synced_profile(client, "要共享的号")
    old_record = dict(sync_row(shop["id"]))
    team = client.post("/api/v1/cloud/teams", json={"name": "共享组"}).json()["data"]["id"]
    assert client.post(f"/api/v1/cloud/profiles/{shop['id']}/upload", json={"workspace_id": team}).status_code == 200
    set_cookie(shop, "moved")
    assert client.post(f"/api/v1/cloud/profiles/{shop['id']}/upload").status_code == 200  # follows the team now

    # The other device still syncs it with the personal space, at the revision it had.
    set_cookie(shop, "v1")
    with db.session() as conn:
        conn.execute("DELETE FROM cloud_profiles WHERE profile_id=?", (shop["id"],))
        conn.execute("INSERT INTO cloud_profiles(workspace_id, profile_id, revision, synced_at, state_digest) "
                     "VALUES (?, ?, ?, ?, ?)", (old_record["workspace_id"], shop["id"], old_record["revision"],
                                                "9999-01-01T00:00:00+00:00",
                                                cloud_transfer.current_digest(cloud_transfer.local_profiles()[shop["id"]])))
    # An upload-only pass (every tick) must not lose the record the next pull pass needs.
    autosync.sync_once(account(), pull=False)
    assert sync_row(shop["id"])["workspace_id"] == old_record["workspace_id"]
    autosync.sync_once(account())
    assert sync_row(shop["id"])["workspace_id"] == team
    assert cookie_values(shop) == ["moved"]

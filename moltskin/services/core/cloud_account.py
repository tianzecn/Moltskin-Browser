"""The sync account this installation is signed in to, and requests to its sync server.

Signing in derives the keys from the password on this device (see ``sync_crypto``); the
server only ever sees an auth key and wrapped keys. The device token and the unlocked
workspace key are kept in the local database encrypted by ``secret_store`` (Keychain or
DPAPI backed), so syncing does not ask for the password again. Signing out deletes them.
"""

from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
import ipaddress
import os
import socket
from typing import Any, Iterator
from urllib.parse import urlsplit

import httpx

import platforms

from . import db, secret_store, sync_crypto

DEFAULT_SERVER = os.environ.get("MOLTSKIN_SYNC_SERVER", "https://moltskin.wangpisi.com")
REQUEST_TIMEOUT = httpx.Timeout(30.0, connect=10.0)
# Uploads and downloads stream large snapshots; only stalls should time out, not slow links.
TRANSFER_TIMEOUT = httpx.Timeout(connect=10.0, read=120.0, write=120.0, pool=10.0)

# Tests replace this with an ``httpx.MockTransport`` that serves a fake sync server.
transport: httpx.BaseTransport | None = None


class CloudError(Exception):
    def __init__(self, code: str, message: str, status: int = 400, **extra: Any):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status
        self.extra = extra

    def detail(self) -> dict[str, Any]:
        return {"code": self.code, "message": self.message, **self.extra}


@dataclass(frozen=True)
class Account:
    server_url: str
    email: str
    device_id: str
    device_name: str
    workspace_id: str
    token: str
    workspace_key: bytes


def normalize_server(raw: str) -> str:
    """Accept https URLs, and plain http only for this machine (local testing)."""
    url = (raw or "").strip().rstrip("/")
    parts = urlsplit(url)
    host = parts.hostname or ""
    if parts.scheme == "https" and host:
        pass
    elif parts.scheme == "http" and _is_loopback(host):
        pass
    else:
        raise CloudError("INVALID_SERVER", "同步服务器地址必须以 https:// 开头", 422)
    if parts.query or parts.fragment or parts.username or parts.password:
        raise CloudError("INVALID_SERVER", "同步服务器地址只能包含协议、主机、端口和路径", 422)
    return url


def _is_loopback(host: str) -> bool:
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def device_info() -> dict[str, str]:
    name = (socket.gethostname() or "").split(".")[0].strip() or "Moltskin"
    return {"name": name[:80], "os": host_os()}


def host_os() -> str:
    return platforms.current.family


@contextmanager
def http_client(server_url: str, token: str | None = None, *, timeout: httpx.Timeout = REQUEST_TIMEOUT) -> Iterator[httpx.Client]:
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    with httpx.Client(base_url=server_url, headers=headers, timeout=timeout, transport=transport,
                      follow_redirects=False, trust_env=True) as client:
        yield client


def raise_for_response(response: httpx.Response, *, signed_in: bool = False) -> None:
    if response.is_success:
        return
    try:
        error = response.json().get("error") or {}
    except ValueError:
        error = {}
    code = str(error.get("code") or "CLOUD_ERROR")
    message = str(error.get("message") or f"同步服务器返回错误 ({response.status_code})")
    extra = {key: value for key, value in error.items() if key not in ("code", "message")}
    if signed_in and response.status_code == 401:
        # The token was revoked (signed out from another device or after a password reset).
        _clear()
        raise CloudError("CLOUD_SIGNED_OUT", "此设备已在同步服务器上退出登录，请重新登录", 401)
    raise CloudError(code, message, response.status_code, **extra)


def call(server_url: str, method: str, path: str, *, token: str | None = None, json: Any = None,
         params: dict[str, Any] | None = None, timeout: httpx.Timeout = REQUEST_TIMEOUT) -> Any:
    """Send one JSON request and return its ``data``; transport failures become CLOUD_UNREACHABLE."""
    try:
        with http_client(server_url, token, timeout=timeout) as client:
            response = client.request(method, path, json=json, params=params)
    except httpx.HTTPError as exc:
        raise CloudError("CLOUD_UNREACHABLE", f"无法连接同步服务器：{exc}", 502) from exc
    raise_for_response(response, signed_in=token is not None)
    try:
        return response.json()["data"]
    except (ValueError, KeyError, TypeError) as exc:
        raise CloudError("CLOUD_BAD_RESPONSE", "同步服务器返回了无法识别的内容", 502) from exc


def _personal_workspace(account_data: dict[str, Any]) -> dict[str, Any]:
    owned = [ws for ws in account_data.get("workspaces") or [] if ws.get("role") == "owner"]
    if not owned:
        raise CloudError("WORKSPACE_NOT_FOUND", "这个账号没有可用的同步空间", 409)
    return owned[0]


def _finish_sign_in(server_url: str, email: str, issued: dict[str, Any], account_key: bytes) -> Account:
    token = issued["token"]
    info = call(server_url, "GET", "/api/v1/account", token=token)
    workspace = _personal_workspace(info)
    try:
        workspace_key = sync_crypto.unwrap(account_key, workspace["wrapped_workspace_key"], sync_crypto.WORKSPACE_KEY)
    except sync_crypto.SyncCryptoError as exc:
        raise CloudError("KEY_MISMATCH", "无法解开同步空间的密钥，账号数据可能已损坏", 409) from exc
    account = Account(
        server_url=server_url,
        email=email,
        device_id=issued["device_id"],
        device_name=device_info()["name"],
        workspace_id=workspace["id"],
        token=token,
        workspace_key=workspace_key,
    )
    _save(account)
    return account


def register(server_url: str, invite_code: str, email: str, password: str) -> tuple[Account, str]:
    """Create an account and sign this device in; returns the account and its one-time recovery code."""
    server_url = normalize_server(server_url)
    _require_signed_out()
    created = sync_crypto.new_account(password)
    issued = call(server_url, "POST", "/api/v1/auth/register", json={
        **created.request,
        "invite_code": invite_code.strip(),
        "email": email,
        "device": device_info(),
    })
    return _finish_sign_in(server_url, issued["user"]["email"], issued, created.account_key), created.recovery_code


def login(server_url: str, email: str, password: str) -> Account:
    server_url = normalize_server(server_url)
    _require_signed_out()
    kdf = call(server_url, "POST", "/api/v1/auth/prelogin", json={"email": email})["kdf"]
    keys = _derive(lambda: sync_crypto.derive_login_keys(password, kdf))
    issued = call(server_url, "POST", "/api/v1/auth/login", json={
        "email": email, "auth_key": sync_crypto.b64(keys.auth_key), "device": device_info(),
    })
    try:
        account_key = sync_crypto.unwrap(keys.wrap_key, issued["wrapped_account_key"], sync_crypto.ACCOUNT_KEY)
    except sync_crypto.SyncCryptoError as exc:
        raise CloudError("KEY_MISMATCH", "密码正确但无法解开账号密钥，账号数据可能已损坏", 409) from exc
    return _finish_sign_in(server_url, issued["user"]["email"], issued, account_key)


def recover(server_url: str, email: str, recovery_code: str, new_password: str) -> Account:
    """Set a new password with the recovery code; the server signs every other device out."""
    server_url = normalize_server(server_url)
    _require_signed_out()
    keys = _derive(lambda: sync_crypto.derive_recovery_keys(recovery_code))
    recovery_auth_key = sync_crypto.b64(keys.auth_key)
    started = call(server_url, "POST", "/api/v1/auth/recover/start",
                   json={"email": email, "recovery_auth_key": recovery_auth_key})
    try:
        account_key = sync_crypto.unwrap(keys.wrap_key, started["recovery_wrapped_key"], sync_crypto.ACCOUNT_KEY)
    except sync_crypto.SyncCryptoError as exc:
        raise CloudError("KEY_MISMATCH", "恢复码正确但无法解开账号密钥，账号数据可能已损坏", 409) from exc
    issued = call(server_url, "POST", "/api/v1/auth/recover/finish", json={
        **sync_crypto.rewrap_password(account_key, new_password),
        "email": email,
        "recovery_auth_key": recovery_auth_key,
        "device": device_info(),
    })
    return _finish_sign_in(server_url, issued["user"]["email"], issued, account_key)


def _derive(derive):
    try:
        return derive()
    except sync_crypto.SyncCryptoError as exc:
        raise CloudError("INVALID_KEY_INPUT", str(exc), 422) from exc


def logout() -> dict[str, bool]:
    """Sign out locally; also revokes the device on the server when it is reachable."""
    try:
        account = current()
    except CloudError:
        # The stored keys cannot be read any more, so the server cannot be told either.
        _clear()
        return {"signed_out": True, "server_signed_out": False}
    if account is None:
        return {"signed_out": True, "server_signed_out": False}
    server_signed_out = True
    try:
        call(account.server_url, "POST", "/api/v1/auth/logout", token=account.token)
    except CloudError as exc:
        # The local keys are removed either way; an unreachable server keeps the device listed
        # until it is removed from another device, which the response tells the user.
        server_signed_out = exc.code == "CLOUD_SIGNED_OUT"
    _clear()
    return {"signed_out": True, "server_signed_out": server_signed_out}


def current() -> Account | None:
    with db.session() as conn:
        row = conn.execute("SELECT * FROM cloud_account WHERE id=1").fetchone()
    if row is None:
        return None
    try:
        token = secret_store.decrypt(row["device_token"]) or ""
        workspace_key = sync_crypto.unb64(secret_store.decrypt(row["workspace_key"]) or "")
    except ValueError as exc:
        raise CloudError("CLOUD_KEYS_UNREADABLE", "本机保存的同步密钥无法解开（系统钥匙串可能已重置），请退出后重新登录", 409) from exc
    if not token or len(workspace_key) != sync_crypto.KEY_BYTES:
        raise CloudError("CLOUD_KEYS_UNREADABLE", "本机保存的同步密钥不完整，请退出后重新登录", 409)
    return Account(
        server_url=row["server_url"],
        email=row["email"],
        device_id=row["device_id"],
        device_name=row["device_name"],
        workspace_id=row["workspace_id"],
        token=token,
        workspace_key=workspace_key,
    )


def require() -> Account:
    account = current()
    if account is None:
        raise CloudError("CLOUD_SIGNED_OUT", "请先在设置中登录同步账号", 401)
    return account


def _require_signed_out() -> None:
    if current() is not None:
        raise CloudError("CLOUD_SIGNED_IN", "已登录同步账号，请先退出登录", 409)


def usage(account: Account) -> dict[str, Any]:
    info = call(account.server_url, "GET", "/api/v1/account", token=account.token)
    return {"quota_bytes": info["quota_bytes"], "used_bytes": info["used_bytes"]}


def _save(account: Account) -> None:
    with db.session() as conn:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute("DELETE FROM cloud_account")
        # Sync bookkeeping of another account's workspace means nothing here; signing back in
        # to the same account keeps it, so profiles stay synced across a sign-out.
        conn.execute("DELETE FROM cloud_profiles WHERE workspace_id != ?", (account.workspace_id,))
        conn.execute(
            "INSERT INTO cloud_account(id, server_url, email, device_id, device_name, workspace_id, device_token, "
            "workspace_key, signed_in_at) VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?)",
            (account.server_url, account.email, account.device_id, account.device_name, account.workspace_id,
             secret_store.encrypt(account.token), secret_store.encrypt(sync_crypto.b64(account.workspace_key)), db.now()),
        )
    db.log("cloud.sign_in", None, {"server": account.server_url, "email": account.email})


def _clear() -> None:
    with db.session() as conn:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute("DELETE FROM cloud_account")
    db.log("cloud.sign_out")


def auto_sync_enabled() -> bool:
    with db.session() as conn:
        row = conn.execute("SELECT auto_sync FROM cloud_account WHERE id=1").fetchone()
    return bool(row and row["auto_sync"])


def set_auto_sync(enabled: bool) -> None:
    with db.session() as conn:
        changed = conn.execute("UPDATE cloud_account SET auto_sync=? WHERE id=1", (int(enabled),)).rowcount
    if not changed:
        raise CloudError("CLOUD_SIGNED_OUT", "请先在设置中登录同步账号", 401)

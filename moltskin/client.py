"""Python SDK for the Moltskin local API."""

from __future__ import annotations

import hmac
import os
from pathlib import Path
import secrets
import sys
from typing import Any

import httpx

ROOT = Path(__file__).resolve().parents[1]


class MoltskinError(RuntimeError):
    """An error returned by the Moltskin API."""

    def __init__(self, code: str, message: str, status: int = 0):
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message
        self.status = status


def _candidate_data_dirs() -> list[Path]:
    explicit = os.environ.get("MOLTSKIN_DATA_DIR")
    if explicit:
        return [Path(explicit).expanduser()]
    dirs = [ROOT / "data"]
    if sys.platform == "darwin":
        mac_dir = Path.home() / "Library" / "Application Support" / "Moltskin"
        if mac_dir not in dirs:
            dirs.append(mac_dir)
    return dirs


def _probe_live_service(base_url: str, token: str) -> bool:
    challenge = secrets.token_hex(16)
    try:
        with httpx.Client(trust_env=False, timeout=0.8) as probe_client:
            res = probe_client.get(
                f"{base_url}/api/v1/health",
                params={"panel_challenge": challenge},
            )
        if res.status_code != 200:
            return False
        proof = res.json().get("panel_proof")
        expected = hmac.digest(
            token.encode("utf-8"),
            b"moltskin-panel-v1\0" + challenge.encode("utf-8"),
            "sha256",
        ).hex()
        return isinstance(proof, str) and hmac.compare_digest(proof, expected)
    except Exception:  # noqa: BLE001
        return False


def _resolve_default_connection(
    base_url: str | None = None,
    token: str | None = None,
) -> tuple[str, str]:
    explicit_api = (base_url or os.environ.get("MOLTSKIN_API", "")).strip().rstrip("/")
    explicit_token = (token or os.environ.get("MOLTSKIN_TOKEN", "")).strip()
    if explicit_api and explicit_token:
        return explicit_api, explicit_token

    candidates: list[tuple[str, str]] = []
    for data_dir in _candidate_data_dirs():
        token_file = data_dir / "api.token"
        if not token_file.is_file():
            continue
        tok = explicit_token or token_file.read_text(encoding="utf-8").strip()
        if not tok:
            continue
        if explicit_api:
            url = explicit_api
        else:
            port = "8765"
            port_file = data_dir / "manager-port"
            if port_file.is_file():
                raw_port = port_file.read_text(encoding="utf-8").strip()
                if raw_port.isdigit():
                    port = raw_port
            url = f"http://127.0.0.1:{port}"
        candidates.append((url, tok))
        if not explicit_api and url != "http://127.0.0.1:8765":
            candidates.append(("http://127.0.0.1:8765", tok))

    if explicit_token and not candidates:
        return (explicit_api or "http://127.0.0.1:8765"), explicit_token

    if not candidates:
        token_file = _candidate_data_dirs()[0] / "api.token"
        raise MoltskinError("TOKEN_NOT_FOUND", f"API token not found at {token_file}")

    if len(candidates) == 1:
        return candidates[0]

    for url, tok in candidates:
        if _probe_live_service(url, tok):
            return url, tok
    return candidates[0]


def detect_caller_agent(explicit: str | None = None) -> str:
    """Auto-detect which external AI agent (Antigravity / Claude / Codex / Cursor) is driving Moltskin."""
    raw = (explicit or os.environ.get("MOLTSKIN_AGENT_CLIENT") or "").strip().lower()
    if raw:
        return raw
    if os.environ.get("ANTIGRAVITY_AGENT") or os.environ.get("GEMINI_CLI"):
        return "antigravity"
    if os.environ.get("CLAUDECODE") or os.environ.get("CLAUDE_CODE_ENTRYPOINT"):
        return "claude"
    if os.environ.get("CODEX_CI") or os.environ.get("CODEX_SANDBOX") or os.environ.get("OPENAI_CODEX"):
        return "codex"
    if os.environ.get("CURSOR_AGENT") or os.environ.get("CURSOR_TRACE_ID"):
        return "cursor"
    return ""


class MoltskinClient:
    """Synchronous client for a running Moltskin service."""

    def __init__(
        self,
        base_url: str | None = None,
        token: str | None = None,
        timeout: float = 180.0,
        agent_source: str | None = None,
    ):
        resolved_url, resolved_token = _resolve_default_connection(base_url, token)
        self.base_url = resolved_url
        headers = {"Authorization": f"Bearer {resolved_token}"}
        caller = detect_caller_agent(agent_source)
        if caller:
            headers["X-Moltskin-Agent"] = caller
        self._client = httpx.Client(
            base_url=f"{self.base_url}/api/v1",
            headers=headers,
            timeout=timeout,
        )

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> "MoltskinClient":
        return self

    def __exit__(self, *args: Any) -> None:
        self.close()

    def _request(self, method: str, path: str, **kwargs: Any) -> Any:
        response = self._client.request(method, path, **kwargs)
        if response.status_code >= 400:
            try:
                error = response.json().get("error") or {}
            except Exception:  # noqa: BLE001
                error = {}
            raise MoltskinError(
                error.get("code", "HTTP_ERROR"),
                error.get("message", response.text),
                response.status_code,
            )
        body = response.json()
        return body.get("data", body)

    # Profiles -----------------------------------------------------------------

    def list_profiles(
        self,
        status: str = "",
        q: str = "",
        page_size: int = 200,
        group_id: str = "",
        tag: str = "",
        field: str = "all",
        op: str = "contains",
        sort: str = "last_opened",
        order: str = "desc",
    ) -> list[dict[str, Any]]:
        data = self._request(
            "GET",
            "/profiles",
            params={
                "page_size": page_size,
                "status": status,
                "q": q,
                "group_id": group_id,
                "tag": tag,
                "field": field,
                "op": op,
                "sort": sort,
                "order": order,
            },
        )
        return data["items"]

    def get_profile(self, profile_id: str) -> dict[str, Any]:
        return self._request("GET", f"/profiles/{profile_id}")

    def create_profile(
        self,
        name: str,
        os_family: str = "auto",
        proxy_id: str | None = None,
        proxy_text: str = "",
        tags: list[str] | None = None,
        remark: str = "",
        group_id: str | None = None,
        headless: bool = False,
        auto_preset: bool = True,
        startup_urls: list[str] | None = None,
        **extra: Any,
    ) -> dict[str, Any]:
        legacy_os = extra.pop("os", None)
        if os_family == "auto" and legacy_os in ("windows", "macos", "linux"):
            os_family = legacy_os
        body: dict[str, Any] = {
            "name": name,
            "engine": "chromium",
            "proxy_id": proxy_id,
            "group_id": group_id,
            "tags": tags or [],
            "remark": remark,
            "headless": headless,
            **extra,
        }
        if startup_urls:
            body.setdefault("startup_page", "custom")
            body["startup_urls"] = startup_urls
        if auto_preset:
            preset = self.generate_chromium_preset(os_family=os_family)
            for key in (
                "chromium_platform",
                "chromium_user_agent",
                "chromium_webgl",
                "chromium_screen",
                "browser_window_size",
                "chromium_hardware_concurrency",
                "chromium_device_memory",
                "chromium_canvas_noise",
                "chromium_audio_noise",
                "geolocation",
                "webrtc_policy",
            ):
                body.setdefault(key, preset.get(key))
        created = self._request("POST", "/profiles", json=body)
        if proxy_text and proxy_text.strip():
            res = self.assign_proxy(created["id"], mode="custom", text=proxy_text)
            return res.get("profile", created)
        return created

    def update_profile(self, profile_id: str, **fields: Any) -> dict[str, Any]:
        payload = {k: v for k, v in fields.items() if v is not None}
        return self._request("PATCH", f"/profiles/{profile_id}", json=payload)

    def delete_profile(self, profile_id: str, delete_data: bool = True) -> dict[str, Any]:
        return self._request("DELETE", f"/profiles/{profile_id}", params={"delete_data": delete_data})

    def trash_profile(self, profile_id: str) -> dict[str, Any]:
        """Move a stopped profile to the recycle bin, keeping its local data."""
        return self._request("POST", f"/profiles/{profile_id}/trash")

    def list_trashed_profiles(self) -> list[dict[str, Any]]:
        return self._request("GET", "/trash/profiles")

    def restore_profile(self, profile_id: str) -> dict[str, Any]:
        return self._request("POST", f"/trash/profiles/{profile_id}/restore")

    def purge_trashed_profile(self, profile_id: str) -> dict[str, Any]:
        """Permanently delete a recycled profile and its local browser data."""
        return self._request("DELETE", f"/trash/profiles/{profile_id}")

    def duplicate_profile(self, profile_id: str, parts: list[str] | None = None) -> dict[str, Any]:
        """Copy a profile's configuration, plus the listed sync parts (e.g. ``["extensions", "bookmarks"]``)."""
        return self._request("POST", f"/profiles/{profile_id}/duplicate", json={"parts": parts or []})

    def reset_fingerprint(self, profile_id: str, os_family: str = "auto") -> dict[str, Any]:
        """New coherent Chromium fingerprint preset, cookies kept. The profile must be stopped."""
        return self._request(
            "POST",
            f"/profiles/{profile_id}/randomize-chromium",
            json={"os_family": os_family},
        )

    def generate_chromium_preset(
        self,
        os_family: str = "auto",
        chromium_version: str = "",
        seed: int | None = None,
    ) -> dict[str, Any]:
        return self._request(
            "POST",
            "/chromium/fingerprint-preset",
            json={"os_family": os_family, "chromium_version": chromium_version, "seed": seed},
        )

    def randomize_chromium(self, profile_id: str, os_family: str = "auto") -> dict[str, Any]:
        return self.reset_fingerprint(profile_id, os_family=os_family)

    def launch(self, profile_id: str, *, background: bool = False) -> dict[str, Any]:
        payload = {"background": True} if background else None
        return self._request("POST", f"/profiles/{profile_id}/launch", json=payload)

    def stop(self, profile_id: str) -> dict[str, Any]:
        return self._request("POST", f"/profiles/{profile_id}/stop")

    def status(self, profile_id: str) -> dict[str, Any]:
        return self._request("GET", f"/profiles/{profile_id}/status")

    def verify(self, profile_id: str) -> dict[str, Any]:
        return self._request("POST", f"/profiles/{profile_id}/verify")

    def self_test(self, profile_id: str) -> dict[str, Any]:
        return self._request("POST", f"/profiles/{profile_id}/self-test")

    # Cookies -----------------------------------------------------------------

    def get_cookies(self, profile_id: str, domain: str = "") -> list[dict[str, Any]]:
        data = self._request("GET", f"/profiles/{profile_id}/cookies", params={"domain": domain})
        return data["cookies"]

    def set_cookies(self, profile_id: str, cookies: Any, mode: str = "merge") -> dict[str, Any]:
        payload = {"text": cookies, "mode": mode} if isinstance(cookies, str) else {"cookies": cookies, "mode": mode}
        return self._request("PUT", f"/profiles/{profile_id}/cookies", json=payload)

    def export_cookies(self, profile_id: str, format: str = "json") -> str:
        response = self._client.get(f"/profiles/{profile_id}/cookies/export", params={"format": format})
        response.raise_for_status()
        return response.text

    def copy_cookies(self, profile_id: str, source_id: str, mode: str = "merge") -> dict[str, Any]:
        return self._request(
            "POST", f"/profiles/{profile_id}/cookies/copy-from/{source_id}", params={"mode": mode}
        )

    def clear_cookies(self, profile_id: str) -> dict[str, Any]:
        return self._request("DELETE", f"/profiles/{profile_id}/cookies")

    # Extensions --------------------------------------------------------------

    def list_extensions(self) -> list[dict[str, Any]]:
        return self._request("GET", "/extensions")

    def upload_extension(self, filename: str, content: bytes) -> dict[str, Any]:
        import base64

        return self._request(
            "POST",
            "/extensions",
            json={"filename": filename, "content": base64.b64encode(content).decode()},
        )

    def delete_extension(self, ext_id: str) -> dict[str, Any]:
        return self._request("DELETE", f"/extensions/{ext_id}")

    def get_profile_extensions(self, profile_id: str) -> list[str]:
        return self._request("GET", f"/profiles/{profile_id}/extensions")["ids"]

    def set_profile_extensions(self, profile_id: str, ids: list[str]) -> list[str]:
        return self._request("PUT", f"/profiles/{profile_id}/extensions", json={"ids": ids})["ids"]

    # State sync / backup -----------------------------------------------------

    def state_size(self, profile_id: str) -> dict[str, Any]:
        return self._request("GET", f"/profiles/{profile_id}/state-size")

    def sync_state(
        self, profile_id: str, source_id: str, parts: str = "cookies,storage"
    ) -> dict[str, Any]:
        return self._request(
            "POST", f"/profiles/{profile_id}/sync-from/{source_id}", params={"parts": parts}
        )

    def sync_state_to(self, source_id: str, target_ids: list[str], parts: list[str]) -> dict[str, Any]:
        """Overwrite many targets with the source's parts; each target reports its own result."""
        return self._request(
            "POST", f"/profiles/{source_id}/sync-to", json={"target_ids": target_ids, "parts": parts}
        )

    def cloud_account(self) -> dict[str, Any]:
        return self._request("GET", "/cloud/account")

    def cloud_login(self, email: str, password: str, server_url: str | None = None) -> dict[str, Any]:
        payload: dict[str, Any] = {"email": email, "password": password}
        if server_url:
            payload["server_url"] = server_url
        return self._request("POST", "/cloud/login", json=payload)

    def cloud_logout(self) -> dict[str, Any]:
        return self._request("POST", "/cloud/logout")

    def cloud_set_auto_sync(self, enabled: bool) -> dict[str, Any]:
        return self._request("PUT", "/cloud/settings", json={"auto_sync": enabled})

    def cloud_sync_now(self) -> dict[str, Any]:
        """Start an auto-sync pass in the background."""
        return self._request("POST", "/cloud/sync-now")

    def cloud_profiles(self) -> dict[str, Any]:
        return self._request("GET", "/cloud/profiles")

    def cloud_upload(self, profile_id: str, force: bool = False, workspace_id: str | None = None) -> dict[str, Any]:
        """Upload a stopped profile; ``force`` overwrites a newer revision from another device.

        ``workspace_id`` names a team for a profile that does not sync yet or syncs with the
        personal space (which moves it into the team).
        """
        return self._request(
            "POST", f"/cloud/profiles/{profile_id}/upload", json={"force": force, "workspace_id": workspace_id}
        )

    def cloud_download(
        self, profile_id: str, confirm_cross_os: bool = False, workspace_id: str | None = None
    ) -> dict[str, Any]:
        return self._request(
            "POST", f"/cloud/profiles/{profile_id}/download",
            json={"confirm_cross_os": confirm_cross_os, "workspace_id": workspace_id},
        )

    def cloud_create_team(self, name: str) -> dict[str, Any]:
        return self._request("POST", "/cloud/teams", json={"name": name})

    def cloud_team_members(self, workspace_id: str) -> list[dict[str, Any]]:
        return self._request("GET", f"/cloud/teams/{workspace_id}/members")

    def cloud_add_member(self, workspace_id: str, email: str, role: str = "member") -> dict[str, Any]:
        """Add an existing account to a team as ``admin``, ``member`` or ``use_only``."""
        return self._request("POST", f"/cloud/teams/{workspace_id}/members", json={"email": email, "role": role})

    def cloud_assign_profiles(self, workspace_id: str, user_id: str, profile_ids: list[str]) -> dict[str, Any]:
        return self._request(
            "PUT", f"/cloud/teams/{workspace_id}/members/{user_id}/profiles", json={"profile_ids": profile_ids}
        )

    def download_backup(self, include_profiles: bool = False) -> bytes:
        response = self._client.get(
            "/backup", params={"include_profiles": "true" if include_profiles else "false"}
        )
        response.raise_for_status()
        return response.content

    def restore_backup(self, archive: bytes) -> dict[str, Any]:
        response = self._client.post(
            "/backup/restore", files={"file": ("backup.zip", archive, "application/zip")}
        )
        if response.status_code >= 400:
            error = response.json().get("error", {})
            raise MoltskinError(error.get("code", "HTTP_ERROR"), error.get("message", response.text))
        return response.json()["data"]

    # Schedules ---------------------------------------------------------------

    def list_schedules(self) -> list[dict[str, Any]]:
        return self._request("GET", "/schedules")

    def create_schedule(
        self,
        name: str,
        action: str = "launch",
        time_of_day: str = "09:00",
        weekdays: list[int] | None = None,
        target_type: str = "all",
        target_ids: list[str] | None = None,
    ) -> dict[str, Any]:
        return self._request(
            "POST",
            "/schedules",
            json={
                "name": name,
                "action": action,
                "time_of_day": time_of_day,
                "weekdays": weekdays or [1, 2, 3, 4, 5, 6, 7],
                "target_type": target_type,
                "target_ids": target_ids or [],
            },
        )

    def run_schedule(self, schedule_id: str) -> dict[str, Any]:
        return self._request("POST", f"/schedules/{schedule_id}/run")

    def delete_schedule(self, schedule_id: str) -> dict[str, Any]:
        return self._request("DELETE", f"/schedules/{schedule_id}")

    def batch_async(self, action: str, ids: list[str]) -> dict[str, Any]:
        return self._request("POST", "/profiles/batch-async", json={"action": action, "ids": ids})

    def job(self, job_id: str) -> dict[str, Any]:
        return self._request("GET", f"/jobs/{job_id}")

    def batch(
        self,
        action: str,
        ids: list[str],
        group_id: str | None = None,
        tags: list[str] | None = None,
        delete_data: bool = True,
    ) -> dict[str, Any]:
        return self._request(
            "POST",
            "/profiles/batch",
            json={
                "action": action,
                "ids": ids,
                "group_id": group_id,
                "tags": tags,
                "delete_data": delete_data,
            },
        )

    # Proxies & smart proxy parser --------------------------------------------

    def list_proxies(self) -> list[dict[str, Any]]:
        return self._request("GET", "/proxies")

    def create_proxy(
        self,
        name: str,
        host: str,
        port: int,
        protocol: str = "http",
        username: str | None = None,
        password: str | None = None,
    ) -> dict[str, Any]:
        return self._request(
            "POST",
            "/proxies",
            json={
                "name": name,
                "protocol": protocol,
                "host": host,
                "port": port,
                "username": username,
                "password": password,
            },
        )

    def parse_proxy(self, text: str) -> dict[str, Any]:
        """Parse vendor curl / URI / host:port:user:pass proxy snippet."""
        return self._request("POST", "/proxies/parse", json={"text": text})

    def test_proxy(
        self,
        *,
        text: str = "",
        protocol: str = "http",
        host: str = "",
        port: int = 0,
        username: str | None = None,
        password: str | None = None,
        channel: str = "ipinfo",
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {"channel": channel}
        if text and text.strip():
            payload["text"] = text
        else:
            payload.update(
                {
                    "protocol": protocol,
                    "host": host,
                    "port": port,
                    "username": username,
                    "password": password,
                }
            )
        return self._request("POST", "/proxies/test", json=payload)

    def direct_ip(self, *, refresh: bool = False, channel: str = "ipinfo") -> dict[str, Any]:
        return self._request("GET", "/network/direct-ip", params={"refresh": refresh, "channel": channel})

    def assign_proxy(
        self,
        profile_id: str,
        *,
        mode: str = "custom",
        text: str = "",
        proxy_id: str | None = None,
        protocol: str = "http",
        host: str = "",
        port: int = 0,
        username: str | None = None,
        password: str | None = None,
        name: str | None = None,
        channel: str = "ipinfo",
        auto_check: bool = True,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {"mode": mode, "channel": channel, "auto_check": auto_check}
        if mode == "pool":
            payload["proxy_id"] = proxy_id
        elif mode == "custom":
            if text and text.strip():
                payload["text"] = text
                if name:
                    payload["name"] = name
            else:
                payload.update(
                    {
                        "name": name,
                        "protocol": protocol,
                        "host": host,
                        "port": port,
                        "username": username,
                        "password": password,
                    }
                )
        return self._request("PUT", f"/profiles/{profile_id}/proxy", json=payload)

    def align_proxy(self, profile_id: str) -> dict[str, Any]:
        return self._request("POST", f"/profiles/{profile_id}/align-proxy")

    def check_proxy(self, proxy_id: str, channel: str = "ipinfo") -> dict[str, Any]:
        return self._request("POST", f"/proxies/{proxy_id}/check", params={"channel": channel})

    def check_all_proxies(self) -> list[dict[str, Any]]:
        ids = [proxy["id"] for proxy in self.list_proxies()]
        return self._request("POST", "/proxies/check-batch", json={"ids": ids})

    # Groups / misc ------------------------------------------------------------

    def list_groups(self) -> list[dict[str, Any]]:
        return self._request("GET", "/groups")

    def create_group(self, name: str) -> dict[str, Any]:
        return self._request("POST", "/groups", json={"name": name})

    def rename_group(self, group_id: str, name: str) -> dict[str, Any]:
        return self._request("PATCH", f"/groups/{group_id}", json={"name": name})

    def delete_group(self, group_id: str) -> dict[str, Any]:
        return self._request("DELETE", f"/groups/{group_id}")

    def list_tags(self) -> list[dict[str, Any]]:
        return self._request("GET", "/tags")

    def stats(self) -> dict[str, Any]:
        return self._request("GET", "/stats")

    def logs(self, page: int = 1, page_size: int = 50, action: str = "") -> list[dict[str, Any]]:
        return self._request(
            "GET", "/logs", params={"page": page, "page_size": page_size, "action": action}
        )

    def engine_info(self) -> dict[str, Any]:
        return self._request("GET", "/engine")

    def export_profiles(self) -> dict[str, Any]:
        response = self._client.get("/export/profiles")
        response.raise_for_status()
        return response.json()

    def import_profiles(self, profiles: list[dict[str, Any]] | dict[str, Any]) -> dict[str, Any]:
        payload = {"profiles": profiles} if isinstance(profiles, list) else profiles
        return self._request("POST", "/import/profiles", json=payload)

    # Stealth page-level control (Moltskin Chromium) --------------------------

    def list_pages(self, profile_id: str) -> list[dict[str, Any]]:
        return self._request("GET", f"/profiles/{profile_id}/pages")["pages"]

    def new_page(self, profile_id: str, url: str = "about:blank") -> dict[str, Any]:
        return self._request("POST", f"/profiles/{profile_id}/pages", json={"url": url})

    def close_page(self, profile_id: str, target_id: str) -> dict[str, Any]:
        return self._request("DELETE", f"/profiles/{profile_id}/pages/{target_id}")

    def navigate(
        self,
        profile_id: str,
        url: str,
        *,
        target_id: str = "",
        wait_until: str = "load",
        timeout: float = 30.0,
    ) -> dict[str, Any]:
        return self._request(
            "POST",
            f"/profiles/{profile_id}/pages/navigate",
            json={
                "url": url,
                "target_id": target_id,
                "wait_until": wait_until,
                "timeout": timeout,
            },
        )

    def capture_network_json(
        self,
        profile_id: str,
        url: str,
        url_patterns: list[str] | tuple[str, ...],
        *,
        target_id: str = "",
        timeout: float = 8.0,
        min_captures: int = 1,
        max_captures: int = 6,
        settle_seconds: float = 0.35,
    ) -> dict[str, Any]:
        return self._request(
            "POST",
            f"/profiles/{profile_id}/pages/capture-network",
            json={
                "url": url,
                "url_patterns": list(url_patterns),
                "target_id": target_id,
                "timeout": timeout,
                "min_captures": min_captures,
                "max_captures": max_captures,
                "settle_seconds": settle_seconds,
            },
        )

    def navigate_history(
        self,
        profile_id: str,
        action: str = "back",
        *,
        target_id: str = "",
        timeout: float = 15.0,
    ) -> dict[str, Any]:
        return self._request(
            "POST",
            f"/profiles/{profile_id}/pages/history",
            json={"action": action, "target_id": target_id, "timeout": timeout},
        )

    def wait_for(
        self,
        profile_id: str,
        *,
        selector: str = "",
        text: str = "",
        url_contains: str = "",
        state: str = "visible",
        timeout: float = 15.0,
        target_id: str = "",
    ) -> dict[str, Any]:
        return self._request(
            "POST",
            f"/profiles/{profile_id}/pages/wait",
            json={
                "selector": selector,
                "text": text,
                "url_contains": url_contains,
                "state": state,
                "timeout": timeout,
                "target_id": target_id,
            },
        )

    def snapshot(
        self,
        profile_id: str,
        *,
        target_id: str = "",
        max_elements: int = 120,
        include_text: bool = True,
        text_offset: int = 0,
        requested_fields: list[str] | None = None,
    ) -> dict[str, Any]:
        """Read a page of text. Pass next_text_offset to continue on the same tab."""
        return self._request(
            "POST",
            f"/profiles/{profile_id}/pages/snapshot",
            json={
                "target_id": target_id,
                "max_elements": max_elements,
                "include_text": include_text,
                "text_offset": text_offset,
                "requested_fields": requested_fields,
            },
        )

    def move_mouse(
        self,
        profile_id: str,
        x: float,
        y: float,
        *,
        target_id: str = "",
        humanize: bool = True,
        speed: float = 1.0,
    ) -> dict[str, Any]:
        return self._request(
            "POST",
            f"/profiles/{profile_id}/pages/move",
            json={"x": x, "y": y, "target_id": target_id, "humanize": humanize, "speed": speed},
        )

    def click(
        self,
        profile_id: str,
        selector: str | None = None,
        *,
        x: float | None = None,
        y: float | None = None,
        target_id: str = "",
        button: str = "left",
        click_count: int = 1,
        humanize: bool = True,
        speed: float = 1.0,
    ) -> dict[str, Any]:
        return self._request(
            "POST",
            f"/profiles/{profile_id}/pages/click",
            json={
                "selector": selector,
                "x": x,
                "y": y,
                "target_id": target_id,
                "button": button,
                "click_count": click_count,
                "humanize": humanize,
                "speed": speed,
            },
        )

    def hover(
        self,
        profile_id: str,
        selector: str | None = None,
        *,
        x: float | None = None,
        y: float | None = None,
        target_id: str = "",
        humanize: bool = True,
        speed: float = 1.0,
    ) -> dict[str, Any]:
        return self._request(
            "POST",
            f"/profiles/{profile_id}/pages/hover",
            json={
                "selector": selector,
                "x": x,
                "y": y,
                "target_id": target_id,
                "humanize": humanize,
                "speed": speed,
            },
        )

    def drag(
        self,
        profile_id: str,
        *,
        source_selector: str | None = None,
        target_selector: str | None = None,
        source_x: float | None = None,
        source_y: float | None = None,
        target_x: float | None = None,
        target_y: float | None = None,
        target_id: str = "",
        humanize: bool = True,
        speed: float = 1.0,
    ) -> dict[str, Any]:
        return self._request(
            "POST",
            f"/profiles/{profile_id}/pages/drag",
            json={
                "source_selector": source_selector,
                "target_selector": target_selector,
                "source_x": source_x,
                "source_y": source_y,
                "target_x": target_x,
                "target_y": target_y,
                "target_id": target_id,
                "humanize": humanize,
                "speed": speed,
            },
        )

    def scroll(
        self,
        profile_id: str,
        *,
        delta_x: float = 0.0,
        delta_y: float = 600.0,
        selector: str | None = None,
        x: float | None = None,
        y: float | None = None,
        target_id: str = "",
        humanize: bool = True,
        speed: float = 1.0,
    ) -> dict[str, Any]:
        return self._request(
            "POST",
            f"/profiles/{profile_id}/pages/scroll",
            json={
                "delta_x": delta_x,
                "delta_y": delta_y,
                "selector": selector,
                "x": x,
                "y": y,
                "target_id": target_id,
                "humanize": humanize,
                "speed": speed,
            },
        )

    def fill(
        self,
        profile_id: str,
        selector: str,
        value: str,
        *,
        target_id: str = "",
        clear: bool = True,
        submit: bool = False,
        humanize: bool = True,
        speed: float = 1.0,
    ) -> dict[str, Any]:
        return self._request(
            "POST",
            f"/profiles/{profile_id}/pages/fill",
            json={
                "selector": selector,
                "value": value,
                "target_id": target_id,
                "clear": clear,
                "submit": submit,
                "humanize": humanize,
                "speed": speed,
            },
        )

    def press_key(
        self,
        profile_id: str,
        key: str,
        *,
        target_id: str = "",
        humanize: bool = True,
        speed: float = 1.0,
    ) -> dict[str, Any]:
        return self._request(
            "POST",
            f"/profiles/{profile_id}/pages/press",
            json={"key": key, "target_id": target_id, "humanize": humanize, "speed": speed},
        )

    def evaluate(
        self,
        profile_id: str,
        expression: str,
        *,
        target_id: str = "",
        isolated: bool = False,
        await_promise: bool = True,
    ) -> Any:
        return self._request(
            "POST",
            f"/profiles/{profile_id}/pages/evaluate",
            json={
                "expression": expression,
                "target_id": target_id,
                "isolated": isolated,
                "await_promise": await_promise,
            },
        )

    def screenshot(
        self,
        profile_id: str,
        *,
        target_id: str = "",
        full_page: bool = False,
        format: str = "png",
    ) -> dict[str, Any]:
        return self._request(
            "POST",
            f"/profiles/{profile_id}/pages/screenshot",
            json={"target_id": target_id, "full_page": full_page, "format": format},
        )

    # Social media 2FA, autofill, Synchronizer, Bookmarks & Cookie Robot -------

    def get_totp(self, profile_id: str) -> dict[str, Any]:
        return self._request("GET", f"/profiles/{profile_id}/totp")

    def autofill(self, profile_id: str, *, submit: bool = False, target_id: str = "") -> dict[str, Any]:
        return self._request("POST", f"/profiles/{profile_id}/autofill", json={"submit": submit, "target_id": target_id})

    def paste_human(
        self,
        profile_id: str,
        text: str,
        *,
        selector: str = "",
        clear: bool = False,
        submit: bool = False,
        target_id: str = "",
        speed: float = 1.2,
    ) -> dict[str, Any]:
        return self._request(
            "POST",
            f"/profiles/{profile_id}/paste-human",
            json={
                "text": text,
                "selector": selector,
                "clear": clear,
                "submit": submit,
                "target_id": target_id,
                "speed": speed,
            },
        )

    def arrange_windows(
        self,
        *,
        layout: str = "grid",
        profile_ids: list[str] | None = None,
        screen_width: int = 1728,
        screen_height: int = 1040,
        columns: int = 0,
    ) -> dict[str, Any]:
        return self._request(
            "POST",
            "/windows/arrange",
            json={
                "layout": layout,
                "profile_ids": profile_ids or [],
                "screen_width": screen_width,
                "screen_height": screen_height,
                "columns": columns,
            },
        )

    def broadcast_windows(
        self,
        action: str = "navigate",
        *,
        profile_ids: list[str] | None = None,
        url: str = "",
        text: str = "",
        texts_per_window: list[str] | None = None,
        selector: str = "",
        delta_y: float = 500.0,
        submit: bool = False,
    ) -> dict[str, Any]:
        return self._request(
            "POST",
            "/synchronizer/broadcast",
            json={
                "action": action,
                "profile_ids": profile_ids or [],
                "url": url,
                "text": text,
                "texts_per_window": texts_per_window or [],
                "selector": selector,
                "delta_y": delta_y,
                "submit": submit,
            },
        )

    def warmup_profile(
        self,
        profile_id: str,
        *,
        preset: str = "social_global",
        urls: list[str] | None = None,
        dwell_seconds: float = 2.0,
    ) -> dict[str, Any]:
        return self._request(
            "POST",
            f"/profiles/{profile_id}/warmup",
            json={"preset": preset, "urls": urls or [], "dwell_seconds": dwell_seconds},
        )

    def list_bookmarks(self, group_id: str = "") -> list[dict[str, Any]]:
        return self._request("GET", "/bookmarks", params={"group_id": group_id})

    def create_bookmark(self, title: str, url: str, *, folder: str = "", group_id: str = "") -> dict[str, Any]:
        return self._request("POST", "/bookmarks", json={"title": title, "url": url, "folder": folder, "group_id": group_id})

    def delete_bookmark(self, bookmark_id: str) -> dict[str, Any]:
        return self._request("DELETE", f"/bookmarks/{bookmark_id}")

    def upload_files(
        self,
        profile_id: str,
        files: list[str],
        *,
        selector: str = "input[type='file']",
        target_id: str = "",
    ) -> dict[str, Any]:
        return self._request(
            "POST",
            f"/profiles/{profile_id}/pages/upload",
            json={"files": files, "selector": selector, "target_id": target_id},
        )

    def stage_social_media(self, file_path: str) -> dict[str, Any]:
        p = Path(file_path).expanduser().resolve()
        if "127.0.0.1" in self.base_url or "localhost" in self.base_url:
            return self._request("POST", "/social-ops/media", json={"file_path": str(p)})
        return self._request(
            "POST",
            "/social-ops/media",
            params={"filename": p.name},
            content=p.read_bytes(),
            headers={"Content-Type": "application/octet-stream"},
        )

    def schedule_social_post(
        self,
        title: str,
        *,
        content_body: str = "",
        media_paths: list[str] | None = None,
        media_urls: list[str] | None = None,
        profile_id: str | None = None,
        platform: str = "TikTok",
        scheduled_at: str = "",
        jitter_minutes: int = 12,
        swap_out_after: bool = True,
    ) -> dict[str, Any]:
        urls = list(media_urls or [])
        for fp in media_paths or []:
            staged = self.stage_social_media(fp)
            if staged["url"] not in urls:
                urls.append(staged["url"])
        return self._request(
            "POST",
            "/social-ops/calendar",
            json={
                "domain": "social",
                "task_type": "post",
                "title": title,
                "content_body": content_body,
                "media_urls": urls,
                "profile_id": profile_id,
                "platform": platform,
                "scheduled_at": scheduled_at,
                "jitter_minutes": jitter_minutes,
                "swap_out_after": swap_out_after,
            },
        )

    # MCP-matching method aliases for ergonomic parity ------------------------
    upload_file_to_page = upload_files
    navigate_page = navigate
    snapshot_page = snapshot
    click_page = click
    hover_page = hover
    drag_page = drag
    scroll_page = scroll
    wait_for_page = wait_for
    fill_page = fill
    evaluate_page = evaluate
    screenshot_page = screenshot

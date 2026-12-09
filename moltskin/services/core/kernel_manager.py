"""Multi-version Moltskin Chromium kernel catalog, verified download/install & uninstall manager."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import tarfile
import tempfile
import threading
import time
import zipfile
from pathlib import Path
from typing import Any
from urllib.error import URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen

from chromium import native as chromium_native
from platforms import current as host_platform

from . import config, db

REPO_ROOT = Path(__file__).resolve().parents[3]
BUNDLED_CATALOG_PATH = REPO_ROOT / "chromium" / "kernels_catalog.json"
VERSION_RE = re.compile(r"^[0-9]+(?:\.[0-9]+){3}$")
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
MAX_EXTRACTED_BYTES = 2 * 1024 * 1024 * 1024  # 2 GiB safety ceiling


class KernelError(ValueError):
    """Raised on invalid kernel operation or verification failure."""


_LOCK = threading.Lock()
_INSTALL_TASKS: dict[str, dict[str, Any]] = {}


def kernels_dir() -> Path:
    return (config.DATA_DIR / "kernels").resolve()


def platform_key() -> str:
    fam = getattr(host_platform, "family", "")
    arch = host_platform.host_arch()
    if fam == "macos":
        return "macos_arm64" if arch == "arm64" else "macos_x64"
    if fam == "windows":
        return "windows_x64"
    return "linux_x86_64"


def _dir_size_mb(path: Path) -> float:
    total = 0
    if not path.exists():
        return 0.0
    if path.is_file():
        return round(path.stat().st_size / (1024 * 1024), 1)
    for root, _dirs, files in os.walk(path):
        for fn in files:
            try:
                total += (Path(root) / fn).stat().st_size
            except OSError:
                pass
    return round(total / (1024 * 1024), 1)


def load_catalog() -> list[dict[str, Any]]:
    """Load bundled kernel catalog (optionally overridden by MOLTSKIN_KERNELS_CATALOG_PATH)."""
    override = os.environ.get("MOLTSKIN_KERNELS_CATALOG_PATH", "").strip()
    path = Path(override) if override else BUNDLED_CATALOG_PATH
    if not path.is_file():
        return []
    raw = json.loads(path.read_text(encoding="utf-8"))
    items = raw.get("kernels") or []
    return [dict(item) for item in items if isinstance(item, dict) and item.get("version")]


def _profile_usage_by_version() -> dict[str, dict[str, int]]:
    usage: dict[str, dict[str, int]] = {}
    try:
        with db.session() as conn:
            rows = conn.execute(
                "SELECT COALESCE(chromium_version, '') AS ver, status FROM profiles"
            ).fetchall()
        for r in rows:
            ver = str(r["ver"] or "").strip()
            if not ver:
                continue
            slot = usage.setdefault(ver, {"profiles": 0, "running": 0})
            slot["profiles"] += 1
            if r["status"] == "running":
                slot["running"] += 1
    except Exception:  # noqa: BLE001
        pass
    return usage


def list_kernels() -> dict[str, Any]:
    """Return merged view of installed builds, downloadable catalog entries, and active tasks."""
    builds, default_ver, problem = chromium_native.build_catalog()
    pkey = platform_key()
    kdir = kernels_dir()
    usage = _profile_usage_by_version()
    catalog = load_catalog()

    with _LOCK:
        tasks_snapshot = {k: dict(v) for k, v in _INSTALL_TASKS.items()}

    entries: list[dict[str, Any]] = []
    seen: set[str] = set()

    for item in catalog:
        ver = str(item["version"])
        seen.add(ver)
        dl_meta = (item.get("downloads") or {}).get(pkey) or {}
        dl_url = str(dl_meta.get("url") or "").strip()
        dl_sha = str(dl_meta.get("sha256") or "").strip().lower()
        dl_size_mb = float(dl_meta.get("size_mb") or 0)

        installed_build = builds.get(ver)
        managed_path = kdir / ver
        is_managed = managed_path.is_dir() and installed_build is not None
        is_default = ver == default_ver
        task = tasks_snapshot.get(ver)

        entries.append(
            {
                "version": ver,
                "major": int(item.get("major") or int(ver.split(".")[0])),
                "channel": str(item.get("channel") or "stable"),
                "channel_label": str(item.get("channel_label") or "Stable"),
                "channel_label_zh": str(item.get("channel_label_zh") or "稳定版"),
                "commit": str(item.get("commit") or ""),
                "recommended": bool(item.get("recommended", False)),
                "description": str(item.get("description") or ""),
                "description_zh": str(item.get("description_zh") or ""),
                "installed": installed_build is not None,
                "is_default": is_default,
                "can_uninstall": is_managed and not is_default,
                "binary_path": str(installed_build.binary) if installed_build else "",
                "capabilities_count": len(installed_build.capabilities) if installed_build else 0,
                "installed_size_mb": _dir_size_mb(managed_path) if is_managed else 0.0,
                "download_available": bool(dl_url and SHA256_RE.fullmatch(dl_sha)),
                "download_url": dl_url,
                "download_sha256": dl_sha,
                "download_size_mb": dl_size_mb,
                "profiles_count": usage.get(ver, {}).get("profiles", 0),
                "running_count": usage.get(ver, {}).get("running", 0),
                "task": task,
            }
        )

    # Also surface any custom/local installed builds not listed in the curated catalog
    for ver, build in sorted(builds.items(), reverse=True):
        if ver in seen:
            continue
        managed_path = kdir / ver
        is_managed = managed_path.is_dir()
        is_default = ver == default_ver
        entries.append(
            {
                "version": ver,
                "major": int(ver.split(".")[0]),
                "channel": "custom",
                "channel_label": "Local / Custom",
                "channel_label_zh": "本地自编译内核",
                "commit": "",
                "recommended": is_default,
                "description": "Detected locally installed Moltskin Chromium build.",
                "description_zh": "本机探测到的已安装 Moltskin Chromium 内核。",
                "installed": True,
                "is_default": is_default,
                "can_uninstall": is_managed and not is_default,
                "binary_path": str(build.binary),
                "capabilities_count": len(build.capabilities),
                "installed_size_mb": _dir_size_mb(managed_path) if is_managed else 0.0,
                "download_available": False,
                "download_url": "",
                "download_sha256": "",
                "download_size_mb": 0.0,
                "profiles_count": usage.get(ver, {}).get("profiles", 0),
                "running_count": usage.get(ver, {}).get("running", 0),
                "task": tasks_snapshot.get(ver),
            }
        )

    return {
        "platform": pkey,
        "default_version": default_ver,
        "kernels_dir": str(kdir),
        "problem": problem,
        "kernels": entries,
    }


# ---------------------------------------------------------------------------
# Safe archive extraction (blocks traversal, absolute paths, symlink escapes)
# ---------------------------------------------------------------------------


def _safe_extract_tar(archive_path: Path, dest_dir: Path) -> None:
    dest_resolved = dest_dir.resolve()
    total_bytes = 0
    with tarfile.open(archive_path, "r:*") as tf:
        for member in tf.getmembers():
            member_path = Path(member.name)
            if member_path.is_absolute() or ".." in member_path.parts:
                raise KernelError(f"内核安装包含有不安全的路径，已拒绝解压：{member.name}")
            target = (dest_resolved / member_path).resolve()
            if target != dest_resolved and dest_resolved not in target.parents:
                raise KernelError(f"内核安装包含有不安全的路径，已拒绝解压：{member.name}")
            if member.issym() or member.islnk():
                link_target = Path(member.linkname)
                if link_target.is_absolute():
                    raise KernelError(f"内核安装包含有指向包外的链接，已拒绝解压：{member.name}")
                resolved_link = (target.parent / link_target).resolve()
                if resolved_link != dest_resolved and dest_resolved not in resolved_link.parents:
                    raise KernelError(f"内核安装包含有指向包外的链接，已拒绝解压：{member.name}")
            if member.isfile():
                total_bytes += int(member.size or 0)
                if total_bytes > MAX_EXTRACTED_BYTES:
                    raise KernelError("内核安装包解压后超过大小上限")
        tf.extractall(dest_resolved, filter="tar")


def _safe_extract_zip(archive_path: Path, dest_dir: Path) -> None:
    dest_resolved = dest_dir.resolve()
    total_bytes = 0
    with zipfile.ZipFile(archive_path, "r") as zf:
        for info in zf.infolist():
            member_path = Path(info.filename)
            if member_path.is_absolute() or ".." in member_path.parts:
                raise KernelError(f"内核安装包含有不安全的路径，已拒绝解压：{info.filename}")
            target = (dest_resolved / member_path).resolve()
            if target != dest_resolved and dest_resolved not in target.parents:
                raise KernelError(f"内核安装包含有不安全的路径，已拒绝解压：{info.filename}")
            # Block zip symlinks (Unix mode 0120000)
            unix_mode = (info.external_attr >> 16) & 0o170000
            if unix_mode == 0o120000:
                raise KernelError(f"内核安装包含有指向包外的链接，已拒绝解压：{info.filename}")
            total_bytes += int(info.file_size or 0)
            if total_bytes > MAX_EXTRACTED_BYTES:
                raise KernelError("内核安装包解压后超过大小上限")
        zf.extractall(dest_resolved)


def extract_kernel_archive(archive_path: Path, dest_dir: Path) -> None:
    name = archive_path.name.lower()
    if name.endswith(".zip"):
        _safe_extract_zip(archive_path, dest_dir)
    elif name.endswith((".tar.gz", ".tgz", ".tar.xz", ".tar")):
        _safe_extract_tar(archive_path, dest_dir)
    else:
        raise KernelError(f"不支持的内核安装包格式：{archive_path.name}")


def _set_task(version: str, **updates: Any) -> dict[str, Any]:
    with _LOCK:
        cur = _INSTALL_TASKS.setdefault(version, {"version": version, "started_at": time.time()})
        cur.update(updates)
        cur["updated_at"] = time.time()
        return dict(cur)


def _find_extracted_binary(stage_dir: Path) -> Path | None:
    glob_pattern = host_platform.chromium_catalog_glob()
    patterns = [glob_pattern, f"*/{glob_pattern}"]
    if getattr(host_platform, "family", "") == "macos":
        patterns.extend([
            "Moltskin Browser.app/Contents/MacOS/Chromium",
            "*/Moltskin Browser.app/Contents/MacOS/Chromium",
            "Chromium.app/Contents/MacOS/Chromium",
        ])
    elif getattr(host_platform, "family", "") == "windows":
        patterns.extend(["Browser/chrome.exe", "chrome.exe"])
    else:
        patterns.extend(["chrome/chrome", "chrome"])
    for pat in patterns:
        for cand in sorted(stage_dir.glob(pat)):
            if cand.is_file():
                return cand
    return None


def _run_install_worker(version: str, url: str, expected_sha256: str) -> None:
    parsed = urlparse(url)
    if parsed.scheme not in ("https", "http", "file"):
        _set_task(version, state="failed", error=f"不支持的下载地址协议：{parsed.scheme}")
        return

    filename = Path(parsed.path).name or f"moltskin-kernel-{version}.tar.gz"
    try:
        with tempfile.TemporaryDirectory(prefix=f"moltskin-kernel-{version}-") as tmp:
            tmp_path = Path(tmp)
            archive_path = tmp_path / filename
            stage_dir = tmp_path / "stage"
            stage_dir.mkdir(parents=True, exist_ok=True)

            _set_task(version, state="downloading", progress_pct=0, downloaded_bytes=0, total_bytes=0, error="")
            h = hashlib.sha256()
            req = Request(url, headers={"User-Agent": "Moltskin-Kernel-Manager/1.0"})
            with urlopen(req, timeout=60) as resp, archive_path.open("wb") as out:
                total = int(resp.headers.get("Content-Length") or 0)
                downloaded = 0
                while True:
                    chunk = resp.read(512 * 1024)
                    if not chunk:
                        break
                    out.write(chunk)
                    h.update(chunk)
                    downloaded += len(chunk)
                    pct = round((downloaded / total) * 100, 1) if total > 0 else 0.0
                    _set_task(
                        version,
                        state="downloading",
                        progress_pct=min(pct, 99.0),
                        downloaded_bytes=downloaded,
                        total_bytes=total,
                    )

            _set_task(version, state="verifying", progress_pct=99.0)
            actual_sha = h.hexdigest().lower()
            if actual_sha != expected_sha256.lower():
                raise KernelError(
                    f"Chromium {version} 安装包校验失败：SHA-256 不一致（应为 {expected_sha256[:12]}…，实际为 {actual_sha[:12]}…）"
                )

            _set_task(version, state="extracting", progress_pct=99.5)
            extract_kernel_archive(archive_path, stage_dir)

            binary = _find_extracted_binary(stage_dir)
            if binary is None:
                raise KernelError("安装包中没有找到 Moltskin Chromium 程序")

            _, probed_ver, caps = chromium_native.probe_capabilities(binary)
            if probed_ver != version:
                raise KernelError(f"内核版本不符：应为 {version}，实际为 {probed_ver}")
            if chromium_native.CAPABILITY not in caps:
                raise KernelError("该 Chromium 程序缺少 Moltskin 补丁")

            target_dir = kernels_dir() / version
            target_dir.parent.mkdir(parents=True, exist_ok=True)
            if target_dir.exists():
                shutil.rmtree(target_dir)
            shutil.move(str(stage_dir), str(target_dir))

            db.log("kernel.install", version, {"sha256": actual_sha, "capabilities": len(caps)})
            _set_task(version, state="installed", progress_pct=100.0, error="")
    except KernelError as exc:
        _set_task(version, state="failed", error=str(exc))
    except (URLError, OSError, ValueError, tarfile.TarError, zipfile.BadZipFile) as exc:
        _set_task(version, state="failed", error=f"下载或安装内核失败：{exc}")


def start_install(
    version: str,
    *,
    download_url: str = "",
    sha256: str = "",
    sync: bool = False,
) -> dict[str, Any]:
    ver = version.strip()
    if not VERSION_RE.fullmatch(ver):
        raise KernelError(f"Chromium 版本号格式不正确：{version}")

    with _LOCK:
        existing = _INSTALL_TASKS.get(ver)
        if existing and existing.get("state") in ("downloading", "verifying", "extracting"):
            return dict(existing)

    url = download_url.strip()
    expected_sha = sha256.strip().lower()
    if not url or not expected_sha:
        pkey = platform_key()
        match = next((it for it in load_catalog() if it.get("version") == ver), None)
        if match is None:
            raise KernelError(f"内核目录中没有 Chromium {ver}")
        dl_meta = (match.get("downloads") or {}).get(pkey) or {}
        url = url or str(dl_meta.get("url") or "").strip()
        expected_sha = expected_sha or str(dl_meta.get("sha256") or "").strip().lower()

    if not url:
        raise KernelError(f"Chromium {ver} 还没有发布 {platform_key()} 平台的预编译安装包")
    if not SHA256_RE.fullmatch(expected_sha):
        raise KernelError("安装内核需要有效的 SHA-256 校验值（64 位十六进制）")

    task = _set_task(ver, state="downloading", progress_pct=0.0, downloaded_bytes=0, total_bytes=0, error="")
    if sync:
        _run_install_worker(ver, url, expected_sha)
        with _LOCK:
            return dict(_INSTALL_TASKS[ver])

    t = threading.Thread(target=_run_install_worker, args=(ver, url, expected_sha), daemon=True)
    t.start()
    return task


def uninstall_kernel(version: str) -> dict[str, Any]:
    ver = version.strip()
    if not VERSION_RE.fullmatch(ver):
        raise KernelError(f"Chromium 版本号格式不正确：{version}")

    _builds, default_ver, _ = chromium_native.build_catalog()
    if ver == default_ver:
        raise KernelError(f"不能卸载内置的默认内核 Chromium {ver}")

    usage = _profile_usage_by_version().get(ver, {})
    if usage.get("running", 0) > 0:
        raise KernelError(f"Chromium {ver} 正被 {usage['running']} 个运行中的窗口使用，请先关闭这些窗口")

    target_dir = (kernels_dir() / ver).resolve()
    if not target_dir.is_relative_to(kernels_dir()) or not target_dir.is_dir():
        raise KernelError(f"Chromium {ver} 不是通过内核管理安装的，无法卸载")

    shutil.rmtree(target_dir)
    with _LOCK:
        _INSTALL_TASKS.pop(ver, None)
    db.log("kernel.uninstall", ver, {})
    return {"version": ver, "uninstalled": True}

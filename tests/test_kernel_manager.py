"""Offline tests for multi-version Chromium kernel catalog, verified install & safe uninstall."""

from __future__ import annotations

import hashlib
import io
import tarfile
from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from chromium import native as chromium_native
from moltskin.services.core import db, kernel_manager, main
from moltskin.services.core.security import get_token
from platforms import current as host_platform


def _make_fake_kernel_tar(tmp_path: Path, filename: str = "kernel.tar.gz") -> tuple[Path, str]:
    """Create a valid minimal tar.gz matching the host platform's chromium_catalog_glob()."""
    archive = tmp_path / filename
    fam = getattr(host_platform, "family", "")
    if fam == "macos":
        member_name = "Moltskin Browser.app/Contents/MacOS/Chromium"
    elif fam == "windows":
        member_name = "Browser/chrome.exe"
    else:
        member_name = "chrome/chrome"

    payload = b"#!/bin/sh\necho Chromium 156.0.8078.129\n"
    with tarfile.open(archive, "w:gz") as tf:
        info = tarfile.TarInfo(name=member_name)
        info.size = len(payload)
        info.mode = 0o755
        tf.addfile(info, io.BytesIO(payload))
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    return archive, digest


def test_list_kernels_api_returns_curated_three_versions():
    unauth = TestClient(main.app)
    assert unauth.get("/api/v1/kernels").status_code == 401

    client = TestClient(main.app, headers={"Authorization": f"Bearer {get_token()}"})
    resp = client.get("/api/v1/kernels")
    assert resp.status_code == 200
    data = resp.json()["data"]
    versions = [k["version"] for k in data["kernels"]]
    assert "159.0.8154.59" in versions
    assert "158.0.8127.88" in versions
    assert "156.0.8078.129" in versions
    es = next(k for k in data["kernels"] if k["version"] == "156.0.8078.129")
    assert es["channel"] == "extended_stable"


def test_extract_kernel_archive_blocks_path_traversal_and_symlink_escape(tmp_path: Path):
    bad_tar = tmp_path / "traversal.tar.gz"
    with tarfile.open(bad_tar, "w:gz") as tf:
        info = tarfile.TarInfo(name="../evil.txt")
        info.size = 4
        tf.addfile(info, io.BytesIO(b"evil"))
    with pytest.raises(kernel_manager.KernelError, match="不安全的路径"):
        kernel_manager.extract_kernel_archive(bad_tar, tmp_path / "out1")

    sym_tar = tmp_path / "symlink.tar.gz"
    with tarfile.open(sym_tar, "w:gz") as tf:
        info = tarfile.TarInfo(name="link")
        info.type = tarfile.SYMTYPE
        info.linkname = "/etc/passwd"
        tf.addfile(info)
    with pytest.raises(kernel_manager.KernelError, match="指向包外的链接"):
        kernel_manager.extract_kernel_archive(sym_tar, tmp_path / "out2")


def test_install_verifies_sha256_installs_and_uninstalls_cleanly(tmp_path: Path, data_dir: Path, monkeypatch: pytest.MonkeyPatch):
    db.init_db()
    archive, good_sha = _make_fake_kernel_tar(tmp_path)
    file_url = archive.resolve().as_uri()

    # 1) Wrong SHA-256 must fail cleanly without touching data/kernels/
    bad_res = kernel_manager.start_install(
        "156.0.8078.129",
        download_url=file_url,
        sha256="0" * 64,
        sync=True,
    )
    assert bad_res["state"] == "failed"
    assert "SHA-256 不一致" in bad_res["error"]
    assert not (data_dir / "kernels" / "156.0.8078.129").exists()

    # 2) Valid SHA-256 + probed Moltskin binary installs cleanly into data/kernels/156.0.8078.129/
    fake_caps = frozenset({chromium_native.CAPABILITY, chromium_native.CANVAS_NOISE_CAPABILITY})
    def _fake_probe(path):
        p = Path(path)
        if not p.exists():
            raise FileNotFoundError(p)
        return (p, "156.0.8078.129", fake_caps)

    monkeypatch.setattr(chromium_native, "probe_capabilities", _fake_probe)
    monkeypatch.setattr(
        chromium_native,
        "default_binary",
        lambda: tmp_path / "nonexistent-default",
    )

    ok_res = kernel_manager.start_install(
        "156.0.8078.129",
        download_url=file_url,
        sha256=good_sha,
        sync=True,
    )
    assert ok_res["state"] == "installed", ok_res
    assert (data_dir / "kernels" / "156.0.8078.129").is_dir()

    # Auto-discovered via chromium.native.build_catalog() & kernel_manager.list_kernels()
    listed = kernel_manager.list_kernels()
    es = next(k for k in listed["kernels"] if k["version"] == "156.0.8078.129")
    assert es["installed"] is True
    assert es["can_uninstall"] is True
    assert es["capabilities_count"] == 2

    # 3) Uninstall cleanly removes managed kernel directory
    unres = kernel_manager.uninstall_kernel("156.0.8078.129")
    assert unres["uninstalled"] is True
    assert not (data_dir / "kernels" / "156.0.8078.129").exists()

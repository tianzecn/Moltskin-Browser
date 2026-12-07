"""Offline checks for the per-architecture macOS Chromium build and kernel packaging."""

from __future__ import annotations

import hashlib
import os

import pytest

from chromium import build_macos
from moltskin.services.core import kernel_manager


@pytest.mark.parametrize("arch", ["arm64", "x64"])
def test_each_architecture_gets_its_own_output_and_target_cpu(arch):
    settings = build_macos.build_settings(arch).decode()
    base = (build_macos.MODULE / "args.gn").read_text()

    assert settings.startswith(base.rstrip("\n"))
    assert settings.endswith(f'\ntarget_cpu = "{arch}"\n')
    assert settings.count("target_cpu =") == 1
    assert build_macos.output_dir(arch).name == f"Moltskin-{arch}"


def test_kernel_package_round_trips_through_kernel_manager(tmp_path):
    app = tmp_path / "out" / "Chromium.app"
    framework = app / "Contents/Frameworks/Chromium Framework.framework"
    (app / "Contents/MacOS").mkdir(parents=True)
    (app / "Contents/MacOS/Chromium").write_bytes(b"binary")
    (framework / "Versions/A").mkdir(parents=True)
    (framework / "Versions/A/Chromium Framework").write_bytes(b"framework")
    os.symlink("A", framework / "Versions/Current")

    archive = build_macos.package_kernel(app, "x64", "159.0.8154.59", tmp_path / "dist")

    assert archive.name == "moltskin-kernel-159.0.8154.59-macos-x64.tar.gz"
    digest, name = archive.with_name(archive.name + ".sha256").read_text().split()
    assert name == archive.name
    assert digest == hashlib.sha256(archive.read_bytes()).hexdigest()

    stage = tmp_path / "stage"
    stage.mkdir()
    kernel_manager.extract_kernel_archive(archive, stage)
    assert (stage / "Chromium.app/Contents/MacOS/Chromium").read_bytes() == b"binary"
    current = stage / "Chromium.app/Contents/Frameworks/Chromium Framework.framework/Versions/Current"
    assert current.is_symlink() and os.readlink(current) == "A"
    assert not list(stage.rglob("._*"))

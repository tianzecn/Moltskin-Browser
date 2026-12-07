"""macOS host adapter."""

from __future__ import annotations

import os
import platform as host_platform
from pathlib import Path

from .posix import PosixPlatformAdapter


class MacOSPlatform(PosixPlatformAdapter):
    family = "macos"

    def __init__(self) -> None:
        super().__init__("macos")

    def host_os_label(self) -> str:
        return ("macOS " + host_platform.mac_ver()[0]).strip()

    def host_arch(self) -> str:
        return host_platform.machine()

    def default_chromium_binary(self) -> Path:
        configured = os.environ.get("MOLTSKIN_CHROMIUM_BINARY")
        if configured:
            return Path(configured).expanduser()
        out = Path.home() / "chromium-baseline" / "src" / "out"
        # chromium/build_macos.py writes one output per architecture; only the host's can run here.
        native_output = "Moltskin-arm64" if self.host_arch() == "arm64" else "Moltskin-x64"
        for directory in (native_output, "Moltskin", "MoltskinHardwarePrivacy", "MoltskinGraphicsPrivacy", "MoltskinLocation",
                          "MoltskinMedia", "MoltskinToolbar", "MoltskinPanel"):
            for app_name in ("Moltskin Browser.app", "Chromium.app"):
                binary = out / directory / app_name
                if (binary / "Contents" / "MacOS" / "Chromium").is_file():
                    return binary
        return out / "MoltskinFont" / "Chromium.app"

    def resolve_chromium_binary(self, path: Path) -> Path:
        if path.suffix == ".app":
            for exec_name in ("Moltskin Browser", "Chromium"):
                candidate = path / "Contents" / "MacOS" / exec_name
                if candidate.is_file():
                    return candidate
            return path / "Contents" / "MacOS" / "Chromium"
        return path

    def chromium_catalog_glob(self) -> str:
        return "*/Chromium.app/Contents/MacOS/Chromium"

    def disposable_keychain_args(self) -> list[str]:
        return ["--use-mock-keychain"]

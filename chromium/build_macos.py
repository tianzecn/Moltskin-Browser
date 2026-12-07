"""Build the pinned Moltskin Chromium for macOS arm64 or x64.

With depot_tools on PATH, run from the repository root:

    python3 chromium/build_macos.py ~/chromium-baseline --arch x64 --jobs 24
    python3 chromium/build_macos.py ~/chromium-baseline --arch arm64 --prepared
    python3 chromium/build_macos.py ~/chromium-baseline --arch x64 --prepared --package dist/kernels

One checkout serves both architectures: each one gets its own output directory
(``out/Moltskin-arm64``, ``out/Moltskin-x64``) with ``target_cpu`` appended to
the shared ``args.gn``. A build for the host architecture is run and must report
the pinned version and every desktop capability. A cross-compiled build cannot
run here, so only its Mach-O architecture is checked; probe it on a native host.
"""

from __future__ import annotations

import argparse
import hashlib
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tarfile

if __package__:
    from . import build_linux
else:
    import build_linux

MODULE = Path(__file__).resolve().parent
# gn target_cpu -> architecture name reported by lipo.
ARCHES = {"arm64": "arm64", "x64": "x86_64"}
APP_NAME = "Chromium.app"


def host_arch() -> str:
    return "arm64" if platform.machine().lower() in {"arm64", "aarch64"} else "x64"


def output_dir(arch: str) -> Path:
    return Path(f"out/Moltskin-{arch}")


def build_settings(arch: str) -> bytes:
    base = (MODULE / "args.gn").read_bytes()
    return base.rstrip(b"\n") + f'\n\ntarget_cpu = "{arch}"\n'.encode()


def binary_archs(binary: Path) -> set[str]:
    return set(subprocess.check_output(["lipo", "-archs", str(binary)], text=True).split())


def verify_app(app: Path, arch: str, pin: dict) -> None:
    binary = app / "Contents/MacOS/Chromium"
    archs = binary_archs(binary)
    if ARCHES[arch] not in archs:
        raise ValueError(f"{binary} is {' '.join(sorted(archs))}, expected {ARCHES[arch]}")
    if arch == host_arch():
        build_linux.verify_binary(binary, pin)
    else:
        print(f"Cross-compiled {ARCHES[arch]} build; run it on a native {arch} Mac to probe "
              f"its version and capabilities.\n{binary}", flush=True)


def package_kernel(app: Path, arch: str, version: str, dest: Path) -> Path:
    """Write the kernel archive the in-app kernel manager installs, plus its SHA-256 file."""
    dest.mkdir(parents=True, exist_ok=True)
    archive = dest / f"moltskin-kernel-{version}-macos-{arch}.tar.gz"
    partial = archive.with_name(archive.name + ".partial")
    # tarfile keeps the framework's relative symlinks and adds no AppleDouble files.
    with tarfile.open(partial, "w:gz") as tar:
        tar.add(app, arcname=APP_NAME)
    partial.replace(archive)
    digest = hashlib.sha256()
    with archive.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    checksum = archive.with_name(archive.name + ".sha256")
    checksum.write_text(f"{digest.hexdigest()}  {archive.name}\n")
    size_mb = round(archive.stat().st_size / (1024 * 1024))
    print(f"Kernel package {archive} ({size_mb} MB)\nsha256 {digest.hexdigest()}", flush=True)
    return archive


def build(checkout: Path, *, arch: str, jobs: int, prepared: bool, package: Path | None) -> None:
    pin = build_linux.load_pin()
    src = build_linux.prepare_checkout(checkout, pin, prepared=prepared)
    out_dir = build_linux.compile_chrome(src, output_dir(arch), build_settings(arch), jobs=jobs)
    app = out_dir / APP_NAME
    verify_app(app, arch, pin)
    if package is not None:
        package_kernel(app, arch, pin["version"], package)


def main() -> None:
    parser = argparse.ArgumentParser(description="Build the pinned Moltskin Chromium for macOS arm64 or x64.")
    parser.add_argument("checkout", type=Path, help="empty directory or gclient checkout containing src/")
    parser.add_argument("--arch", choices=sorted(ARCHES), default=host_arch(),
                        help="target CPU (default: this Mac's architecture)")
    parser.add_argument("--jobs", type=int, default=8, help="parallel compile jobs (default: 8)")
    parser.add_argument("--prepared", action="store_true",
                        help="reuse an already synced checkout with completed gclient hooks")
    parser.add_argument("--package", type=Path, metavar="DIR",
                        help="also write moltskin-kernel-<version>-macos-<arch>.tar.gz and .sha256 into DIR")
    args = parser.parse_args()
    if args.jobs < 1:
        parser.error("--jobs must be positive")
    if sys.platform != "darwin":
        parser.error("run this build on macOS")
    import fcntl
    for tool in ("git", "gn", "autoninja", "lipo", *(() if args.prepared else ("gclient",))):
        if not shutil.which(tool):
            parser.error(f"{tool} is missing from PATH; install Xcode and depot_tools")
    checkout = args.checkout.expanduser().resolve()
    if any(c.isspace() for c in str(checkout)):
        parser.error("Chromium needs a checkout path without spaces")
    package = args.package.expanduser().resolve() if args.package else None
    try:
        checkout.mkdir(parents=True, exist_ok=True)
        with (checkout / ".moltskin-build.lock").open("a") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                sys.exit(f"Another Moltskin build is using {checkout}")
            build(checkout, arch=args.arch, jobs=args.jobs, prepared=args.prepared, package=package)
    except (OSError, subprocess.SubprocessError, ValueError, tarfile.TarError) as exc:
        sys.exit(f"macOS build failed: {exc}")


if __name__ == "__main__":
    main()

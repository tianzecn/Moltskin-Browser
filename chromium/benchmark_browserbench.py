"""Run official BrowserBench MotionMark 1.3.1 & JetStream 3.0 on Moltskin Chromium.

Complements ``chromium/benchmark_speedometer3.py`` to complete the full
Apple/Google/Mozilla BrowserBench trilogy:
  - Speedometer 3.1 (Web App Responsiveness)
  - MotionMark 1.3.1 (Canvas / SVG / CSS Graphics Smoothness)
  - JetStream 3.0 (JavaScript & WebAssembly Execution)

Usage:
    uv run python chromium/benchmark_browserbench.py --md-out docs/browserbench-suite-report.md
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile
import time
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from chromium import native as chromium_native  # noqa: E402
from moltskin.services.core import cdp  # noqa: E402

MOTIONMARK_URL = "https://browserbench.org/MotionMark1.3.1/"
JETSTREAM_URL = "https://browserbench.org/JetStream/"


def _resolve_binary(explicit: str | None) -> Path:
    if explicit:
        p = Path(explicit).expanduser().resolve()
        if not p.is_file():
            raise FileNotFoundError(f"Chromium binary not found: {p}")
        return p
    found = chromium_native.default_binary()
    if found and found.is_file():
        return found.resolve()
    catalog, default_ver, _ = chromium_native.build_catalog()
    if default_ver and default_ver in catalog:
        return catalog[default_ver].binary.resolve()
    if catalog:
        return next(iter(catalog.values())).binary.resolve()
    raise FileNotFoundError("Could not locate Moltskin Chromium binary; pass --binary")


def _host_info(binary: Path) -> dict[str, Any]:
    _, version, caps = chromium_native.probe_capabilities(binary)
    cpu = platform.processor() or platform.machine()
    ram_gb = 0.0
    if sys.platform == "darwin":
        try:
            cpu = subprocess.check_output(["sysctl", "-n", "machdep.cpu.brand_string"], text=True).strip()
            mem_bytes = int(subprocess.check_output(["sysctl", "-n", "hw.memsize"], text=True).strip())
            ram_gb = round(mem_bytes / (1024**3), 1)
        except Exception:  # noqa: BLE001
            pass
    git_sha = ""
    try:
        git_sha = subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, text=True).strip()
    except Exception:  # noqa: BLE001
        pass
    return {
        "os": f"{platform.system()} {platform.release()}",
        "arch": platform.machine(),
        "cpu": cpu,
        "ram_gb": ram_gb,
        "chromium_version": version,
        "capabilities_count": len(caps),
        "git_commit": git_sha,
        "timestamp_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }


def _launch_headed(binary: Path, tmp_dir: Path, url: str) -> subprocess.Popen[bytes]:
    args = [
        str(binary),
        f"--user-data-dir={tmp_dir}",
        "--remote-debugging-port=0",
        "--remote-debugging-address=127.0.0.1",
        "--no-first-run",
        "--no-default-browser-check",
        "--disable-background-networking",
        "--disable-sync",
        "--disable-component-update",
        "--window-size=1280,900",
        "--moltskin-hide-webdriver",
        "--moltskin-canvas-noise=1234567",
        "--moltskin-client-rects-noise=1234567",
        "--moltskin-audio-noise=1234567",
        "--moltskin-port-scan-protection",
        url,
    ]
    proc = subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    cdp.read_devtools_endpoint(tmp_dir, timeout=20.0)
    deadline = time.perf_counter() + 20.0
    while time.perf_counter() < deadline:
        try:
            pages = cdp.list_pages(tmp_dir)
            if any("browserbench.org" in (p.get("url") or "") for p in pages):
                break
        except Exception:  # noqa: BLE001
            pass
        time.sleep(0.25)
    return proc


def _shutdown(proc: subprocess.Popen[bytes], tmp_dir: Path) -> None:
    try:
        cdp.close_browser(tmp_dir, timeout=4.0)
    except Exception:  # noqa: BLE001
        pass
    try:
        proc.wait(timeout=4.0)
    except subprocess.TimeoutExpired:
        proc.terminate()
        try:
            proc.wait(timeout=3.0)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=2.0)
    shutil.rmtree(tmp_dir, ignore_errors=True)


def run_motionmark(binary: Path, *, timeout_s: float = 420.0) -> dict[str, Any]:
    tmp_dir = Path(tempfile.mkdtemp(prefix="moltskin-motionmark-"))
    proc = _launch_headed(binary, tmp_dir, MOTIONMARK_URL)
    try:
        t0 = time.perf_counter()
        while time.perf_counter() - t0 < timeout_s:
            try:
                ev = cdp.evaluate(
                    tmp_dir,
                    """(() => {
                        const resSec = document.querySelector("#results");
                        const scoreEl = document.querySelector("#results .score-container .score");
                        const scoreTxt = scoreEl ? scoreEl.textContent.trim() : "";
                        const visible = resSec && resSec.classList.contains("selected");
                        if (!visible || !scoreTxt) {
                            if (window.benchmarkController && window.Suites && !window.__mmStarted) {
                                window.__mmStarted = true;
                                window.benchmarkController.startBenchmark();
                            }
                            return { done: false };
                        }
                        const suites = {};
                        const headerRows = Array.from(document.querySelectorAll("#results-header tr"));
                        const dataRows = Array.from(document.querySelectorAll("#results-data tr"));
                        for (let i = 0; i < Math.min(headerRows.length, dataRows.length); i++) {
                            const name = headerRows[i].textContent.trim();
                            const val = dataRows[i].textContent.trim();
                            if (name && val) suites[name] = val;
                        }
                        return {
                            done: true,
                            score_text: scoreTxt,
                            score: parseFloat(scoreTxt.replace(/[^0-9.]/g, "")),
                            webdriver: navigator.webdriver,
                            suites,
                        };
                    })()""",
                    isolated=False,
                )
                payload = ev.get("result") or {}
                if payload.get("done") and payload.get("score"):
                    payload["elapsed_s"] = round(time.perf_counter() - t0, 1)
                    return payload
            except Exception:  # noqa: BLE001
                pass
            time.sleep(2.0)
        raise TimeoutError(f"MotionMark 1.3.1 did not finish within {timeout_s}s")
    finally:
        _shutdown(proc, tmp_dir)


def run_jetstream(binary: Path, *, timeout_s: float = 420.0) -> dict[str, Any]:
    tmp_dir = Path(tempfile.mkdtemp(prefix="moltskin-jetstream-"))
    proc = _launch_headed(binary, tmp_dir, JETSTREAM_URL)
    try:
        t0 = time.perf_counter()
        while time.perf_counter() - t0 < timeout_s:
            try:
                ev = cdp.evaluate(
                    tmp_dir,
                    """(() => {
                        const sumEl = document.querySelector("#result-summary .score");
                        const sumTxt = sumEl ? sumEl.textContent.trim() : "";
                        if (!sumTxt) {
                            const startLink = document.querySelector("#status a.button, #status button");
                            if (startLink && !window.__jsStarted && /start/i.test(startLink.textContent || "")) {
                                window.__jsStarted = true;
                                startLink.click();
                            }
                            const st = document.querySelector("#status-text");
                            return { done: false, status: st ? st.textContent.trim() : "" };
                        }
                        const num = parseFloat(sumTxt.replace(/[^0-9.]/g, ""));
                        if (!num) return { done: false };
                        const count = document.querySelectorAll("#results .benchmark.benchmark-done").length;
                        return {
                            done: true,
                            score_text: sumTxt,
                            score: num,
                            benchmarks_completed: count,
                            webdriver: navigator.webdriver,
                        };
                    })()""",
                    isolated=False,
                )
                payload = ev.get("result") or {}
                if payload.get("done") and payload.get("score"):
                    payload["elapsed_s"] = round(time.perf_counter() - t0, 1)
                    return payload
            except Exception:  # noqa: BLE001
                pass
            time.sleep(2.0)
        raise TimeoutError(f"JetStream 3.0 did not finish within {timeout_s}s")
    finally:
        _shutdown(proc, tmp_dir)


def render_markdown(host: dict[str, Any], mm: dict[str, Any] | None, js: dict[str, Any] | None) -> str:
    lines = [
        "# Moltskin Official BrowserBench Suite Report (MotionMark 1.3.1 & JetStream 3.0)",
        "",
        "> Official **BrowserBench** graphics (**MotionMark 1.3.1**) and JavaScript/WebAssembly (**JetStream 3.0**) benchmarks executed on real **Moltskin Patched Chromium** with all C++ anti-detect fingerprint flags enabled.",
        "",
        "## Test Environment",
        "",
        f"- **Timestamp (UTC)**: `{host['timestamp_utc']}`",
        f"- **Moltskin Commit**: `{host['git_commit']}`",
        f"- **Chromium Kernel**: `{host['chromium_version']}` (`{host['capabilities_count']}` native C++ capabilities)",
        f"- **Host**: `{host['os']}` (`{host['arch']}`), CPU `{host['cpu']}`, RAM `{host['ram_gb']} GB`",
        "- **Render Mode**: Headed GPU-accelerated window (`1280×900`, full C++ stealth flags ON)",
        "- **Reproduce**: `uv run python chromium/benchmark_browserbench.py`",
        "",
        "## Summary Scores (Higher is Better)",
        "",
        "| Official BrowserBench Suite | Score | `navigator.webdriver` | Wall Time | Notes |",
        "| :--- | ---: | :---: | ---: | :--- |",
    ]
    if mm:
        lines.append(
            f"| **MotionMark 1.3.1** (Canvas/SVG/CSS Graphics) | **{mm['score']:.2f}** (`{mm['score_text']}`) | `{mm.get('webdriver')}` | {mm['elapsed_s']}s | All 9 animation scenes with Patch `0003` Canvas noise ON |"
        )
    if js:
        lines.append(
            f"| **JetStream 3.0** (JS & WebAssembly) | **{js['score']:.2f}** | `{js.get('webdriver')}` | {js['elapsed_s']}s | {js.get('benchmarks_completed', 0)} JS/Wasm workloads |"
        )
    lines.append("")

    if mm and mm.get("suites"):
        lines.extend(
            [
                "## MotionMark 1.3.1 Per-Scene Breakdown",
                "",
                "| Graphics Scene | Score |",
                "| :--- | ---: |",
            ]
        )
        for k, v in mm["suites"].items():
            lines.append(f"| `{k}` | {v} |")
        lines.append("")

    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Run official MotionMark 1.3.1 & JetStream 3.0 on Moltskin Chromium.")
    parser.add_argument("--binary", default=None, help="Path to Moltskin Chromium binary")
    parser.add_argument("--only", choices=("all", "motionmark", "jetstream"), default="all")
    parser.add_argument("--md-out", type=Path, default=None)
    parser.add_argument("--json-out", type=Path, default=None)
    args = parser.parse_args()

    binary = _resolve_binary(args.binary)
    host = _host_info(binary)
    mm = None
    js = None

    if args.only in ("all", "motionmark"):
        print(f"Running MotionMark 1.3.1 on Chromium {host['chromium_version']}...", flush=True)
        mm = run_motionmark(binary)
        print(f"  -> MotionMark 1.3.1: {mm['score']} ({mm['elapsed_s']}s)", flush=True)

    if args.only in ("all", "jetstream"):
        print(f"Running JetStream 3.0 on Chromium {host['chromium_version']}...", flush=True)
        js = run_jetstream(binary)
        print(f"  -> JetStream 3.0: {js['score']} ({js['elapsed_s']}s)", flush=True)

    md = render_markdown(host, mm, js)
    print("\n" + md)
    if args.md_out:
        args.md_out.parent.mkdir(parents=True, exist_ok=True)
        args.md_out.write_text(md, encoding="utf-8")
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps({"host": host, "motionmark": mm, "jetstream": js}, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

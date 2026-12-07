"""Reproducible real-Chromium responsiveness & concurrency benchmark for Moltskin.

Measures end-to-end browser launch, navigation, zero-Runtime.enable isolated-world
CDP round-trip, DOM snapshot, click/fill actions, screenshot capture, C++
fingerprint patch micro-overhead, and 5-window concurrent ``cdp_async`` scaling
against a local loopback test server (zero internet jitter).

Usage:
    uv run python chromium/benchmark_responsiveness.py
    uv run python chromium/benchmark_responsiveness.py --concurrency 5 --md-out docs/browser-responsiveness-benchmark.md
"""

from __future__ import annotations

import argparse
import asyncio
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import platform
import shutil
import statistics
import subprocess
import sys
import tempfile
import threading
import time
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from chromium import native as chromium_native  # noqa: E402
from moltskin.services.core import cdp, cdp_async  # noqa: E402

TEST_PAGE_HTML = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>Moltskin Responsiveness Benchmark</title>
  <style>
    body { font-family: -apple-system, BlinkMacSystemFont, sans-serif; margin: 24px; color: #111; }
    .grid { display: grid; grid-template-columns: repeat(4, 1fr); gap: 8px; margin-top: 16px; }
    .card { border: 1px solid #d1d5db; border-radius: 6px; padding: 8px; }
    button { padding: 6px 10px; cursor: pointer; }
  </style>
</head>
<body>
  <h1 id="heading">Moltskin Benchmark Page</h1>
  <form id="benchForm" onsubmit="return false;">
    <input id="searchInput" type="text" placeholder="Search query" value="">
    <button id="submitBtn" type="button" onclick="window.__clicks = (window.__clicks || 0) + 1; document.getElementById('clickCount').textContent = String(window.__clicks);">Submit</button>
    <span id="clickCount">0</span>
  </form>
  <canvas id="benchCanvas" width="240" height="80"></canvas>
  <div class="grid" id="cardGrid"></div>
  <script>
    window.__clicks = 0;
    const grid = document.getElementById("cardGrid");
    const frag = document.createDocumentFragment();
    for (let i = 1; i <= 48; i++) {
      const div = document.createElement("div");
      div.className = "card";
      div.innerHTML = `<h3>Item #${i}</h3><p>Isolated profile benchmark row ${i} with sample text.</p><a href="#item-${i}">View #${i}</a> <button type="button" data-idx="${i}">Action ${i}</button>`;
      frag.appendChild(div);
    }
    grid.appendChild(frag);
    const ctx = document.getElementById("benchCanvas").getContext("2d");
    const grad = ctx.createLinearGradient(0, 0, 240, 80);
    grad.addColorStop(0, "#176251");
    grad.addColorStop(1, "#2563eb");
    ctx.fillStyle = grad;
    ctx.fillRect(0, 0, 240, 80);
    ctx.fillStyle = "#ffffff";
    ctx.font = "16px sans-serif";
    ctx.fillText("Moltskin 159", 18, 46);
  </script>
</body>
</html>
"""


class _BenchHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:  # noqa: N802
        body = TEST_PAGE_HTML.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        return


def _start_loopback_server() -> tuple[ThreadingHTTPServer, str]:
    srv = ThreadingHTTPServer(("127.0.0.1", 0), _BenchHandler)
    port = srv.server_address[1]
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    return srv, f"http://127.0.0.1:{port}/bench"


def _stats(samples_ms: list[float]) -> dict[str, float]:
    ordered = sorted(samples_ms)
    n = len(ordered)
    if n == 0:
        return {"count": 0, "min": 0.0, "p50": 0.0, "p95": 0.0, "max": 0.0, "mean": 0.0}
    p95_idx = min(n - 1, max(0, int(round(0.95 * (n - 1)))))
    return {
        "count": n,
        "min": round(ordered[0], 2),
        "p50": round(statistics.median(ordered), 2),
        "p95": round(ordered[p95_idx], 2),
        "max": round(ordered[-1], 2),
        "mean": round(statistics.fmean(ordered), 2),
    }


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


def _launch_profile(
    binary: Path,
    profile_dir: Path,
    *,
    headless: bool = True,
    with_patches: bool = True,
) -> tuple[subprocess.Popen[bytes], float]:
    args = [
        str(binary),
        f"--user-data-dir={profile_dir}",
        "--remote-debugging-port=0",
        "--remote-debugging-address=127.0.0.1",
        "--no-first-run",
        "--no-default-browser-check",
        "--disable-background-networking",
        "--disable-sync",
        "--disable-component-update",
        "--window-size=1280,800",
    ]
    if headless:
        args.append("--headless=new")
    if with_patches:
        args.extend(
            [
                "--moltskin-hide-webdriver",
                "--moltskin-canvas-noise=1234567",
                "--moltskin-client-rects-noise=1234567",
                "--moltskin-audio-noise=1234567",
                "--moltskin-port-scan-protection",
            ]
        )
    args.append("about:blank")

    t0 = time.perf_counter()
    proc = subprocess.Popen(
        args,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    cdp.read_devtools_endpoint(profile_dir, timeout=15.0)
    # Wait until at least one page target is ready
    deadline = time.perf_counter() + 10.0
    while time.perf_counter() < deadline:
        try:
            pages = cdp.list_pages(profile_dir)
            if pages:
                break
        except Exception:  # noqa: BLE001
            pass
        time.sleep(0.02)
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    return proc, elapsed_ms


def _terminate_profile(proc: subprocess.Popen[bytes], profile_dir: Path) -> float:
    t0 = time.perf_counter()
    try:
        cdp.close_browser(profile_dir, timeout=4.0)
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
    return (time.perf_counter() - t0) * 1000.0


def _rss_mb_for_user_data_dir(profile_dir: Path) -> float:
    """Sum RSS (MB) of all Chromium processes belonging to ``profile_dir`` on macOS/Linux."""
    if sys.platform == "win32":
        return 0.0
    try:
        out = subprocess.check_output(["ps", "-axo", "rss,command"], text=True, stderr=subprocess.DEVNULL)
    except Exception:  # noqa: BLE001
        return 0.0
    needle = str(profile_dir)
    total_kb = 0
    for line in out.splitlines()[1:]:
        if needle in line:
            parts = line.strip().split(None, 1)
            if parts and parts[0].isdigit():
                total_kb += int(parts[0])
    return round(total_kb / 1024.0, 1)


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
        "python": platform.python_version(),
        "chromium_version": version,
        "capabilities_count": len(caps),
        "git_commit": git_sha,
        "timestamp_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }


async def _run_concurrent_windows(
    binary: Path,
    url: str,
    concurrency: int,
    tmp_root: Path,
) -> dict[str, Any]:
    dirs = [tmp_root / f"conc-{i}" for i in range(concurrency)]
    for d in dirs:
        d.mkdir(parents=True, exist_ok=True)

    procs: list[tuple[subprocess.Popen[bytes], Path]] = []
    launch_t0 = time.perf_counter()
    try:
        # Spawn all processes concurrently
        for d in dirs:
            args = [
                str(binary),
                f"--user-data-dir={d}",
                "--remote-debugging-port=0",
                "--remote-debugging-address=127.0.0.1",
                "--headless=new",
                "--no-first-run",
                "--no-default-browser-check",
                "--disable-background-networking",
                "--disable-sync",
                "--window-size=1280,800",
                "--moltskin-hide-webdriver",
                "--moltskin-canvas-noise=998877",
                "about:blank",
            ]
            procs.append((subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL), d))

        await asyncio.gather(*(cdp_async.read_devtools_endpoint(d, timeout=20.0) for d in dirs))
        parallel_launch_ms = (time.perf_counter() - launch_t0) * 1000.0

        async def _worker(idx: int, d: Path) -> dict[str, float]:
            t_nav = time.perf_counter()
            await cdp_async.navigate(d, f"{url}?w={idx}", wait_until="load", timeout=15.0)
            nav_ms = (time.perf_counter() - t_nav) * 1000.0

            t_snap = time.perf_counter()
            snap = await cdp_async.snapshot(d, max_elements=60)
            snap_ms = (time.perf_counter() - t_snap) * 1000.0
            assert snap.get("title") == "Moltskin Responsiveness Benchmark"

            t_eval = time.perf_counter()
            val = await cdp_async.evaluate(
                d,
                "({wd: navigator.webdriver, cards: document.querySelectorAll('.card').length})",
                isolated=True,
            )
            eval_ms = (time.perf_counter() - t_eval) * 1000.0
            assert val["result"]["wd"] is False
            assert val["result"]["cards"] == 48

            t_shot = time.perf_counter()
            shot = await cdp_async.screenshot(d, image_format="jpeg")
            shot_ms = (time.perf_counter() - t_shot) * 1000.0
            assert len(shot["data_base64"]) > 1000

            return {
                "navigate_ms": nav_ms,
                "snapshot_ms": snap_ms,
                "evaluate_ms": eval_ms,
                "screenshot_ms": shot_ms,
                "rss_mb": _rss_mb_for_user_data_dir(d),
            }

        t_wave = time.perf_counter()
        worker_results = await asyncio.gather(*(_worker(i, d) for i, d in enumerate(dirs)))
        total_wave_ms = (time.perf_counter() - t_wave) * 1000.0

        return {
            "concurrency": concurrency,
            "parallel_launch_wall_ms": round(parallel_launch_ms, 2),
            "parallel_workflow_wall_ms": round(total_wave_ms, 2),
            "navigate_ms": _stats([r["navigate_ms"] for r in worker_results]),
            "snapshot_ms": _stats([r["snapshot_ms"] for r in worker_results]),
            "evaluate_ms": _stats([r["evaluate_ms"] for r in worker_results]),
            "screenshot_ms": _stats([r["screenshot_ms"] for r in worker_results]),
            "per_window_rss_mb": _stats([r["rss_mb"] for r in worker_results]),
            "total_rss_mb": round(sum(r["rss_mb"] for r in worker_results), 1),
        }
    finally:
        for proc, d in procs:
            _terminate_profile(proc, d)


def run_benchmark(
    *,
    binary: Path,
    launch_runs: int = 5,
    op_iterations: int = 15,
    concurrency: int = 5,
) -> dict[str, Any]:
    srv, url = _start_loopback_server()
    tmp_root = Path(tempfile.mkdtemp(prefix="moltskin-bench-"))
    try:
        host = _host_info(binary)

        # 1. Cold launch & clean shutdown latency
        launch_ms: list[float] = []
        shutdown_ms: list[float] = []
        for i in range(launch_runs):
            pdir = tmp_root / f"launch-{i}"
            pdir.mkdir(parents=True, exist_ok=True)
            proc, l_ms = _launch_profile(binary, pdir, headless=True, with_patches=True)
            launch_ms.append(l_ms)
            s_ms = _terminate_profile(proc, pdir)
            shutdown_ms.append(s_ms)

        # 2. Single-window interactive CDP operations (warm browser)
        main_dir = tmp_root / "single-main"
        main_dir.mkdir(parents=True, exist_ok=True)
        proc, _ = _launch_profile(binary, main_dir, headless=True, with_patches=True)
        try:
            nav_ms: list[float] = []
            eval_ms: list[float] = []
            snap_ms: list[float] = []
            click_fast_ms: list[float] = []
            click_human_ms: list[float] = []
            fill_fast_ms: list[float] = []
            fill_human_ms: list[float] = []
            shot_jpeg_ms: list[float] = []
            shot_png_ms: list[float] = []

            # Warmup navigation
            cdp.navigate(main_dir, f"{url}?warm=1", wait_until="load", timeout=15.0)

            for i in range(op_iterations):
                t0 = time.perf_counter()
                cdp.navigate(main_dir, f"{url}?iter={i}", wait_until="load", timeout=15.0)
                nav_ms.append((time.perf_counter() - t0) * 1000.0)

            for _ in range(op_iterations * 2):
                t0 = time.perf_counter()
                res = cdp.evaluate(main_dir, "({title: document.title, webdriver: navigator.webdriver})", isolated=True)
                eval_ms.append((time.perf_counter() - t0) * 1000.0)
                assert res["result"]["webdriver"] is False

            for _ in range(op_iterations):
                t0 = time.perf_counter()
                snap = cdp.snapshot(main_dir, max_elements=60)
                snap_ms.append((time.perf_counter() - t0) * 1000.0)
                assert len(snap.get("elements", [])) >= 40

            for _ in range(min(10, op_iterations)):
                t0 = time.perf_counter()
                cdp.click(main_dir, selector="#submitBtn", humanize_input=False)
                click_fast_ms.append((time.perf_counter() - t0) * 1000.0)

            for _ in range(min(5, op_iterations)):
                t0 = time.perf_counter()
                cdp.click(main_dir, selector="#submitBtn", humanize_input=True, speed=1.0)
                click_human_ms.append((time.perf_counter() - t0) * 1000.0)

            for i in range(min(8, op_iterations)):
                t0 = time.perf_counter()
                cdp.fill(main_dir, selector="#searchInput", value=f"moltskin-{i}", humanize_input=False)
                fill_fast_ms.append((time.perf_counter() - t0) * 1000.0)

            for i in range(min(4, op_iterations)):
                t0 = time.perf_counter()
                cdp.fill(main_dir, selector="#searchInput", value=f"agent-{i}", humanize_input=True, speed=1.0)
                fill_human_ms.append((time.perf_counter() - t0) * 1000.0)

            for _ in range(min(10, op_iterations)):
                t0 = time.perf_counter()
                cdp.screenshot(main_dir, image_format="jpeg")
                shot_jpeg_ms.append((time.perf_counter() - t0) * 1000.0)

            for _ in range(min(6, op_iterations)):
                t0 = time.perf_counter()
                cdp.screenshot(main_dir, image_format="png")
                shot_png_ms.append((time.perf_counter() - t0) * 1000.0)

            # 3. C++ fingerprint patch micro-overhead inside page
            micro = cdp.evaluate(
                main_dir,
                """(() => {
                    const canvas = document.getElementById("benchCanvas");
                    const t0 = performance.now();
                    for (let i = 0; i < 50; i++) canvas.toDataURL("image/png");
                    const canvasMs = (performance.now() - t0) / 50;

                    const cards = Array.from(document.querySelectorAll(".card"));
                    const t1 = performance.now();
                    for (let i = 0; i < 200; i++) {
                        for (const c of cards) c.getBoundingClientRect();
                    }
                    const rectsMs = (performance.now() - t1) / 200;
                    return {
                        canvas_to_data_url_ms: Number(canvasMs.toFixed(3)),
                        rects_48_elements_ms: Number(rectsMs.toFixed(3)),
                    };
                })()""",
            )["result"]

            single_rss_mb = _rss_mb_for_user_data_dir(main_dir)
        finally:
            _terminate_profile(proc, main_dir)

        # 4. Concurrent multi-window async CDP scaling
        concurrent = asyncio.run(_run_concurrent_windows(binary, url, concurrency, tmp_root))

        return {
            "host": host,
            "single_window": {
                "cold_launch_ms": _stats(launch_ms),
                "clean_shutdown_ms": _stats(shutdown_ms),
                "navigate_load_ms": _stats(nav_ms),
                "isolated_eval_ms": _stats(eval_ms),
                "dom_snapshot_ms": _stats(snap_ms),
                "click_instant_ms": _stats(click_fast_ms),
                "click_humanized_ms": _stats(click_human_ms),
                "fill_instant_ms": _stats(fill_fast_ms),
                "fill_humanized_ms": _stats(fill_human_ms),
                "screenshot_jpeg_ms": _stats(shot_jpeg_ms),
                "screenshot_png_ms": _stats(shot_png_ms),
                "rss_mb": single_rss_mb,
                "patch_micro_overhead": micro,
            },
            "concurrent_async": concurrent,
        }
    finally:
        srv.shutdown()
        shutil.rmtree(tmp_root, ignore_errors=True)


def render_markdown(report: dict[str, Any]) -> str:
    h = report["host"]
    s = report["single_window"]
    c = report["concurrent_async"]
    micro = s["patch_micro_overhead"]

    def _row(label: str, st: dict[str, float], note: str = "") -> str:
        return (
            f"| {label} | {st['count']} | **{st['p50']:.1f} ms** | {st['p95']:.1f} ms "
            f"| {st['min']:.1f} ms | {st['max']:.1f} ms | {note} |"
        )

    lines = [
        "# Moltskin Browser Responsiveness Benchmark",
        "",
        "> Reproducible local loopback benchmark measuring real **Moltskin Patched Chromium** launch speed, zero-`Runtime.enable` stealth CDP latency, DOM snapshot, humanized vs. instant interaction, C++ fingerprint patch overhead, and concurrent multi-window `cdp_async` scaling.",
        "",
        "## Test Environment",
        "",
        f"- **Timestamp (UTC)**: `{h['timestamp_utc']}`",
        f"- **Moltskin Commit**: `{h['git_commit']}`",
        f"- **Chromium Kernel**: `{h['chromium_version']}` (`{h['capabilities_count']}` native C++ capabilities probed)",
        f"- **Host**: `{h['os']}` (`{h['arch']}`), CPU `{h['cpu']}`, RAM `{h['ram_gb']} GB`, Python `{h['python']}`",
        "- **Test Page**: Local `127.0.0.1` loopback HTML page (48 interactive cards, form inputs, 240×80 Canvas 2D gradient; zero external network jitter)",
        "- **Reproduce**: `uv run python chromium/benchmark_responsiveness.py`",
        "",
        "## 1. Single-Window Responsiveness (`cdp.py` over loopback)",
        "",
        "| Operation | Runs | p50 | p95 | Min | Max | Notes |",
        "| :--- | ---: | ---: | ---: | ---: | ---: | :--- |",
        _row("Cold Launch → DevTools Ready", s["cold_launch_ms"], "Isolated `user_data_dir` + 5 C++ fingerprint flags"),
        _row("Page Navigation (`load`)", s["navigate_load_ms"], "48 interactive cards + Canvas 2D"),
        _row("Stealth `evaluate()` (Isolated World)", s["isolated_eval_ms"], "Zero `Runtime.enable`, verifies `webdriver === false`"),
        _row("Full DOM `snapshot()`", s["dom_snapshot_ms"], "Extracts 60 interactive refs + visible text"),
        _row("`click()` (Instant)", s["click_instant_ms"], "Trusted browser Input event, `humanize_input=False`"),
        _row("`click()` (Humanized Bezier)", s["click_humanized_ms"], "Natural Bezier trajectory + Gaussian hitbox"),
        _row("`fill()` (Instant, 10 chars)", s["fill_instant_ms"], "Trusted focus + key input, `humanize_input=False`"),
        _row("`fill()` (Humanized Bigram, 7 chars)", s["fill_humanized_ms"], "Natural per-keystroke cadence"),
        _row("Viewport Screenshot (JPEG q75)", s["screenshot_jpeg_ms"], "1280×800 live preview format"),
        _row("Viewport Screenshot (PNG)", s["screenshot_png_ms"], "1280×800 lossless"),
        _row("Clean Shutdown", s["clean_shutdown_ms"], "Graceful `Browser.close` + process exit"),
        "",
        f"- **Single-Window Summed RSS** (browser + GPU + renderer + utility; includes shared `Chromium Framework` pages counted per subprocess): **{s['rss_mb']} MB**",
        "",
        "## 2. C++ Fingerprint Patch Micro-Overhead",
        "",
        "| In-Page API (with Moltskin C++ Patches Enabled) | Average Time | Notes |",
        "| :--- | ---: | :--- |",
        f"| `HTMLCanvasElement.toDataURL('image/png')` (240×80, Patch `0003`) | **{micro['canvas_to_data_url_ms']:.3f} ms** | Includes edge-aware `±1` deterministic pixel noise |",
        f"| `Element.getBoundingClientRect()` × 48 elements (Patch `0003`) | **{micro['rects_48_elements_ms']:.3f} ms** | Includes deterministic `float32` fractional noise |",
        "",
        f"## 3. Concurrent Multi-Window Scaling (`cdp_async.py`, {c['concurrency']} Isolated Windows)",
        "",
        f"Launched **{c['concurrency']} independent Chromium profiles** simultaneously and ran `navigate` → `snapshot` → `evaluate` → `screenshot` in parallel via `asyncio.gather()`:",
        "",
        f"- **Parallel Cold Launch ({c['concurrency']} windows wall-clock)**: **{c['parallel_launch_wall_ms']:.1f} ms**",
        f"- **Parallel Full 4-Step Workflow ({c['concurrency']} windows wall-clock)**: **{c['parallel_workflow_wall_ms']:.1f} ms**",
        f"- **Memory Footprint**: p50 **{c['per_window_rss_mb']['p50']:.1f} MB / window** (Total across {c['concurrency']} windows: **{c['total_rss_mb']:.1f} MB**)",
        "",
        "| Concurrent Step (`cdp_async`) | Windows | p50 | p95 | Min | Max |",
        "| :--- | ---: | ---: | ---: | ---: | ---: |",
        f"| `navigate()` | {c['navigate_ms']['count']} | **{c['navigate_ms']['p50']:.1f} ms** | {c['navigate_ms']['p95']:.1f} ms | {c['navigate_ms']['min']:.1f} ms | {c['navigate_ms']['max']:.1f} ms |",
        f"| `snapshot()` | {c['snapshot_ms']['count']} | **{c['snapshot_ms']['p50']:.1f} ms** | {c['snapshot_ms']['p95']:.1f} ms | {c['snapshot_ms']['min']:.1f} ms | {c['snapshot_ms']['max']:.1f} ms |",
        f"| `evaluate()` | {c['evaluate_ms']['count']} | **{c['evaluate_ms']['p50']:.1f} ms** | {c['evaluate_ms']['p95']:.1f} ms | {c['evaluate_ms']['min']:.1f} ms | {c['evaluate_ms']['max']:.1f} ms |",
        f"| `screenshot()` (JPEG) | {c['screenshot_ms']['count']} | **{c['screenshot_ms']['p50']:.1f} ms** | {c['screenshot_ms']['p95']:.1f} ms | {c['screenshot_ms']['min']:.1f} ms | {c['screenshot_ms']['max']:.1f} ms |",
        "",
    ]
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Benchmark Moltskin Chromium responsiveness & concurrency.")
    parser.add_argument("--binary", default=None, help="Path to Moltskin Chromium binary (auto-detected if omitted)")
    parser.add_argument("--launch-runs", type=int, default=5, help="Cold launch iterations (default: 5)")
    parser.add_argument("--iterations", type=int, default=15, help="Per-operation iterations (default: 15)")
    parser.add_argument("--concurrency", type=int, default=5, help="Concurrent async windows (default: 5)")
    parser.add_argument("--json-out", type=Path, default=None, help="Optional JSON report output path")
    parser.add_argument("--md-out", type=Path, default=None, help="Optional Markdown report output path")
    args = parser.parse_args()

    binary = _resolve_binary(args.binary)
    report = run_benchmark(
        binary=binary,
        launch_runs=max(1, args.launch_runs),
        op_iterations=max(1, args.iterations),
        concurrency=max(1, args.concurrency),
    )
    md = render_markdown(report)
    print(md)
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    if args.md_out:
        args.md_out.parent.mkdir(parents=True, exist_ok=True)
        args.md_out.write_text(md, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

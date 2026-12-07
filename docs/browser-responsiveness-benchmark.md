# Moltskin Browser Responsiveness Benchmark

> Reproducible local loopback benchmark measuring real **Moltskin Patched Chromium** launch speed, zero-`Runtime.enable` stealth CDP latency, DOM snapshot, humanized vs. instant interaction, C++ fingerprint patch overhead, and concurrent multi-window `cdp_async` scaling.

## Test Environment

- **Timestamp (UTC)**: `2026-12-07T13:46:50Z`
- **Moltskin Commit**: `c28a28d`
- **Chromium Kernel**: `159.0.8154.59` (`31` native C++ capabilities probed)
- **Host**: `Darwin 27.2.0` (`arm64`), CPU `Apple M5 Max`, RAM `64.0 GB`, Python `3.12.16`
- **Test Page**: Local `127.0.0.1` loopback HTML page (48 interactive cards, form inputs, 240×80 Canvas 2D gradient; zero external network jitter)
- **Reproduce**: `uv run python chromium/benchmark_responsiveness.py`

## 1. Single-Window Responsiveness (`cdp.py` over loopback)

| Operation | Runs | p50 | p95 | Min | Max | Notes |
| :--- | ---: | ---: | ---: | ---: | ---: | :--- |
| Cold Launch → DevTools Ready | 5 | **324.7 ms** | 425.7 ms | 311.6 ms | 425.7 ms | Isolated `user_data_dir` + 5 C++ fingerprint flags |
| Page Navigation (`load`) | 15 | **13.7 ms** | 16.0 ms | 11.6 ms | 294.8 ms | 48 interactive cards + Canvas 2D |
| Stealth `evaluate()` (Isolated World) | 30 | **1.0 ms** | 1.4 ms | 0.8 ms | 1.4 ms | Zero `Runtime.enable`, verifies `webdriver === false` |
| Full DOM `snapshot()` | 15 | **2.6 ms** | 3.7 ms | 2.3 ms | 5.8 ms | Extracts 60 interactive refs + visible text |
| `click()` (Instant) | 10 | **16.4 ms** | 17.4 ms | 9.6 ms | 17.4 ms | Trusted browser Input event, `humanize_input=False` |
| `click()` (Humanized Bezier) | 5 | **202.4 ms** | 218.0 ms | 174.4 ms | 218.0 ms | Natural Bezier trajectory + Gaussian hitbox |
| `fill()` (Instant, 10 chars) | 8 | **16.4 ms** | 18.4 ms | 14.2 ms | 18.4 ms | Trusted focus + key input, `humanize_input=False` |
| `fill()` (Humanized Bigram, 7 chars) | 4 | **1121.6 ms** | 1142.0 ms | 1102.6 ms | 1142.0 ms | Natural per-keystroke cadence |
| Viewport Screenshot (JPEG q75) | 10 | **50.5 ms** | 66.7 ms | 49.3 ms | 66.7 ms | 1280×800 live preview format |
| Viewport Screenshot (PNG) | 6 | **66.7 ms** | 67.4 ms | 61.3 ms | 67.4 ms | 1280×800 lossless |
| Clean Shutdown | 5 | **127.9 ms** | 390.8 ms | 126.4 ms | 390.8 ms | Graceful `Browser.close` + process exit |

- **Single-Window Summed RSS** (browser + GPU + renderer + utility; includes shared `Chromium Framework` pages counted per subprocess): **1391.8 MB**

## 2. C++ Fingerprint Patch Micro-Overhead

| In-Page API (with Moltskin C++ Patches Enabled) | Average Time | Notes |
| :--- | ---: | :--- |
| `HTMLCanvasElement.toDataURL('image/png')` (240×80, Patch `0003`) | **1.180 ms** | Includes edge-aware `±1` deterministic pixel noise |
| `Element.getBoundingClientRect()` × 48 elements (Patch `0003`) | **0.050 ms** | Includes deterministic `float32` fractional noise |

## 3. Concurrent Multi-Window Scaling (`cdp_async.py`, 5 Isolated Windows)

Launched **5 independent Chromium profiles** simultaneously and ran `navigate` → `snapshot` → `evaluate` → `screenshot` in parallel via `asyncio.gather()`:

- **Parallel Cold Launch (5 windows wall-clock)**: **373.8 ms**
- **Parallel Full 4-Step Workflow (5 windows wall-clock)**: **1690.2 ms**
- **Memory Footprint**: p50 **1164.9 MB / window** (Total across 5 windows: **5853.8 MB**)

| Concurrent Step (`cdp_async`) | Windows | p50 | p95 | Min | Max |
| :--- | ---: | ---: | ---: | ---: | ---: |
| `navigate()` | 5 | **1315.1 ms** | 1340.7 ms | 860.5 ms | 1340.7 ms |
| `snapshot()` | 5 | **11.1 ms** | 481.6 ms | 8.9 ms | 481.6 ms |
| `evaluate()` | 5 | **5.1 ms** | 12.8 ms | 3.5 ms | 12.8 ms |
| `screenshot()` (JPEG) | 5 | **197.4 ms** | 286.0 ms | 84.4 ms | 286.0 ms |

# Moltskin Benchmark Suite

Every benchmark below is **100% reproducible** on real **Moltskin Patched Chromium `159.0.8154.59`** (`31` probed C++ native capabilities) with all anti-detect fingerprint flags enabled (`--moltskin-hide-webdriver`, `--moltskin-canvas-noise`, `--moltskin-client-rects-noise`, `--moltskin-audio-noise`, `--moltskin-port-scan-protection`).

---

## Executive Summary (macOS arm64 · Apple M5 Max · Chromium `159.0.8154.59`)

| Category | Benchmark | Measured Result | Reproducible Command | Full Report |
| :--- | :--- | :--- | :--- | :--- |
| **Industry Web Responsiveness** | **BrowserBench Speedometer 3.1** (A/B) | **32.90** (`±1.7`) vs Baseline `32.60` (**+0.92%**, zero measurable overhead across 20 suites) | `uv run python chromium/benchmark_speedometer3.py` | [speedometer3-benchmark.md](speedometer3-benchmark.md) |
| **Industry Graphics / Canvas** | **BrowserBench MotionMark 1.3.1** | **6,081.51** (`@ 60fps`) across 9 Canvas/SVG/CSS scenes with Patch `0003` Canvas noise ON | `uv run python chromium/benchmark_browserbench.py --only motionmark` | [browserbench-suite-report.md](browserbench-suite-report.md) |
| **Industry JS & Wasm** | **BrowserBench JetStream 3.0** | **438.83** across 77 JS & WebAssembly workloads (`webdriver=False`) | `uv run python chromium/benchmark_browserbench.py --only jetstream` | [browserbench-suite-report.md](browserbench-suite-report.md) |
| **AI Browser Control** | **10-Task AI Control Suite** (BrowserGym / WebArena taxonomy) | **10 / 10 PASS (100.0%)** in `5.1s` (grounded snapshot, humanized `isTrusted` input, SPA `wait_for`, 3-page pagination, passive JSON interception, anti-bot gate, 5-window parallel dispatch) | `uv run python chromium/benchmark_ai_control.py` | [ai-browser-control-benchmark.md](ai-browser-control-benchmark.md) |
| **Browser Latency & Concurrency** | **Loopback CDP & Patch Overhead** | Cold launch **324.7 ms**, isolated `evaluate()` **1.0 ms**, DOM `snapshot()` **2.6 ms**, Canvas patch **1.18 ms**, 5-window parallel launch **373.8 ms** | `uv run python chromium/benchmark_responsiveness.py` | [browser-responsiveness-benchmark.md](browser-responsiveness-benchmark.md) |
| **Multi-Platform Site CLI** | **4-Tier Acquisition Speed** | Tier 1 Public API / Tier 2 Isolated-World Fetch / Tier 3 Passive Network JSON / Tier 4 DOM | See report | [platform-cli-benchmark.md](platform-cli-benchmark.md) |
| **Anti-Detect Stealth** | **BrowserScan & CreepJS** | BrowserScan **100%** (`Bot Detection: No`), CreepJS **0% headless / 0% stealth** | Manual real-site verification | [fingerprint-verification-report.md](fingerprint-verification-report.md) |

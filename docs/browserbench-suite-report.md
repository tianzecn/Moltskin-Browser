# Moltskin Official BrowserBench Suite Report (MotionMark 1.3.1 & JetStream 3.0)

> Official **BrowserBench** graphics (**MotionMark 1.3.1**) and JavaScript/WebAssembly (**JetStream 3.0**) benchmarks executed on real **Moltskin Patched Chromium** with all C++ anti-detect fingerprint flags enabled.

## Test Environment

- **Timestamp (UTC)**: `2026-12-07T14:05:06Z`
- **Moltskin Commit**: `611dae0`
- **Chromium Kernel**: `159.0.8154.59` (`31` native C++ capabilities)
- **Host**: `Darwin 27.2.0` (`arm64`), CPU `Apple M5 Max`, RAM `64.0 GB`
- **Render Mode**: Headed GPU-accelerated window (`1280×900`, full C++ stealth flags ON)
- **Reproduce**: `uv run python chromium/benchmark_browserbench.py`

## Summary Scores (Higher is Better)

| Official BrowserBench Suite | Score | `navigator.webdriver` | Wall Time | Notes |
| :--- | ---: | :---: | ---: | :--- |
| **MotionMark 1.3.1** (Canvas/SVG/CSS Graphics) | **6081.51** (`6081.50 @ 60fps`) | `False` | 324.5s | All 9 animation scenes with Patch `0003` Canvas noise ON |
| **JetStream 3.0** (JS & WebAssembly) | **438.83** | `False` | 59.7s | 77 JS/Wasm workloads |

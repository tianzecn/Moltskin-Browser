# Moltskin Speedometer 3.1 Benchmark Report

> Official **BrowserBench Speedometer 3.1** (`https://browserbench.org/Speedometer3.1/`) — the industry-standard cross-browser web application responsiveness benchmark jointly maintained by Apple (WebKit), Google (Chrome), and Mozilla (Firefox).

## Test Environment

- **Timestamp (UTC)**: `2026-12-07T13:53:28Z`
- **Moltskin Commit**: `eacfa0e`
- **Chromium Kernel**: `159.0.8154.59` (`31` native C++ capabilities)
- **Host**: `Darwin 27.2.0` (`arm64`), CPU `Apple M5 Max`, RAM `64.0 GB`
- **Render Mode**: Headed (Real GPU-accelerated window) (`1280×900`)
- **Reproduce**: `uv run python chromium/benchmark_speedometer3.py`

## A/B Comparison: Baseline vs. Moltskin Full C++ Stealth

| Configuration | Speedometer 3.1 Score (higher is better) | Confidence | `navigator.webdriver` | Wall Time | Delta vs. Baseline |
| :--- | ---: | :--- | :---: | ---: | ---: |
| **Baseline** (Chromium `159.0.8154.59`, stealth flags OFF) | **32.60** | ± 1.9 | `True` | 34.7s | — |
| **Moltskin Full Stealth** (All C++ fingerprint flags ON) | **32.90** | ± 1.7 | `False` | 36.2s | **+0.92%** |

### Key Takeaway

- Moltskin's C++ fingerprint patches (`0001`–`0010`: Canvas noise, ClientRects noise, WebAudio noise, WebDriver suppression, loopback port-scan protection) preserve **32.90** on Speedometer 3.1 (**+0.92%** vs. unflagged Chromium `159.0.8154.59` — within normal run-to-run variance).

## Per-Suite Breakdown (ms, lower is better)

| Speedometer 3.1 Suite | Baseline (ms) | Moltskin Stealth (ms) | Delta |
| :--- | ---: | ---: | ---: |
| `Charts-chartjs` | 25.99 | 25.94 | -0.2% |
| `Charts-observable-plot` | 44.39 | 42.05 | -5.3% |
| `Editor-CodeMirror` | 19.52 | 19.15 | -1.9% |
| `Editor-TipTap` | 61.02 | 59.32 | -2.8% |
| `NewsSite-Next` | 69.68 | 64.99 | -6.7% |
| `NewsSite-Nuxt` | 54.55 | 52.67 | -3.4% |
| `Perf-Dashboard` | 32.74 | 32.24 | -1.5% |
| `React-Stockcharts-SVG` | 50.68 | 49.71 | -1.9% |
| `TodoMVC-Angular-Complex-DOM` | 24.29 | 24.12 | -0.7% |
| `TodoMVC-Backbone` | 19.53 | 19.11 | -2.2% |
| `TodoMVC-JavaScript-ES5` | 36.76 | 36.68 | -0.2% |
| `TodoMVC-JavaScript-ES6-Webpack-Complex-DOM` | 37.97 | 36.52 | -3.8% |
| `TodoMVC-Lit-Complex-DOM` | 18.16 | 18.06 | -0.6% |
| `TodoMVC-Preact-Complex-DOM` | 14.84 | 15.55 | +4.8% |
| `TodoMVC-React-Complex-DOM` | 24.03 | 24.73 | +2.9% |
| `TodoMVC-React-Redux` | 25.94 | 25.47 | -1.8% |
| `TodoMVC-Svelte-Complex-DOM` | 13.49 | 13.27 | -1.6% |
| `TodoMVC-Vue` | 22.17 | 22.17 | +0.0% |
| `TodoMVC-WebComponents` | 21.14 | 21.33 | +0.9% |
| `TodoMVC-jQuery` | 111.24 | 114.30 | +2.8% |

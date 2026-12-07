# Moltskin AI Browser Control Benchmark Report

> Deterministic **10-task AI Browser Control Evaluation** (modeled on BrowserGym / WebArena / Mind2Web interaction primitives) measuring task success rate, action latency, anti-bot stealth survival (`isTrusted` + zero `Runtime.enable`), LLM context token compression, and 5-window parallel async agent dispatch.

## Test Environment

- **Timestamp (UTC)**: `2026-12-07T14:00:53Z`
- **Moltskin Commit**: `611dae0`
- **Chromium Kernel**: `159.0.8154.59` (`31` native C++ capabilities)
- **Host**: `Darwin 27.2.0` (`arm64`), CPU `Apple M5 Max`, RAM `64.0 GB`
- **Reproduce**: `uv run python chromium/benchmark_ai_control.py`

## Overall Result: **10/10 Passed (100.0%)** · Total `5106.1 ms`

| ID | AI Browser Control Task | Result | Latency | Evidence / Metric |
| :--- | :--- | :---: | ---: | :--- |
| `T01` | Grounded Snapshot & Navigation | **PASS** | 393.5 ms | Located ref among 45 interactive elements |
| `T02` | Multi-Field Form Fill (Instant) | **PASS** | 62.4 ms | CONFIRMED:Alice Chen|alice@example.com|SAVE20 |
| `T03` | Humanized Form Fill (Bezier + Bigram) | **PASS** | 896.2 ms | isTrusted=True on 3 keystrokes & 1 clicks |
| `T04` | Async SPA Wait & Extraction | **PASS** | 438.4 ms | Extracted async token `BATCH-MOLTSKIN-9042` |
| `T05` | Modal & Keyboard Control (`Escape`) | **PASS** | 34.9 ms | Opened dialog and dismissed via trusted Escape key |
| `T06` | 3-Page Table Pagination (30 rows) | **PASS** | 82.4 ms | Aggregated 30/30 unique rows across 3 pages |
| `T07` | Passive Network JSON Interception | **PASS** | 529.6 ms | Captured 1 JSON response without page JS hooks |
| `T08` | Anti-Bot Stealth Gate Survival | **PASS** | 1120.7 ms | 5/5 anti-bot checks passed (`webdriver=false`, `isTrusted=true`, 0 `cdc_` globals) |
| `T09` | LLM Context Token Compression | **PASS** | 22.2 ms | Raw DOM `14,779 B` → Compact snapshot `12,516 B` (**15.3% reduction**) |
| `T10` | 5-Window Parallel Agent Dispatch | **PASS** | 1525.8 ms | 5/5 independent checkout flows passed concurrently |

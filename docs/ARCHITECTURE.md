# Moltskin Architecture & Module Boundaries

Moltskin is organized into **three explicit layers** so external contributors can work on the **fingerprint browser core** without wading through optional vertical workspaces, and vertical features can evolve independently without destabilizing the browser kernel.

```
┌─────────────────────────────────────────────────────────────────────────┐
│  Layer 3 — Optional Vertical Workspaces (Pluggable Domain Modules)      │
│  social_ops.py · ecommerce_ops.py · scraper_ops.py · ai_web_ops.py      │
│  web/partials/pages/{social,ecommerce,scraper-*,ai-web}.html            │
├─────────────────────────────────────────────────────────────────────────┤
│  Layer 2 — Automation, CLI & AI Agent Runtime                           │
│  mcp_server.py · browser_cli.py · site_cli.py · data_export.py          │
│  agent.py + agent_providers.py · agent_memory.py · agent_tools_schema.py│
│  agent_usage.py · web/partials/agent-dock.html                          │
├─────────────────────────────────────────────────────────────────────────┤
│  Layer 1 — Core Fingerprint Browser Engine (The Foundation)             │
│  chromium/ (10 orthogonal C++ patches, 159 / 158 / 156 ES kernels)      │
│  platforms/ (macOS · Windows · Linux native adapters)                   │
│  moltskin/services/core/:                                               │
│    db.py · launcher.py · kernel_manager.py · window_manager.py          │
│    cdp_common.py ← cdp.py (sync) & cdp_async.py (asyncio)               │
│    proxy_checker.py · vault.py · memory_governor.py · web_templates.py  │
│  web/index.html (74-line shell) + web/partials/ + web/i18n.js (13 KB)   │
└─────────────────────────────────────────────────────────────────────────┘
```

---

## 1. Layer 1: Core Fingerprint Browser Engine

If you only want to contribute to **Chromium C++ fingerprint patches, proxy routing, kernel management, or stealth CDP**, you only need to touch Layer 1:

- **`chromium/`**: 10 orthogonal C++ subsystem patches (`0001`–`0010`), upstream version pin (`upstream.json`), multi-kernel catalog (`kernels_catalog.json`), and OS packagers (`build_windows.py`, `windows_bundle.py`, `build_linux.py`, `macos_bundle.py`).
- **`platforms/`**: OS-specific process management, screen/GPU detection, and Chromium binary discovery (`darwin.py`, `windows.py`, `linux.py`).
- **`moltskin/services/core/cdp_common.py`**: Shared loopback CDP protocol constants, isolated-world DOM snapshot JS, selector locators, and key/button tables.
  - **`cdp_async.py`**: Non-blocking `asyncio` CDP transport used by FastAPI `async def` routes (`routers/page_control.py`) for 20–60+ concurrent windows.
  - **`cdp.py`**: Synchronous CDP transport used by CLI, background workers, and pytest suites. *Roadmap*: gradually migrate remaining sync callers to `cdp_async` behind a thin `asyncio.run()` adapter so a single transport implementation is maintained.
- **`moltskin/services/core/web_templates.py`**: Zero-build HTML partial assembler (`<!-- @include partials/... -->`) so `web/index.html` stays a ~74-line readable shell without introducing Node/Webpack/Vite build complexity.

## 2. Layer 2: Automation, CLI & AI Agent Runtime

- **External Agent Integration**: `moltskin/browser_cli.py`, `moltskin/site_cli.py`, and `moltskin/services/core/mcp_server.py` expose the core browser engine to Claude Code, Codex, Antigravity, Cursor, and any MCP client.
- **Built-in Side Agent (modularized)**:
  - `agent_providers.py`: LLM provider catalog, encrypted API key vault, model discovery, voice transcription.
  - `agent_memory.py`: Per-window memory & persisted conversation thread CRUD.
  - `agent_tools_schema.py`: Declarative function-calling tool schemas & read-only tool allowlist.
  - `agent_tools.py`: Tool execution dispatch, confirmation gates, draft overrides, and scrape window helpers.
  - `agent_usage.py`: SQLite token usage metering and daily summaries.
  - `agent.py`: Streaming orchestrator & scoped context assembly (~92 KB, down from 242 KB).

## 3. Layer 3: Optional Vertical Workspaces

Vertical workflows (`social_ops.py`, `ecommerce_ops.py`, `scraper_ops.py`, `ai_web_ops.py`) are isolated behind dedicated FastAPI routers (`moltskin/services/routers/`) and dedicated HTML partials (`web/partials/pages/`). They depend strictly downward on Layer 1 & Layer 2 and never modify Chromium kernel flags or core profile isolation invariants.

## 4. Frontend Modular Structure (Zero-Build)

| File / Directory | Role |
| :--- | :--- |
| `web/index.html` | ~74-line entry shell composing domain partials via `@include` |
| `web/partials/svg-sprites.html` | Inline SVG icon symbol sheet |
| `web/partials/sidebar.html` | Left workspace switcher & unified bottom navigation |
| `web/partials/pages/*.html` | Per-domain page markup (`core`, `settings`, `social`, `ecommerce`, `scraper-*`, `ai-web`, `memory-pool`) |
| `web/partials/modals-*.html` | Core and workspace modal dialogs |
| `web/i18n.js` | ~13 KB core 20-language + RTL/LTR engine (loads `/i18n/<lang>.json` on demand) |
| `web/js/i18n-patterns.js` | Dynamic regex translation rules |
| `web/js/appearance-usage.js` | Theme/accent/font controller & SVG usage charts |
| `web/js/workspaces.js` | Workspace switcher, smart memory pool & social calendar/radar/warmup (~66 KB, down from 252 KB) |
| `web/js/ws-scraper.js` | Scraper Hub & 14-Platform CLI Acquisition Marketplace |
| `web/js/ws-ecommerce.js` | Cross-Border E-Commerce Workbench |
| `web/js/ws-ai-web.js` | AI Web Studio & role window pages (`采集窗口` / `社媒账号窗口`) |
| `web/js/*.js` | Core domain controllers (`core`, `profiles`, `proxies`, `settings`, `social-suite`, `agent`, `live-view`) |

<div align="center">

<picture>
  <img src="docs/logo-wordmark.svg" width="290" alt="Moltskin">
</picture>

### Open-Source Anti-Detect Fingerprint Browser for Multi-Account & AI Agents

<p>
  <a href="https://github.com/tianzecn/Moltskin-Browser/releases/tag/v0.13.1-beta"><img src="https://img.shields.io/badge/Release-v0.13.1--beta-2563eb?style=flat-square" alt="Release v0.13.1-beta"></a>
  <img src="https://img.shields.io/badge/Chromium-159.0.8154.59_(10_Orthogonal_C%2B%2B_Patches)-0f172a?style=flat-square" alt="Chromium 159.0.8154.59">
  <img src="https://img.shields.io/badge/OS-macOS_arm64_%7C_Windows_x64_%7C_Linux_x86__64-475569?style=flat-square" alt="OS">
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-16a34a?style=flat-square" alt="MIT License"></a>
</p>

<p>
  <strong>English</strong> · <a href="docs/i18n/README.zh-CN.md">简体中文</a>
</p>

<details>
<summary>More README languages (18)</summary>
<p dir="ltr">
  <a href="docs/i18n/README.zh-TW.md">繁體中文</a> ·
  <a href="docs/i18n/README.ja.md">日本語</a> ·
  <a href="docs/i18n/README.ko.md">한국어</a> ·
  <a href="docs/i18n/README.ru.md">Русский</a> ·
  <a href="docs/i18n/README.uk.md">Українська</a> ·
  <a href="docs/i18n/README.pt.md">Português</a> ·
  <a href="docs/i18n/README.vi.md">Tiếng Việt</a> ·
  <a href="docs/i18n/README.th.md">ไทย</a> ·
  <a href="docs/i18n/README.hi.md">हिन्दी</a> ·
  <a href="docs/i18n/README.de.md">Deutsch</a> ·
  <a href="docs/i18n/README.es.md">Español</a> ·
  <a href="docs/i18n/README.fr.md">Français</a> ·
  <a href="docs/i18n/README.it.md">Italiano</a> ·
  <a href="docs/i18n/README.pl.md">Polski</a> ·
  <a href="docs/i18n/README.tr.md">Türkçe</a> ·
  <a href="docs/i18n/README.id.md">Bahasa Indonesia</a> ·
  <a href="docs/i18n/README.fa.md">فارسی</a> ·
  <a href="docs/i18n/README.ar.md">العربية</a>
</p>
</details>

<p>
  <a href="#quick-start">Quick Start</a> ·
  <a href="#core-1-patched-chromium-1590815459-kernel">Chromium Patches</a> ·
  <a href="#core-2-local-first-control-plane--automation">Local Control &amp; MCP</a> ·
  <a href="chromium/UPSTREAM_SLA.md">Upstream SLA</a> ·
  <a href="SECURITY.md">Security</a> ·
  <a href="docs/API.md">API Reference</a>
</p>

</div>

---

**Moltskin** is an open-source **anti-detect fingerprint browser** built on patched Chromium. Every profile runs in an isolated browser environment with its own hardware/Canvas/WebGL/WebRTC fingerprint, dedicated cookies, and per-profile proxy — ready for multi-account workflows and direct local control from **Claude Code**, **Codex (GPT)**, **Antigravity**, **Cursor**, **MCP**, or the built-in AI Control Center.

<p align="center">
  <img src="docs/screenshots/product-showcase.png" width="100%" alt="Moltskin desktop control panel and multi-profile browser workspace">
</p>

> **Project Stage, Intended Use & Built-In Safeguards (`Beta`)**: Moltskin is designed for **authorized multi-region brand/store management, agency client workspace isolation, localization QA, privacy isolation, and sandboxed AI agent workflows**. It ships with **default human-approval gates** before publish/submit actions, **zero built-in CAPTCHA solving or bypasses**, **optional** local credential storage (you can keep using 1Password / hardware keys), and **zero cloud telemetry**. Users are responsible for complying with local laws and target platform Terms of Service. Moltskin has not yet undergone an independent third-party security audit; see [chromium/fingerprint-coverage.md](chromium/fingerprint-coverage.md), [chromium/UPSTREAM_SLA.md](chromium/UPSTREAM_SLA.md), and [SECURITY.md](SECURITY.md).

### Platform Maturity & Verification Matrix

| Platform | Current Release Status | Kernel & Distribution | Verification Scope |
| :--- | :--- | :--- | :--- |
| **macOS (`arm64` / `x86_64`)** | **Beta (`v0.13.1-beta`)** | 10-patch Chromium `159.0.8154.59` · ad-hoc signed `.dmg`, **not** Apple-notarized | `31/31` C++ capability probe + `101/101` native acceptance report per architecture attached to [v0.13.1-beta](https://github.com/tianzecn/Moltskin-Browser/releases/tag/v0.13.1-beta) |
| **Windows (`x64`)** | **Beta (Prebuilt `v0.9.0-beta.2` / Source `159`)** | Prebuilt `.zip` is still `v0.9.0-beta.2` (unsigned, Chromium `158`); source branch synced to `159.0.8154.59` (`chromium/build_windows.py` + Inno Setup) | Source & patch unit tests only; native Windows `159` rebuild pending |
| **Linux (`x86_64`)** | **Beta (Source)** | 10-patch Chromium `159.0.8154.59` · build from source via `chromium/build_linux.py` | GitHub Actions CI runs Ubuntu offline lint, byte-compile & unit tests (no Chromium compile in CI) |

---

## Core 1: Patched Chromium `159.0.8154.59` Kernel

Every profile launches in an isolated OS process with its own `user_data_dir`, backed by **10 orthogonal C++ subsystem patches (`0001`–`0010`)** pinned to upstream Chromium `159.0.8154.59` (`feb46ee808abee961e9321277b70b55697d3f8ad`, verifiable via `chromium/verify_upstream.py`). Each upstream Chromium source file is touched by at most one patch.

| Patch | Subsystem | C++ Implementation Scope |
| :--- | :--- | :--- |
| `0001` | **Switches & Shared Flags** | Centralizes Moltskin CLI switches, renderer process propagation, and shared `moltskin_*.h` headers across `chrome/`, `content/`, and `blink/`. |
| `0002` | **OS Shell & Workbench UI** | Native macOS dual-app Dock badges, panel shortcut URL handling, and workbench toolbar button integration. |
| `0003` | **Canvas & ClientRects** | Deterministic `±1` edge-aware pixel perturbation across 2D, OffscreenCanvas, and Blob export paths (preserving solid fills) plus `float32` fractional `ClientRects`/`TextMetrics` perturbation. |
| `0004` | **WebAudio** | Deterministic sub-audible perturbation across `OfflineAudioContext`, `decodeAudioData`, `AnalyserNode`, and destination channel count while keeping silent frames at exact zero. |
| `0005` | **WebGL1/2 & WebGPU** | Aligns WebGL1/2 parameters, extension allowlists, WebGPU `adapter.info`, and symbol-preserving D3D11 HLSL `WEBGL_debug_shaders` output. |
| `0006` | **Font Filtering** | Local font enumeration and CSS/WebFont family allowlisting in Blink and the browser font access manager. |
| `0007` | **Geolocation, WebRTC & Network** | Per-profile GeoIP coordinate jitter; WebRTC IPv4 virtual `srflx` synthesis synchronized across `onicecandidate`, multi-`m=` SDP, and `getStats()` + IPv6 relay enforcement; media capture policy and loopback port-scan protection. |
| `0008` | **Navigator, UA-CH & Screen** | Desktop hardware/screen presets, high-entropy `Sec-CH-UA` metadata alignment (removing `kUACHOverrideBlank` and `HeadlessChrome`), `hardwareConcurrency`/`deviceMemory`/quota consistency, and mobile viewport/touch emulation. |
| `0009` | **Locale, Timezone & Speech** | Per-window `Accept-Language`, Blink/ICU locale, per-profile Windows ICU `TZ` override, and default `SpeechSynthesis` voice alignment. |
| `0010` | **Automation Flag Suppression** | 92-line, 2-file patch disabling `AutomationControlled` (`navigator.webdriver === false` in Window & Workers) and automation infobars in Blink/Content. |

> **Host-OS Fidelity Note**: Same-host OS presets (`macOS` on macOS, `Windows` on Windows, `Linux` on Linux) are enabled by default and recommended whenever consistency matters, because GPU rasterization and font glyph metrics run on the host OS. Cross-OS presets align JS/HTTP Client Hints, WebGL parameters, and CSS font visibility as a compatibility layer. Details: [chromium/README.md](chromium/README.md) · [chromium/fingerprint-coverage.md](chromium/fingerprint-coverage.md).

### Live Public Detector Verification (`2026-12-06`, Chromium `159.0.8154.59`)

Same-OS profile with IP-aligned timezone (`Asia/Tokyo`) + Canvas/Audio noise enabled — full metrics & scope notes in [docs/fingerprint-verification-report.md](docs/fingerprint-verification-report.md):

| BrowserScan — `100%` Authenticity · `Bot Detection: No` | CreepJS — `0% Headless` · `0% Stealth` · `Worker Parity` |
| :---: | :---: |
| <img src="docs/screenshots/browserscan-159.png" alt="BrowserScan 100% on Moltskin Chromium 159"> | <img src="docs/screenshots/creepjs-159.png" alt="CreepJS 0% headless 0% stealth on Moltskin Chromium 159"> |

---

## Core 2: Local-First Control Plane & Automation

All profile metadata, encrypted credentials, Cookies, and optional AI session histories remain on your local machine (`SQLite WAL` under `data/`).

```mermaid
flowchart TB
    subgraph UI["Desktop Control Panel (Zero-Build Web UI)"]
        direction LR
        Panel["Profile, Proxy & Cookie Manager<br/>Vault · TOTP · Window Synchronizer"]
        Viewport["Embedded WebSocket Screencast<br/>2x2 Grid & Interactive Takeover"]
        AgentUI["Optional Multi-Window LLM Assistant<br/>Approval / Auto / Solo Modes"]
    end

    subgraph Core["Local Daemon · FastAPI on 127.0.0.1 (18 Modular APIRouters)"]
        direction LR
        Security["Host Allowlist · Origin Check<br/>Constant-Time Bearer Auth"]
        CDP["Python CDP Layer (cdp.py)<br/>Isolated World · Input Simulation"]
        Proxy["In-Process ProxyBridge (127.0.0.1)<br/>Fernet + Keychain / DPAPI Secrets"]
    end

    subgraph Kernel["Isolated Browser Processes · Moltskin Chromium (159.0.8154.59)"]
        direction LR
        P1["Profile 1 · Isolated user_data_dir"]
        P2["Profile 2 · Isolated user_data_dir"]
        P3["Profile N · Isolated user_data_dir"]
    end

    UI <-->|"HTTP / SSE / Binary WS"| Core
    Core <-->|"Private DevToolsActivePort (127.0.0.1)"| Kernel
```

### Key Architectural Details (C++ vs Python Boundaries)

- **Python CDP Control Layer (`moltskin/services/core/cdp.py`)**: Connects to each profile's local `DevToolsActivePort` without calling `Runtime.enable`, `Debugger.enable`, or `Console.enable`; runs DOM snapshots in `Page.createIsolatedWorld` and dispatches native Chromium `isTrusted: true` mouse, wheel, and keyboard events via CDP's `Input` domain (segmented trajectories and inter-key delays are computed in Python `humanize.py`, keeping the C++ patch surface minimal, while all network traffic uses Chromium 159's native BoringSSL / HTTP/2 / HTTP/3 QUIC TLS stack).
- **Local `ProxyBridge` & OS Key Protection (`secret_store.py`)**: Proxy passwords, vault passwords, and TOTP secrets are encrypted with `Fernet`, with master keys stored via **macOS Keychain** or **Windows DPAPI** when available (`MOLTSKIN_KEY_BACKEND=auto`). Upstream proxy authentication runs through an in-process `127.0.0.1` loopback bridge so proxy passwords never appear in Chromium CLI arguments.
- **Loopback API Hardening & Strict CSP (`security.py`, `main.py`)**: Enforces a loopback `Host` allowlist (anti-DNS-rebinding), blocks cross-site `Origin` headers, verifies Bearer tokens with `hmac.compare_digest` (readable by same-user local processes, standard for local desktop daemons), and serves the modularized panel `/` with `Content-Security-Policy: script-src 'self'` (zero inline scripts), `X-Frame-Options: DENY`, and `Cache-Control: no-store`.
- **AI Control Center Data Boundary**: Local-first applies to browser profiles, cookies, vault storage, and execution. When you configure a **remote cloud LLM API** (DeepSeek / OpenAI / Claude), chat context and page snapshots are sent to that user-configured provider; raw 6-digit TOTP codes are blocked from cloud LLM tool responses and injected locally only into domain-verified login tabs (`autofill_login` enforces a strict hostname allowlist), with prompt-injection boundaries in the system prompt. For 100% offline inference, point the AI Control Center to a local model (e.g., Ollama / LM Studio on `127.0.0.1`).
- **Background Screencast Viewport (`live_view.py`)**: Streams JPEG frames and forwards mouse/wheel/keyboard/IME events over a local binary WebSocket so multiple windows can be monitored or controlled inside the panel without pulling OS windows to the foreground.

<p align="center">
  <img src="docs/screenshots/live-multi-window-demo.gif" width="100%" alt="Multi-window control and live embedded viewport demo">
</p>

### Built-In Workspace Modules

Beyond core profile and kernel management, the local panel includes modular workspaces:
- **Proxy Pool & Parser**: Parses standard proxy strings and vendor `curl` snippets (Decodo, Oxylabs, Bright Data, etc.), checks latency/exit IP, and aligns profile timezone/locale to the proxy exit.
- **Local Credential Vault & TOTP**: Encrypted per-profile credentials, 6-digit TOTP generation, and optional form autofill.
- **Window Tiling & Synchronizer**: Grid/horizontal/cascade window arrangement and master-to-follower click/scroll/URL broadcast.
- **Optional Multi-Window LLM Orchestrator**: Works with OpenAI-compatible APIs (DeepSeek, OpenAI, Claude-compatible gateways, local models) with per-window SQLite memory isolation and configurable human-approval gates.
- **Cookies, Extensions, Schedules & Memory Pool**: Cookie import/export/copy, local extension packaging, scheduled tasks, and idle-window hibernation.

<details>
<summary><strong>Screenshots of Built-In Panel Views</strong></summary>

| Profile Configuration & Presets | Multi-Window Synchronizer |
| :---: | :---: |
| <img src="docs/screenshots/create-profile.png" alt="Profile configuration"> | <img src="docs/screenshots/synchronizer.png" alt="Window synchronizer"> |

| Local Credential Vault & TOTP | Proxy Pool & Vendor Command Parser |
| :---: | :---: |
| <img src="docs/screenshots/social-vault.png" alt="Credential vault"> | <img src="docs/screenshots/proxies.png" alt="Proxy pool"> |

</details>

---

## External AI Agents (`Antigravity` · `Claude Code` · `Codex / GPT` · `Cursor`), MCP & Python SDK

Moltskin works seamlessly with both **external coding agents** and **built-in multi-window AI models (Claude, GPT, DeepSeek, or any OpenAI-compatible API)**:

### 1. One-Click Skill & Batch CLI (`moltskin-browser`) — Recommended

Drive isolated Moltskin profiles directly from **Google Antigravity**, **Claude Code**, **OpenAI Codex (GPT)**, or **Cursor** via [`moltskin-browser`](moltskin/browser_cli.py) and [`skills/moltskin-browser/SKILL.md`](skills/moltskin-browser/SKILL.md):

- **One-click install in Desktop UI**: Open **Settings → External AI Agent Integration** to install `~/.local/bin/moltskin-browser` and register the `moltskin-browser` skill for Antigravity, Claude Code, Codex (GPT), and Cursor.
- **Or install via CLI**:
  ```bash
  uv run python -m moltskin.browser_cli install-skills
  ```
- **Built-in 12-Platform Multi-Account CLI (`moltskin-browser site`)**: 41 vertical commands across **YouTube, X, TikTok, Instagram, LinkedIn, Bilibili, Douyin, Xiaohongshu, Amazon, Reddit, GitHub, and Hacker News** (sub-second fast API paths + isolated multi-profile browser extraction, `--format json|md|table`, saving ~90% tokens vs. raw DOM snapshots — see [CLI Command Reference](docs/cli-reference.md) & [Timestamped Benchmark](docs/platform-cli-benchmark.md)):
  ```bash
  moltskin-browser site youtube search "AI agent" --limit 5 --format table
  moltskin-browser site bilibili hot --limit 8 --format table
  moltskin-browser site amazon product B09B8V1LZ3
  moltskin-browser site list --format md
  ```
- **Token-efficient batch execution**: Run multi-step navigation, compact `@N` / `loc=` snapshots, stealth-default interactions (`isolated=True` world + humanized pacing), and `wait_for_human()` 2FA handoffs in a single heredoc without conflicting with Moltskin's built-in AI Control Center:
  ```bash
  moltskin-browser run <<'EOF'
  use_profile("YouTube · Channel")
  open_or_reuse_tab("https://www.youtube.com")
  log(snapshot_text(max_elements=8))
  EOF
  ```
- **Live Agent Badges in Console**: Calls automatically identify the active agent (`Antigravity`, `Claude`, `Codex`, `Cursor`) and display its live icon badge beside each managed window in the Moltskin dashboard.

### 2. MCP Server (`mcp_server.py`)

You can also connect **Google Antigravity**, **Claude Code**, **OpenAI Codex (GPT)**, **Cursor**, or **Claude Desktop** over MCP via [`mcp_server.py`](moltskin/services/core/mcp_server.py):

```bash
# Claude Code (auto-discovers running Moltskin port & api.token)
claude mcp add moltskin -- /path/to/Moltskin/.venv/bin/python /path/to/Moltskin/moltskin/services/core/mcp_server.py
```

<details>
<summary><strong>Codex / Cursor / Claude Desktop Configuration &amp; Built-In MCP Tools (57)</strong></summary>

#### OpenAI Codex (`~/.codex/config.toml`)
```toml
[mcp_servers.moltskin]
command = "/path/to/Moltskin/.venv/bin/python"
args = ["/path/to/Moltskin/moltskin/services/core/mcp_server.py"]
```

#### Cursor / Claude Desktop (`mcp.json`)
```json
{
  "mcpServers": {
    "moltskin": {
      "command": "/path/to/Moltskin/.venv/bin/python",
      "args": ["/path/to/Moltskin/moltskin/services/core/mcp_server.py"]
    }
  }
}
```

| Domain | Tools |
| :--- | :--- |
| **Profiles & Fingerprints (13)** | `list_profiles`, `get_profile`, `create_profile`, `update_profile`, `trash_profile`, `batch_profiles`, `launch_profile`, `stop_profile`, `profile_status`, `verify_profile`, `run_self_test`, `reset_fingerprint`, `engine_info` |
| **Proxy & GeoIP (8)** | `parse_proxy_text`, `test_proxy`, `get_direct_ip`, `assign_profile_proxy`, `align_profile_proxy`, `list_proxies`, `create_proxy`, `check_proxy` |
| **Page Control via CDP (16)** | `list_pages`, `new_page`, `close_page`, `navigate_page`, `navigate_history`, `wait_for_page`, `snapshot_page`, `move_mouse`, `click_page`, `hover_page`, `drag_page`, `scroll_page`, `fill_page`, `press_key`, `evaluate_page`, `screenshot_page` |
| **Credentials, Sync & Bookmarks (7)** | `get_profile_totp`, `autofill_profile_login`, `paste_as_human`, `arrange_windows`, `broadcast_windows`, `warmup_profile`, `manage_bookmarks` |
| **State, Extensions & Schedules (13)** | `get_cookies`, `set_cookies`, `copy_cookies`, `sync_profile_state`, `list_extensions`, `set_profile_extensions`, `list_schedules`, `create_schedule`, `run_schedule`, `list_groups`, `create_group`, `list_tags`, `stats` |

</details>

### Python SDK Example

```python
from moltskin.client import MoltskinClient

with MoltskinClient() as client:
    profile = client.create_profile(
        "qa-profile-01",
        os_family="macos",
        proxy_text='curl -U "user:<YOUR_PROXY_PASSWORD>" -x "proxy.example.com:10001" "https://ipinfo.io/json"',
    )
    client.launch(profile["id"])
    client.navigate_page(profile["id"], "https://example.com/")
    print(client.snapshot_page(profile["id"])["title"])
    client.stop(profile["id"])
```

---

## Maintained for Production & Automated Upstream Sync

- **Real-World Backing**: Initiated and actively maintained by the **Tech Lead at Socialydia** (a leading social media operations company), battle-tested in real multi-account operations rather than a weekend toy fork.
- **Automated Upstream Sync & Fast Incremental Builds**: Most open-source Chromium forks die from falling behind upstream security patches. Moltskin solves this structurally with:
  - **10 Orthogonal C++ Patches** (at most 1 patch per upstream file) — minimizing rebase friction across Chromium milestones;
  - **Automated Upstream Rebase Pipeline** ([`chromium/rebase_upstream.py`](chromium/rebase_upstream.py) + [`chromium/schedule_rebase.sh`](chromium/schedule_rebase.sh)) — automatically pulls new Chromium stable/security releases, replays patches, runs **fast incremental Ninja rebuilds** (reusing the compiled object tree so point-release updates build in minutes rather than hours), and runs the `31/31` C++ capability probe;
  - **Live Multi-Milestone Kernel Catalog** ([`chromium/kernels_catalog.json`](chromium/kernels_catalog.json)) — actively ships **Chromium `159` (Stable), `158` (Previous Stable), and `156` (Extended Stable)** with one-click switching in Settings.

---

## Quick Start

### Option 1: macOS `.dmg` (`v0.13.1-beta`, Unsigned Preview)
1. Download [`Moltskin-0.13.1-beta-macOS-arm64.dmg`](https://github.com/tianzecn/Moltskin-Browser/releases/download/v0.13.1-beta/Moltskin-0.13.1-beta-macOS-arm64.dmg) (Apple Silicon) or [`Moltskin-0.13.1-beta-macOS-x86_64.dmg`](https://github.com/tianzecn/Moltskin-Browser/releases/download/v0.13.1-beta/Moltskin-0.13.1-beta-macOS-x86_64.dmg) (Intel) and its `.sha256` + evidence bundle from [GitHub Releases](https://github.com/tianzecn/Moltskin-Browser/releases/tag/v0.13.1-beta).
2. Open the disk image and drag **`Moltskin`** into **`Applications`**.
3. This build is not Apple-notarized: on first launch, right-click **`Moltskin`** → **Open** (or run `xattr -dr com.apple.quarantine /Applications/Moltskin.app`). If macOS asks to let **Moltskin Browser** use the keychain item **Chromium Safe Storage** (common when another Chromium-based browser is installed, and after updates), enter your login password and choose **Always Allow**. The UI language can be switched under **Settings → Interface Language**.

### Option 2: Windows 10 / 11 x64 Portable `.zip` (Legacy `v0.9.0-beta.2`, Unsigned)
1. Download [`Moltskin-0.9.0-beta.2-Windows-x64.zip`](https://github.com/yushui2022/Moltskin-Browser/releases/download/v0.9.0-beta.2-windows.1/Moltskin-0.9.0-beta.2-Windows-x64.zip) from [GitHub Releases](https://github.com/yushui2022/Moltskin-Browser/releases/tag/v0.9.0-beta.2-windows.1) (note: this prebuilt archive still bundles Chromium `158` and is unsigned; keep `data\` when upgrading).
2. Extract to an ASCII path without spaces and run **`Moltskin.exe`**.

### Option 3: Run from Source (macOS / Windows / Linux)

```bash
git clone https://github.com/yushui2022/Moltskin-Browser.git
cd Moltskin-Browser

uv venv .venv --python 3.12
uv pip install --python .venv/bin/python -r requirements.txt

# Point to your compiled Moltskin Chromium binary (see chromium/README.md):
export MOLTSKIN_CHROMIUM_BINARY="/path/to/Moltskin Browser.app"

# Launch the desktop panel + local daemon:
.venv/bin/python chromium/open_panel.py

# Or start the local HTTP/WebSocket service directly on http://127.0.0.1:8765:
.venv/bin/python run.py
```

---

## Verification & Reproducible Acceptance

```bash
# Offline lint, byte-compile & unit tests (matches GitHub Actions CI):
uv tool run ruff check --select E9,F chromium moltskin tests
uv run python -m compileall -q chromium moltskin tests
MOLTSKIN_CHROMIUM_BINARY=/nonexistent uv run pytest -q

# Native Chromium acceptance suite + build-manifest.json & JUnit evidence bundle:
uv run python chromium/run_native_acceptance.py \
  --binary "/path/to/Moltskin Browser.app/Contents/MacOS/Chromium" \
  --evidence-dir data/native-evidence \
  --min-capabilities 31 --min-tests 100
```

---

## Repository Layout

```text
Moltskin/
├── chromium/                 # Pinned Chromium 159.0.8154.59 build, rebase, SLA & native acceptance scripts
│   └── patches/              # 0001..0010 (10 orthogonal C++ subsystem patches, consolidated from 42)
├── moltskin/
│   ├── services/core/        # FastAPI core, ProxyBridge, Fernet/OS secret store, Python CDP & MCP server
│   ├── services/routers/     # 18 modular FastAPI domain APIRouters
│   └── client.py             # Python SDK client
├── platforms/                # Host OS process, window & directory-lock adapters (macOS / Windows / Linux)
├── release/                  # macOS notarized DMG packager & Windows launcher/Inno Setup scripts
├── web/                      # Zero-build panel UI (index.html), 20-language i18n & start page
└── tests/                    # Offline unit/API/security tests & native Chromium regression tests
```

## License

MIT License — see [LICENSE](LICENSE) and [NOTICE](NOTICE).

---

## Disclaimer & Compliance Notice

1. **Research & Testing Use**: Moltskin is developed for browser privacy engineering research, multi-environment QA testing, and legitimate automation workflows.
2. **Regulatory Compliance**: Do not use this software in violation of applicable local laws or regulations (including unauthorized use within Mainland China or against systems operating within Mainland China). Moltskin is a local browser environment manager and **does not include or provide any VPN, proxy, or network circumvention service**.
3. **No Warranty**: Provided `"AS IS"` without warranty of any kind. Users are solely responsible for complying with applicable laws and third-party terms of service.

<div align="center">

<picture>
  <img src="../logo-wordmark.svg" width="290" alt="Moltskin">
</picture>

### 面向多账号与 AI Agent 的开源指纹浏览器

<p>
  <a href="https://github.com/tianzecn/Moltskin-Browser/releases/tag/v0.13.2-beta"><img src="https://img.shields.io/badge/版本-v0.13.2--beta-2563eb?style=flat-square" alt="v0.13.2-beta"></a>
  <img src="https://img.shields.io/badge/内核-Chromium_159.0.8154.59_(10_Orthogonal_C%2B%2B_Patches)-0f172a?style=flat-square" alt="Chromium 159.0.8154.59">
  <img src="https://img.shields.io/badge/运行平台-macOS_arm64_%7C_Windows_x64_%7C_Linux_x86__64-475569?style=flat-square" alt="运行平台">
  <a href="../../LICENSE"><img src="https://img.shields.io/badge/开源协议-MIT-16a34a?style=flat-square" alt="MIT"></a>
</p>

<p>
  <a href="../../README.md">English</a> · <strong>简体中文</strong>
</p>

<details>
<summary>更多语言版本（18）</summary>
<p dir="ltr">
  <a href="README.zh-TW.md">繁體中文</a> ·
  <a href="README.ja.md">日本語</a> ·
  <a href="README.ko.md">한국어</a> ·
  <a href="README.ru.md">Русский</a> ·
  <a href="README.uk.md">Українська</a> ·
  <a href="README.pt.md">Português</a> ·
  <a href="README.vi.md">Tiếng Việt</a> ·
  <a href="README.th.md">ไทย</a> ·
  <a href="README.hi.md">हिन्दी</a> ·
  <a href="README.de.md">Deutsch</a> ·
  <a href="README.es.md">Español</a> ·
  <a href="README.fr.md">Français</a> ·
  <a href="README.it.md">Italiano</a> ·
  <a href="README.pl.md">Polski</a> ·
  <a href="README.tr.md">Türkçe</a> ·
  <a href="README.id.md">Bahasa Indonesia</a> ·
  <a href="README.fa.md">فارسی</a> ·
  <a href="README.ar.md">العربية</a>
</p>
</details>

<p>
  <a href="#快速开始">快速开始与下载</a> ·
  <a href="#核心一可审计的-chromium-1590815459-内核补丁">Chromium 内核补丁</a> ·
  <a href="#核心二本地优先环境管理与自动化控制">本地控制与 MCP</a> ·
  <a href="../../chromium/UPSTREAM_SLA.md">上游安全 SLA</a> ·
  <a href="../../SECURITY.md">安全说明</a> ·
  <a href="../API.md">API 文档</a>
</p>

</div>

---

**Moltskin** 是一款基于定制 Chromium 内核的**开源防关联指纹浏览器**。每个窗口拥有完全隔离的独立运行环境、可定制的硬件/Canvas/WebGL/WebRTC 一致指纹、独立 Cookie 与专属代理，既支持多账号安全隔离，也可直接接入 **Antigravity**、**Claude Code**、**Codex（GPT）**、**Cursor**、**MCP** 或使用内置 AI 中控多窗协同。

<p align="center">
  <img src="../screenshots/product-showcase.png" width="100%" alt="Moltskin 桌面控制台与多环境浏览器工作台">
</p>

> **当前阶段、适用场景与内置安全护栏（Beta）**：Moltskin 面向**合规的多区域品牌/店铺管理、代运营机构客户账号物理隔离、本地化 QA 测试、隐私防追踪浏览以及 AI Agent 独立沙盒研发**。产品默认开启**高危发布/提交人工审批拦截**、**不内置任何 CAPTCHA 破解或绕过功能**、本地密码库/2FA 为**完全可选模块**（高价值账号可继续使用 1Password / 硬件密钥），且**零云端同步与零遥测上报**。请在使用时遵守所在地法律法规及目标平台服务条款。本项目尚未经过独立第三方安全审计，详见 [chromium/fingerprint-coverage.md](../../chromium/fingerprint-coverage.md)、[chromium/UPSTREAM_SLA.md](../../chromium/UPSTREAM_SLA.md) 与 [SECURITY.md](../../SECURITY.md)。

### 平台成熟度与验证范围

| 平台 | 当前发布状态 | 内核与分发形态 | 当前验证范围 |
| :--- | :--- | :--- | :--- |
| **macOS (`arm64` / `x86_64`)** | **Beta（`v0.13.2-beta`）** | 10 组正交补丁 Chromium `159.0.8154.59` · ad-hoc 签名 `.dmg`，**未经** Apple 公证 | 每个架构的 `31/31` C++ 能力探针 + `101/101` 原生验收证据包已随 [v0.13.2-beta](https://github.com/tianzecn/Moltskin-Browser/releases/tag/v0.13.2-beta) 发布 |
| **Windows (`x64`)** | **Beta（预编译 `v0.9.0-beta.2` / 源码 `159`）** | 预编译 `.zip` 仍为旧版 `v0.9.0-beta.2`（未签名、Chromium `158`）；源码分支已同步 `159.0.8154.59` 构建脚本与 Inno Setup | 仅通过源码与补丁单测；Windows `159` 真机编译与打包待补齐 |
| **Linux (`x86_64`)** | **Beta（源码）** | 10 组正交补丁 Chromium `159.0.8154.59` · 通过 `chromium/build_linux.py` 从源码编译 | GitHub Actions CI 仅运行 Ubuntu 离线 Lint、字节码编译与单元测试（CI 不编 Chromium） |

---

## 核心一：可审计的 Chromium `159.0.8154.59` 内核补丁

每个环境运行在独立的系统进程与 `user_data_dir` 中，内核锁定上游 Chromium `159.0.8154.59`（`feb46ee808abee961e9321277b70b55697d3f8ad`，可通过 `chromium/verify_upstream.py` 核验）。原 42 个按时间叠加的历史补丁已按子系统合并为 **10 组正交 C++ 补丁（`0001`–`0010`）**，每个上游源文件最多只被 1 个补丁修改：

| 补丁编号 | 子系统 | C++ 实现范围 |
| :--- | :--- | :--- |
| `0001` | **核心开关与共享头文件** | 统一管理 Moltskin 命令行参数、渲染进程透传以及 `chrome/`、`content/`、`blink/` 共享的 `moltskin_*.h` 头文件。 |
| `0002` | **系统外壳与工作台工具栏** | 原生 macOS 双应用 Dock 角标、面板快捷链接处理与工作台工具栏按钮集成。 |
| `0003` | **Canvas 与 ClientRects** | 2D / OffscreenCanvas / Blob 导出链路一致的边缘感知单通道 `±1` 确定性微扰（纯色块保持原样），以及 `float32` 亚像素 `ClientRects`/`TextMetrics` 微扰。 |
| `0004` | **WebAudio** | 覆盖 `OfflineAudioContext`、`decodeAudioData`、`AnalyserNode` 与输出声道数的确定性微扰（静音帧保持精确零值）。 |
| `0005` | **WebGL1/2 与 WebGPU** | 对齐 WebGL1/2 参数与扩展白名单、WebGPU `adapter.info` 以及保留符号结构的 D3D11 HLSL `WEBGL_debug_shaders` 输出。 |
| `0006` | **字体过滤** | 在 Blink 与浏览器字体访问管理器层实施本地字体枚举与 CSS/WebFont 白名单过滤。 |
| `0007` | **定位、WebRTC 与网络防护** | 按代理出口注入经纬度微抖动；WebRTC IPv4 虚拟 `srflx` 候选同步覆盖 `onicecandidate`、多 `m=` 段 SDP 与 `getStats()` 并管控 IPv6 中继；媒体采集策略与本地回环端口扫描防护。 |
| `0008` | **Navigator、UA-CH 与屏幕** | 桌面硬件与屏幕参数预设、高熵 `Sec-CH-UA` 头对齐（移除 `kUACHOverrideBlank` 与 `HeadlessChrome`）、`hardwareConcurrency`/`deviceMemory`/配额一致化，以及移动视口与触控仿真。 |
| `0009` | **语言、时区与语音** | 按窗口同步 `Accept-Language`、Blink/ICU 区域、Windows 进程级 ICU `TZ` 覆盖与默认 `SpeechSynthesis` 语音对齐。 |
| `0010` | **自动化标志抑制** | 92 行、2 个文件的小型补丁，在 Blink/Content 层关闭 `AutomationControlled`（主线程与 Worker 读取 `navigator.webdriver` 为 `false`）并抑制自动化提示栏。 |

> **同宿主画像说明**：默认推荐同宿主原生系统画像（macOS 宿主用 macOS 画像、Windows 宿主用 Windows 画像），此时底层图形光栅化与字形度量与系统一致。跨系统预设属于接口层兼容对齐，不替换宿主图形驱动与字体文件。详见 [chromium/README.md](../../chromium/README.md) · [chromium/fingerprint-coverage.md](../../chromium/fingerprint-coverage.md)。

### 公开指纹检测平台实测报告（`2026-12-06` · Chromium `159.0.8154.59`）

同宿主原生 GPU 画像 + 出口 IP 时区对齐（`Asia/Tokyo`）+ 开启 Canvas/Audio 微扰，完整指标与适用边界见 [docs/fingerprint-verification-report.md](../fingerprint-verification-report.md)：

| BrowserScan — 真实度 `100%` · `Bot Detection: No` | CreepJS — `0% Headless` · `0% Stealth` · 主线程/Worker 一致 |
| :---: | :---: |
| <img src="../screenshots/browserscan-159.png" alt="BrowserScan 100% 实测截图"> | <img src="../screenshots/creepjs-159.png" alt="CreepJS 0% headless 0% stealth 实测截图"> |

---

## 核心二：本地优先环境管理与自动化控制

所有环境配置、加密凭证、Cookie 与可选的 AI 会话记录均保存在本机 `data/` 目录（`SQLite WAL`）。

```mermaid
flowchart TB
    subgraph UI["桌面端控制台（零构建 Web UI）"]
        direction LR
        Panel["环境、代理与 Cookie 管理<br/>本地凭证库 · TOTP · 多窗同步"]
        Viewport["内嵌 WebSocket 实时视口<br/>2x2 预览墙与交互接管"]
        AgentUI["可选多窗口 LLM 助手<br/>审批 / 自动 / Solo 三档模式"]
    end

    subgraph Core["本地守护服务 · FastAPI 127.0.0.1（18 个模块化 APIRouter）"]
        direction LR
        Security["Host 白名单 · Origin 校验<br/>恒定时间 Bearer Token 鉴权"]
        CDP["Python CDP 控制层 (cdp.py)<br/>Isolated World · 分段输入模拟"]
        Proxy["进程内 ProxyBridge (127.0.0.1)<br/>Fernet + Keychain / DPAPI 密钥保护"]
    end

    subgraph Kernel["隔离浏览器进程 · Moltskin Chromium (159.0.8154.59)"]
        direction LR
        P1["环境 1 · 独立 user_data_dir"]
        P2["环境 2 · 独立 user_data_dir"]
        P3["环境 N · 独立 user_data_dir"]
    end

    UI <-->|"HTTP / SSE / Binary WS"| Core
    Core <-->|"本地私有 DevToolsActivePort (127.0.0.1)"| Kernel
```

### 关键工程边界（C++ 内核 vs Python 控制层）

- **Python CDP 控制层（`moltskin/services/core/cdp.py`）**：通过各环境的本地 `DevToolsActivePort` 连接，避免调用 `Runtime.enable`、`Debugger.enable` 和 `Console.enable`；DOM 快照在 `Page.createIsolatedWorld` 中执行，鼠标移动、滚动和逐字按键通过 CDP `Input` 域派发 Chromium 原生 `isTrusted: true` 事件（轨迹插值与按键延时实现于 Python 层 `humanize.py` 以保持 C++ 补丁面精简，同时全部网络请求均走真 Chromium 159 原生 BoringSSL / HTTP/2 / HTTP/3 QUIC TLS 栈）。
- **本地认证桥 `ProxyBridge` 与系统密钥保护（`secret_store.py`）**：代理密码、凭证库密码与 TOTP 密钥均使用 `Fernet` 加密落盘，主密钥在 macOS 上默认托管于 **Keychain**、在 Windows 上默认托管于 **DPAPI**（`MOLTSKIN_KEY_BACKEND=auto`）。运行时通过进程内 `127.0.0.1` 回环桥完成上游代理认证，代理密码不出现在 Chromium 命令行参数中。
- **本地 API 安全边界与严格 CSP（`security.py`、`main.py`）**：强制校验回环 `Host` 白名单（防御 DNS Rebinding）、拦截跨站 `Origin`、使用 `hmac.compare_digest` 比对 Bearer Token（按本地桌面服务常规边界对同系统用户进程可见）；主控台 `/` 已完成零内联脚本模块化拆分并启用 `Content-Security-Policy: script-src 'self'`、`X-Frame-Options: DENY` 与 `Cache-Control: no-store`。
- **AI 中控数据流边界说明**：「本地优先」指环境配置、Cookie、凭证库与浏览器执行均在本地完成；当你为可选的 AI 中控配置**云端 LLM 接口**（DeepSeek / OpenAI / Claude）时，对话上下文与网页快照会发送至你指定的模型服务商。系统已内置三重防护：① 禁止向云端模型返回明文 6 位 TOTP 动态码；② `autofill_login` 强制校验当前页面域名白名单防止钓鱼页误填；③ System Prompt 明确将网页内容限定为不可信数据以防御 Prompt Injection。如需 100% 离线推理，可将接口指向本机 `127.0.0.1` 的 Ollama / LM Studio。
- **后台实时视口中继（`live_view.py`）**：通过本地二进制 WebSocket 转发页面帧和鼠标/滚轮/键盘/输入法事件，可在控制台内查看或接管多个窗口，减少频繁切换外部窗口的干扰。

<p align="center">
  <img src="../screenshots/live-multi-window-demo.gif" width="100%" alt="多窗口并发控制与内嵌实时视口演示">
</p>

### 内置工作台模块

在环境与内核管理之上，控制台内置了以下常用模块：
- **代理池与命令解析**：支持常规代理格式及主流代理商 `curl` 命令直接粘贴解析、测速探针与按出口 IP 对齐时区/语言。
- **本地凭证库与 2FA**：按环境加密存储账密、生成 6 位 TOTP 动态码与表单自动填充。
- **窗口排列与同步器**：网格/横向/层叠窗口排布，以及主控到从控窗口的点击、滚动与跳转广播。
- **可选多窗口 LLM 助手**：支持任意 OpenAI-compatible 接口（DeepSeek、OpenAI、Claude 兼容网关、本地模型），按窗口分表保存上下文记忆，并支持关键操作人工审批确认。
- **Cookie、扩展、定时任务与内存休眠**：Cookie 导入/导出/跨环境复制、本地扩展管理、定时任务以及空闲窗口休眠释放内存。

<details>
<summary><strong>展开查看控制台主要界面截图</strong></summary>

| 环境与指纹配置 | 多窗口同步器 |
| :---: | :---: |
| <img src="../screenshots/create-profile.png" alt="环境与指纹配置"> | <img src="../screenshots/synchronizer.png" alt="多窗口同步器"> |

| 本地加密凭证库与 2FA | 代理池与代理命令解析 |
| :---: | :---: |
| <img src="../screenshots/social-vault.png" alt="本地加密凭证库"> | <img src="../screenshots/proxies.png" alt="代理池"> |

</details>

---

## 接入外部 AI Agent（`Antigravity` · `Claude` · `GPT / Codex` · `Cursor`）、MCP 与 Python SDK

Moltskin 同时支持**外部 AI Coding Agent 直接驱动隔离浏览器**，以及**控制台内置多窗口 AI 中控**（自由切换 **Claude**、**OpenAI GPT**、**DeepSeek** 或任意 OpenAI-compatible 网关）：

### 1. 一键安装 Skill 与批处理 CLI（`moltskin-browser`，推荐）

通过 [`moltskin-browser`](../../moltskin/browser_cli.py) 与 [`skills/moltskin-browser/SKILL.md`](../../skills/moltskin-browser/SKILL.md)，让 **Google Antigravity**、**Claude Code**、**OpenAI Codex（GPT）**、**Cursor** 直接操控你的隔离指纹窗口与独立登录态：

- **界面一键安装**：打开控制台 **设置 → 外部 AI Agent 接入**，一键安装 `~/.local/bin/moltskin-browser` 并自动写入 Antigravity、Claude Code、Codex（GPT）与 Cursor 的 Skill 目录。
- **或命令行安装**：
  ```bash
  uv run python -m moltskin.browser_cli install-skills
  ```
- **内置 12 大平台多账号快捷 CLI（`moltskin-browser site`）**：覆盖 **YouTube、X、TikTok、Instagram、LinkedIn、B站、抖音、小红书、Amazon、Reddit、GitHub、Hacker News** 共 41 条垂直命令（公开接口毫秒级直连 + 隔离窗口极速提取，支持 `--format json|md|table`，相比拉整页 DOM 省约 90% Token — 详见 [CLI 命令大全](../cli-reference.md) 与 [实测耗时报告](../platform-cli-benchmark.md)）：
  ```bash
  moltskin-browser site youtube search "AI agent" --limit 5 --format table
  moltskin-browser site bilibili hot --limit 8 --format table
  moltskin-browser site amazon product B09B8V1LZ3
  moltskin-browser site list --format md
  ```
- **高省 Token 批量操控**：单次 heredoc 即可串行完成开窗复用、紧凑 `@N` / `loc=` DOM 快照、默认隔离世界防检测（`isolated=True` + 拟人节律）与 `wait_for_human()` 人工接管（2FA/登录），与内置 AI 中控互不冲突：
  ```bash
  moltskin-browser run <<'EOF'
  use_profile("YouTube · 频道主号")
  open_or_reuse_tab("https://www.youtube.com")
  log(snapshot_text(max_elements=8))
  EOF
  ```
- **控制台实时 Agent 接管标识**：自动识别调用方身份（Antigravity / Claude / Codex / Cursor），在运行中的窗口名称旁实时显示对应官方图标与接管状态。

### 2. MCP 服务（`mcp_server.py`）

也可通过标准 MCP 协议将 **Google Antigravity、Claude Code、OpenAI Codex（GPT）、Cursor、Claude Desktop** 接入 [`mcp_server.py`](../../moltskin/services/core/mcp_server.py)：

```bash
# Claude Code 一行接入（自动读取本地运行端口与 api.token）
claude mcp add moltskin -- /path/to/Moltskin/.venv/bin/python /path/to/Moltskin/moltskin/services/core/mcp_server.py
```

<details>
<summary><strong>展开查看 Codex / Cursor / Claude Desktop 配置与 57 个内置 MCP 工具</strong></summary>

#### OpenAI Codex CLI（`~/.codex/config.toml`）
```toml
[mcp_servers.moltskin]
command = "/path/to/Moltskin/.venv/bin/python"
args = ["/path/to/Moltskin/moltskin/services/core/mcp_server.py"]
```

#### Cursor / Claude Desktop（`mcp.json`）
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

| 能力域 | 工具列表 |
| :--- | :--- |
| **环境与指纹生命周期（13）** | `list_profiles`、`get_profile`、`create_profile`、`update_profile`、`trash_profile`、`batch_profiles`、`launch_profile`、`stop_profile`、`profile_status`、`verify_profile`、`run_self_test`、`reset_fingerprint`、`engine_info` |
| **代理与 GeoIP（8）** | `parse_proxy_text`、`test_proxy`、`get_direct_ip`、`assign_profile_proxy`、`align_profile_proxy`、`list_proxies`、`create_proxy`、`check_proxy` |
| **CDP 页面操控（16）** | `list_pages`、`new_page`、`close_page`、`navigate_page`、`navigate_history`、`wait_for_page`、`snapshot_page`、`move_mouse`、`click_page`、`hover_page`、`drag_page`、`scroll_page`、`fill_page`、`press_key`、`evaluate_page`、`screenshot_page` |
| **凭证、同步器与书签（7）** | `get_profile_totp`、`autofill_profile_login`、`paste_as_human`、`arrange_windows`、`broadcast_windows`、`warmup_profile`、`manage_bookmarks` |
| **登录态、扩展与定时调度（13）** | `get_cookies`、`set_cookies`、`copy_cookies`、`sync_profile_state`、`list_extensions`、`set_profile_extensions`、`list_schedules`、`create_schedule`、`run_schedule`、`list_groups`、`create_group`、`list_tags`、`stats` |

</details>

### Python SDK 示例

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

## 真实生产背景与自动化上游跟进

- **项目背景与长期维护**：本项目由头部社媒运营公司 **Socialydia** 的技术负责人主导发起并长期维护，脱胎于真实多账号生产业务需求，并非一次性玩具或“野鸡魔改”。
- **解决 Chromium Fork「跟不上上游安全更新」的行业痛点**：历史上不少开源指纹浏览器因手动合并补丁和全量编译成本过高而停更，Moltskin 从工程架构上将跟进成本降到最低：
  - **10 组正交 C++ 补丁**（每个上游文件最多仅被 1 个补丁修改），大幅降低跨大版本 Rebase 冲突；
  - **自动化拉取与快速增量编译管线**（[`chromium/rebase_upstream.py`](../../chromium/rebase_upstream.py) + [`chromium/schedule_rebase.sh`](../../chromium/schedule_rebase.sh)）：支持定时自动拉取上游最新 Chromium 稳定版与安全补丁、自动重放补丁、基于本地编译缓存做 **Ninja 快速增量编译**（小版本安全更新数分钟即可完成构建），并自动跑完 `31/31` 项 C++ 能力探针验收；
  - **多版本内核仓库在线切换**（[`chromium/kernels_catalog.json`](../../chromium/kernels_catalog.json)）：当前已同步维护 **Chromium `159`（Stable）、`158`（Previous Stable）与 `156`（Extended Stable）** 三大主线内核，可在控制台内一键下载切换。

---

## 快速开始

### 方式一：macOS `.dmg`（`v0.13.2-beta`，未公证预览版）
1. 从 [GitHub Releases](https://github.com/tianzecn/Moltskin-Browser/releases/tag/v0.13.2-beta) 下载 [`Moltskin-0.13.2-beta-macOS-arm64.dmg`](https://github.com/tianzecn/Moltskin-Browser/releases/download/v0.13.2-beta/Moltskin-0.13.2-beta-macOS-arm64.dmg)（Apple Silicon）或 [`Moltskin-0.13.2-beta-macOS-x86_64.dmg`](https://github.com/tianzecn/Moltskin-Browser/releases/download/v0.13.2-beta/Moltskin-0.13.2-beta-macOS-x86_64.dmg)（Intel）（同页附带 `.sha256` 与 101 项原生验收证据包）。
2. 打开镜像，将 **`Moltskin`** 拖入 **`Applications`**。
3. 此版本未经 Apple 公证：首次启动请在 **`Moltskin`** 上右键 → **打开**（或执行 `xattr -dr com.apple.quarantine /Applications/Moltskin.app`）。若 macOS 询问是否允许 **Moltskin Browser** 使用钥匙串中的 **Chromium Safe Storage**（装有其他 Chromium 系浏览器或更新后常见），输入登录密码并选择 **始终允许**。然后在「应用程序」中启动 **`Moltskin`**（可在「设置 → 外观与语言」切换 20 种界面语言）。

### 方式二：Windows 10 / 11 x64 便携 `.zip`（旧版 `v0.9.0-beta.2`，暂未签名）
1. 从 [GitHub Releases](https://github.com/yushui2022/Moltskin-Browser/releases/tag/v0.9.0-beta.2-windows.1) 下载 [`Moltskin-0.9.0-beta.2-Windows-x64.zip`](https://github.com/yushui2022/Moltskin-Browser/releases/download/v0.9.0-beta.2-windows.1/Moltskin-0.9.0-beta.2-Windows-x64.zip)（说明：该旧版预编译包内置 Chromium `158` 且未做代码签名；升级时保留 `data\` 目录可继承环境）。
2. 解压至无中文和空格的可写目录后运行 **`Moltskin.exe`**。

### 方式三：从源码运行（macOS / Windows / Linux）

```bash
git clone https://github.com/yushui2022/Moltskin-Browser.git
cd Moltskin-Browser

uv venv .venv --python 3.12
uv pip install --python .venv/bin/python -r requirements.txt

# 指向你编译好的 Moltskin Chromium（编译指南见 chromium/README.md）：
export MOLTSKIN_CHROMIUM_BINARY="/path/to/Moltskin Browser.app"

# 启动桌面控制台与本地守护服务：
.venv/bin/python chromium/open_panel.py

# 或直接启动本地 HTTP/WebSocket 服务（http://127.0.0.1:8765）：
.venv/bin/python run.py
```

---

## 离线测试与可复核原生验收

```bash
# 离线 Lint、字节码编译与回归测试（与 GitHub Actions CI 一致）：
uv tool run ruff check --select E9,F chromium moltskin tests
uv run python -m compileall -q chromium moltskin tests
MOLTSKIN_CHROMIUM_BINARY=/nonexistent uv run pytest -q

# 针对指定 Chromium 二进制运行全套原生测试并生成 build-manifest.json 与 JUnit 证据包：
uv run python chromium/run_native_acceptance.py \
  --binary "/path/to/Moltskin Browser.app/Contents/MacOS/Chromium" \
  --evidence-dir data/native-evidence \
  --min-capabilities 31 --min-tests 100
```

---

## 目录结构

```text
Moltskin/
├── chromium/                 # Chromium 159.0.8154.59 构建、上游 Rebase、SLA 与原生验收脚本
│   └── patches/              # 0001..0010 共 10 组正交 C++ 子系统补丁（由原 42 个增量补丁合并）
├── moltskin/
│   ├── services/core/        # FastAPI 核心服务、ProxyBridge、Fernet/系统密钥库、Python CDP 与 MCP
│   ├── services/routers/     # 18 个模块化业务域 FastAPI APIRouter
│   └── client.py             # Python SDK 客户端
├── platforms/                # 跨平台进程、窗口与目录锁适配层（macOS / Windows / Linux）
├── release/                  # macOS 公证 DMG 打包脚本与 Windows 启动器 / Inno Setup 脚本
├── web/                      # 零构建控制台前端（index.html）、20 语言 i18n 与起始页
└── tests/                    # 离线单元/API/安全边界测试与原生 Chromium 回归测试
```

## 开源协议

MIT License — 详见 [LICENSE](../../LICENSE) 与 [NOTICE](../../NOTICE)。

---

## 免责与合规声明

1. **仅供研究与测试**：本项目用于探索 Chromium 浏览器内核隐私保护、多环境进程隔离与自动化测试架构，仅供安全研究、多环境 QA 与合规学习参考。
2. **合规限制**：严禁在违反使用者所在地法律法规的场景下使用本项目（包括在中国大陆地区违规使用或针对中国大陆境内系统实施未授权访问）。本软件仅为本地浏览器环境管理工具，**不包含、亦不提供任何 VPN、代理或跨境联网服务**。
3. **责任自负**：本软件按“原样（AS IS）”提供，不作任何明示或暗示担保；使用者需自行承担全部合规义务与法律责任。

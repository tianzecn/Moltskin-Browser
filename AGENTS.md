# Moltskin 项目架构与交付计划

本文件面向后续参与项目的 agent 和维护者，记录产品定位、代码边界、平台策略、当前阶段和 Windows 移植计划。修改架构级行为前先读本文件。

## 1. 产品定位

Moltskin 是一个面向社媒运营和电商场景的开源指纹浏览器：

- 一个产品代码库
- 一套 Chromium 补丁
- 按平台构建和发布多个二进制产物
- 同系统画像优先：Windows 仿 Windows、macOS 仿 macOS、Linux 仿 Linux
- 跨系统画像只作为兼容性/测试能力，不承诺与宿主系统完全无痕

跨系统伪装仍会暴露字体、Emoji、语音、字体度量和系统字形回退差异。社媒/电商生产环境默认使用同系统画像。

## 2. 总体架构

```text
web/index.html, web/runtime.html, web/workbench.html
        │
        ▼
moltskin/services/core/main.py       FastAPI、环境 CRUD、导入导出、API
        ├── db.py                    SQLite schema、迁移、事务（纯 Moltskin Chromium 单内核）
        ├── launcher.py              启动、停止、状态回收、会话
        ├── profile_sqlite.py        浏览器退出后把 SQLite 预写日志（-wal）合并回数据库
        ├── chromium.py              Chromium 启动参数与能力校验
        ├── chromium_presets.py      一键生成自洽真实 Chromium 指纹画像
        ├── cdp.py                   零 Runtime.enable 隐身本地回环 CDP 客户端
        ├── proxy_bridge.py          每环境 asyncio 本地代理桥（HTTP/HTTPS/SOCKS5 认证）
        ├── proxy_checker.py         自研代理连通性与出口地区探测
        ├── workbench_location.py    离线 MaxMind MMDB 公网 IP 定位解析
        ├── secret_store.py          代理密码与便携 Cookie 本地加密
        ├── geoip.py                 出口国家到语言/时区映射与经纬度防关联微抖动
        ├── config.py                预设、路径、产物配置
        ├── observation.py           Chromium 启动采样实测
        ├── selftest.py              Chromium CreepJS 无头自检截图
        ├── platform_preview.py      Chromium 本地平台 UA-CH 预览
        └── ...
        │
        └── chromium/                自研 Chromium 补丁序列（0001..0031）、构建与能力探测
              ├── patches/0001..0031
              ├── native.py
              ├── build_linux.py
              └── ...

账号同步（服务器在私有仓库 tianzecn/moltskin-sync-server，只存密文）
moltskin/services/core/sync_crypto.py     客户端密钥派生与端对端加密
moltskin/services/core/cloud_account.py   登录、注册、恢复码、设备令牌与本机密钥保存
moltskin/services/core/cloud_snapshot.py  环境快照打包/解包（配置、Cookie、Local Storage/IndexedDB/OPFS、书签、浏览历史、扩展、账号凭证、分页；SQLite 连同 -wal/-journal）
moltskin/services/core/cloud_transfer.py  上传、下载、删除、租约与本机同步记录（cloud_profiles）
moltskin/services/core/cloud_autosync.py  自动同步：启动前取租约/拉新版，关闭后上传，后台每 5 分钟对账
moltskin/services/core/cloud_team.py      团队：创建/删除、成员与角色、环境分配（团队密钥封装给成员公钥）
moltskin/services/core/profile_credentials.py  快照里的账号密码、TOTP 与绑定的保险箱条目（换设备后用本机密钥重新加密）
moltskin/services/core/open_tabs.py       同步环境运行中记录打开的分页，下载后下次启动时还原
moltskin/services/core/team_access.py     团队「仅使用」环境的本机限制（禁止修改、导出、复制、删除）
moltskin/services/routers/cloud_sync.py   /api/v1/cloud/* 账号、设置、团队与手动同步接口
web/js/cloud-sync.js                      设置页账号卡片与环境详情「云端同步」
```

### 2.1 数据与配置

- SQLite 是唯一产品数据库。
- Chromium 环境字段目前包括：
  - 引擎、内核版本、UA
  - 网站首选语言、时区、启动窗口大小
  - 屏幕预设、平台预设、WebGL 显卡预设
  - 字体、媒体、定位、Canvas、WebGL 调试信息
  - Canvas/Audio 噪声
  - 硬件并发数/设备内存、硬件报告上限、渲染进程、JS 堆
- 导入导出格式当前为 **17**。
- 修改环境字段必须同步检查：
  1. `main.py` 模型
  2. `db.py` 新库 schema 和迁移
  3. 三处 `INSERT INTO profiles`
  4. duplicate
  5. import/export
  6. `PROFILE_FORMAT_VERSION`
  7. API 文档和测试

### 2.2 指纹能力

当前已实现的内核能力：

```text
moltskin-disable-local-font-access
moltskin-block-media-capture
moltskin-block-geolocation
moltskin-block-webgl-debug-info
moltskin-block-canvas-readback
moltskin-audio-noise
moltskin-canvas-noise
moltskin-limit-hardware-reporting
moltskin-locale
moltskin-hide-webdriver
moltskin-platform
moltskin-screen-metrics
moltskin-screen-avail
moltskin-speech-voices
moltskin-webgl-info
moltskin-webgl-params
moltskin-font-filter
moltskin-brand
moltskin-webgpu
moltskin-hardware-profile
moltskin-panel
moltskin-toolbar
moltskin-workbench-button
```

关键补丁：

| 补丁 | 能力 |
|---|---|
| `0009-hide-webdriver` | `navigator.webdriver` 始终为 false |
| `0010-screen-metrics` | 屏幕尺寸、色深、DPR |
| `0011-platform` | `navigator.platform`、UA、Client Hints |
| `0012-webgl-info` | 未遮蔽 WebGL 厂商/型号 |
| `0013-canvas-noise` | Canvas/WebGL 稳定像素噪声 |
| `0014-audio-noise` | 离线音频和解码音频噪声 |
| `0015-analyser-noise` | AnalyserNode 浮点/字节频域和时域噪声 |
| `0016-locale` | 网站语言同步 Intl/ICU 区域 |
| `0017-speech-voices` | 跨系统 Windows 画像的稳定语音列表 |
| `0018-screen-avail` | 独立 `availWidth`/`availHeight` |
| `0019-font-filter` | Windows 跨系统 CSS 字体白名单 |
| `0020-webgl-params` | Windows 跨系统 WebGL 参数/扩展画像 |
| `0021-font-api-filter` | `document.fonts.check` / `FontFace(local)` 过滤 |
| `0022-canvas-noise-stealth` | 跳过单像素读数探针 |
| `0023-workbench-toolbar` | 工具栏按钮打开当前会话工作台 |
| `0024-canvas-noise-hardening` | 纯色探针、putImageData 与跨 API 像素一致 |
| `0025-audio-noise-hardening` | 静音/直流保护与 Analyser Float/Byte 一致 |
| `0026-web-font-filter` | 保留远程 Web Font，只过滤本地系统字体 |
| `0027-chrome-brand-and-gpu-profile` | Chrome 品牌/Client Hints、WebGPU、WebGL2 画像 |
| `0028-hardware-and-anticorrelation` | 可配置硬件并发/内存与 Quota/Battery/Audio/MediaDevices 防关联 |
| `0029-webgl2-d3d11-and-speech-fix` | 补齐 D3D11 WebGL2 参数/扩展白名单并修复同系统语音串味 |
| `0027-chrome-brand-and-gpu-profile` | Chrome 品牌、WebGPU 与 WebGL2 画像 |
| `0028-hardware-and-anticorrelation` | 硬件参数、配额、电池、音频与设备防关联 |
| `0029-webgl2-d3d11-and-speech-fix` | Windows D3D11 WebGL2 参数/扩展对齐与本机语音修复 |
| `0030-cdp-stealth` | CDP 反检测隐身、自动化提示条屏蔽与 D3D11 HLSL 调试着色器 |
| `0031-geolocation-and-webrtc-ip` | 按代理经纬度自动拟真 Geolocation（绕过系统定位权限）与 WebRTC 公网 IP 替换 |

### 2.3 平台差异边界

Chromium 二进制本身必须按平台分别构建。产品代码不应复制成三套。

目标平台适配层：

```text
platforms/
  __init__.py
  base.py       统一接口
  macos.py      .app、Keychain、POSIX 进程、macOS 打包
  linux.py      chrome、POSIX 进程、tar/deb 打包
  windows.py    chrome.exe、Job Object、DPAPI、zip/安装器
```

统一接口至少包括：

- 查找 Chromium 可执行文件
- 启动进程
- 停止进程树
- 判断进程是否存活
- 时区传递
- 面板安装入口
- 打包/发布路径

现有代码中的 `sys.platform` 判断只能作为过渡，不应继续扩散到业务层。

## 3. 当前支持状态

| 项目 | macOS | Linux | Windows |
|---|---|---|---|
| Chromium 构建 | 已构建并实测 | 已构建并实测 | 脚本就绪，待本机编译 |
| 产品启动器 | 已支持 | 已支持 | 适配层已实现，待实机验收 |
| 面板/工具栏 | 已支持 | 已支持 | `0040-windows-support` 生成器就绪，待编译验证 |
| 同系统画像 | 支持 | 支持 | 适配层已实现，待编译验证 |
| 跨系统 Windows 画像 | 部分支持 | 部分支持 | 不适用 |

`platforms/windows.py` 已实现 `supports_chromium = True`，Windows 适配层包含 Win32 进程枚举、
`WM_CLOSE` 优雅退出、`lockfile` 独占检测与窗口置顶。是否可真正启动浏览器仍取决于本机是否
存在编译好的 `chrome.exe`（`MOLTSKIN_CHROMIUM_BINARY` 或打包目录）。

Windows 构建产物不能直接用于 macOS，macOS `.app` 也不能在 Windows 运行。

## 4. 当前阶段：Windows 移植落地

Windows 编译按 `WINDOWS_AGENT_GUIDE.md` 推进。宿主层、编译与打包均已完成，产物位于 `G:\chromium-baseline\src\out\Moltskin` 和 `dist/Moltskin-158.0.8127.88-Windows-x64/`：

- `platforms/windows.py`：Win32 进程/窗口/锁检测，`process_list` 走 PEB 命令行读取。
- `moltskin/services/core/window_manager.py`：Windows 环境按命令行找回 PID，平铺后置顶窗口。
- `moltskin/services/core/launcher.py`：前台窗口捕获、面板唤起与恢复的 `win32` 分支。
- `chromium/open_panel.py`：Windows 服务拉起（子进程自行绑定端口）、`panel.lock` 跨平台加锁。
- `chromium/windows_support.py`：生成 `chromium/patches/0040-windows-support.patch`。
- `chromium/build_windows.py`：按 39 个补丁逐个提交、导出 0040、`gn gen` + `autoninja`。
- `chromium/windows_bundle.py`：`dist/Moltskin-<version>-Windows-x64/` 便携包与启动脚本。
- `release/windows/launcher.cpp`：`Moltskin.exe` 双击入口，内置便携 Python 并打开控制面板。

便携包约定：

- 浏览器运行时放在 `Browser/`，不能叫 `Chromium/`：Windows 不区分大小写，会和 Python 包 `chromium/` 合并。
- `chrome.exe` 依赖同目录的 `<version>.manifest`（`chrome_elf.dll` 私有 SxS 程序集），打包必须带上。
- 启动器会给 `Browser/` 授予 `ALL APPLICATION PACKAGES` 读取权限，ZIP 解压后 AppContainer 沙箱才能启动内核。

Windows 时区：补丁 `0041-windows-timezone.patch` 在 ICU 初始化时读取 `TZ` 并 `adoptDefault`，per-window 时区与 macOS/Linux 一致；`test_chromium_region.py` 在 Windows 上通过。

剩余工作：Phase 4 实机冒烟（多窗口 Cookie、移动画像、宫格平铺、保险箱、清缓存保登录）。

### 4.1 P0：数据与生命周期

- [ ] SQLite 迁移幂等、可回滚、字段约束完整
- [ ] 所有 profile INSERT/UPDATE/duplicate/import/export 字段守恒
- [ ] 导入导出版本升级和旧版本兼容测试
- [ ] 启动预留、单实例锁、PID 复用、崩溃回收
- [ ] 停止 Chromium 时优雅退出并清理进程树
- [ ] 环境目录权限、符号链接、路径穿越防护
- [ ] 备份/恢复覆盖 Chromium 及 Camoufox 数据边界

### 4.2 P0：平台抽象

- [ ] 抽出 `platforms/base.py` 接口
- [ ] macOS/Linux 行为迁移到适配器，不改变现有行为
- [ ] 去掉业务层重复的 `sys.platform` 分支
- [ ] Windows 适配器只实现接口，不复制产品逻辑
- [ ] 为平台无关行为补单元测试

### 4.3 P0：网络与代理

- [ ] 代理密码不明文泄漏到日志/API
- [ ] 固定代理、WebRTC、DNS 的边界行为验收
- [ ] 代理地区、时区、语言的一致性提示
- [ ] 代理断开时禁止静默回退系统网络
- [ ] WebRTC 候选地址策略明确（当前仅非代理 UDP 限制，不等同地址替换）

### 4.4 P1：指纹一致性

- [ ] 同系统画像默认不启用跨系统字体/语音/WebGL 辅助项
- [ ] 屏幕工作区按平台区分（Windows/Linux 任务栏，macOS 菜单栏/Dock）
- [ ] 字体 API、Canvas、WebGL、Audio 的稳定性回归
- [ ] 文档明确说明跨系统 Emoji、字体度量、ClientRects 仍可能泄漏
- [ ] 所有噪声开关都有稳定性和可检测性测试

### 4.5 P1：工程与发布

- [ ] 单元测试与原生浏览器测试分层
- [ ] CI 在 macOS/Linux 上运行基础测试
- [ ] 发布产物带平台标识和校验和
- [ ] CHANGELOG、README、API 文档与行为同步
- [ ] 安全报告入口和依赖更新流程

## 5. Windows 阶段计划（后续）

Windows 不是“复制一份代码”，而是：

1. 同一 Chromium commit `0cefb18236a23db1ebb6b2bc040fbbaf8cbe759e`
2. 同一补丁系列 `0001..0022`
3. Windows x64 原生编译
4. 新增 `platforms/windows.py`
5. 新增 `chromium/build_windows.py`
6. 完整运行目录打包
7. Windows 实机验收

### 5.1 构建环境

- Windows 10/11 x64
- Visual Studio 2022，Desktop development with C++
- Windows 11 SDK
- depot_tools、Python 3、Git
- 推荐 32 GB 内存、8 核以上、100 GB 以上空闲磁盘
- 不建议依赖 GitHub 托管 runner 做完整 Chromium 构建；使用自托管 Windows runner 或专用机器

### 5.2 Windows 适配点

- `chrome.exe` 路径探测
- Job Object / `taskkill /T` 进程树管理
- Windows 时区传递和 Chromium 参数
- DPAPI 替代 Keychain
- 面板/工具栏补丁的 Windows 编译验证
- 安装器/快捷方式
- 完整运行目录打包（`chrome.exe`、DLL、PAK、locales、icudtl.dat 等）

### 5.3 Windows 发布产物

```text
Moltskin-Windows-x64.zip
```

包内是完整 Chromium 运行目录，不是只有 `chrome.exe`。

## 6. 构建与测试命令

### 普通单元测试

```bash
cd Moltskin
python -m pytest -q
```

### 原生 Chromium 回归

```bash
cd Moltskin
MOLTSKIN_TEST_NATIVE_BROWSERS=1 \
MOLTSKIN_CHROMIUM_BINARY="$HOME/chromium-baseline/src/out/MoltskinHardwarePrivacy/Chromium.app/Contents/MacOS/Chromium" \
python -m pytest -q
```

### 增量构建 Chromium

```bash
cd "$HOME/chromium-baseline/src"
export PATH="$HOME/depot_tools:$PATH"
autoninja -C out/Moltskin -j 12 chrome
```

### 验证补丁序列

```bash
cd Moltskin
python - <<'PY'
from pathlib import Path
from chromium.build_linux import apply_series, MODULE
apply_series(Path.home() / "chromium-baseline" / "src",
             sorted((MODULE / "patches").glob("*.patch")))
PY
```

## 7. Agent 工作约定

- 不创建 `mac/`、`windows/`、`linux/` 三套完整产品代码。
- 不按平台分叉 Git 分支。
- 平台差异只进入适配层、构建脚本、打包脚本和条件编译补丁。
- 修改产品字段时同时更新 DB、API、导入导出、UI、文档和测试。
- 修改内核行为时同时更新补丁、能力列表、启动器和真实浏览器回归。
- 跨系统能力默认不污染同系统画像。
- 不把生成的 Chromium 二进制提交进仓库。
- 大改动后运行单元测试和原生回归，并在最终回复中报告真实结果。
- Windows 编译按 `WINDOWS_AGENT_GUIDE.md` 执行，源码改动并回 `main`，不新建平台分支。
- 绝不暂存或提交本地未跟踪的 `HANDOFF.md`、`.env`、`chromium/.rebase.lock` 或 `data/`。

## 8. 标准发版、可复核原生验收与 Chromium 上游升级 SOP

### 8.1 当前内核与补丁基线

- 当前锁定上游：**Chromium Stable**（见 `chromium/upstream.json`，由 `chromium/verify_upstream.py` 校验 Gitiles 官方 tag 与 40 位 commit）。
- 补丁结构：**10 个正交 C++ 子系统补丁**（`chromium/patches/0001-*.patch` .. `0010-*.patch`，原 42 个增量补丁合并，每个上游文件最多被 1 个补丁修改）。
- 职责边界（文档与发布说明必须诚实准确，不得夸大）：
  - `0010-cdp-and-automation-stealth.patch` 仅在 C++ 层关闭 `AutomationControlled`（`navigator.webdriver`）与自动化提示栏；
  - 免 `Runtime.enable` 隔离世界 CDP 调度与拟人鼠标/击键/滚动位于 Python 控制层（`moltskin/services/core/cdp.py`），不是独立 C++ 输入栈；
  - GitHub Actions CI（`.github/workflows/ci.yml`）只跑 Ubuntu 离线门禁（Ruff `E9,F`、`compileall`、离线单测），**不包含**三端 Chromium 编译；原生编译与 101 项真机验收在本机执行并通过证据包公开。

### 8.2 发新版前必做检查（版本口径对齐）

在运行打包脚本前，必须先确认以下位置口径一致并提交推送至 `main`（确保 `repo_dirty=false`）：

1. `moltskin/__init__.py`：`__version__ = "X.Y.Z-beta"`
2. `NOTICE`：补丁数与 Chromium 版本号
3. `README.md`、`docs/i18n/README.zh-CN.md` 及全部 18 份多语言 `docs/i18n/README.<lang>.md`：
   - **禁止**在 GitHub Release 实际上传安装包之前提前放出会返回 404 的下载链接；
   - 诚实区分已发布预编译包版本与源码版本（例如 Windows 预编译包若仍为旧版，必须如实标注）；
   - 未正式发包的移动端（iOS/Android）不写入 README。
4. `chromium/README.md`、`chromium/fingerprint-coverage.md`、`chromium/UPSTREAM_SLA.md`：若升级了 Chromium 版本或补丁，必须同步更新。
5. 运行离线门禁并确保通过：
   ```bash
   uv tool run ruff check --select E9,F chromium moltskin tests
   uv run python -m compileall -q chromium moltskin tests
   MOLTSKIN_CHROMIUM_BINARY=/nonexistent uv run pytest -q
   ```

### 8.3 macOS 一键发版与可复核证据包（推荐）

只要本地 `out/Moltskin/Chromium.app` 已是当前 `chromium/upstream.json` 版本，**无需重新编译 Chromium**，直接执行：

```bash
# 本地干跑校验（构建 + 签名公证 + 101 项真机验收 + 生成证据包，不上传 GitHub）
./release/macos/publish_release.sh --dry-run

# 正式发布到 GitHub Releases（若已打包过可加 --skip-build 跳过重打 DMG）
./release/macos/publish_release.sh
```

该脚本自动串行执行以下不可手工跳过的证据链：
1. 校验 Git 工作区干净（无已跟踪未提交改动）并跑 Ruff + `compileall`；
2. 运行 `./release/macos/build_dmg.sh` 生成 Developer ID 签名并经 Apple 公证盖章的 `.dmg` 与 `.sha256`；
3. 运行 `spctl --assess` 校验 Gatekeeper 签名；
4. 直接对 **`dist/Moltskin.app/Contents/Resources/Moltskin Browser.app/Contents/MacOS/Chromium`**（即 DMG 内同一份二进制，而非其他本地缓存）运行 `chromium/run_native_acceptance.py`，强制校验：
   - `version == chromium/upstream.json`
   - 原生 C++ 能力探针 `>= 31`
   - `failed == 0`、`skipped == 0`、`passed >= 100`
   - 任何一项不满足均直接判 **`FAIL`** 并中止发布，禁止手工改为 PASS；
5. 自动归档原始证据包 `moltskin-evidence-v<VERSION>-macos-arm64.tar.gz`（含 `build-manifest.json`、`junit.xml`、`pytest.log`、`acceptance-report.json`、`acceptance-report.md`）并连同 `.dmg`、`.sha256` 一并上传至 GitHub Release；
6. 自动 `curl -sIL` 验证公网下载链接返回 `HTTP 200`（杜绝 404）。

### 8.4 Chromium 上游版本升级流程

- 巡检最新 Stable 版本（零费用、免 Key）：
  ```bash
  uv run python chromium/rebase_upstream.py check --channel stable --json
  ```
- 半自动隔离 Rebase（POSIX 文件锁防重入 + 单补丁临时分支 + 可选 `--ai-fix` 冲突文件白名单）：
  ```bash
  uv run python chromium/rebase_upstream.py rebase \
    --chromium-dir "$HOME/chromium-baseline/src" \
    --target-version <新版本> --target-ref <commit> --ai-fix
  ```
- 导出补丁并创建 Draft PR（**绝不直推 `main`**）：
  ```bash
  uv run python chromium/rebase_upstream.py export \
    --chromium-dir "$HOME/chromium-baseline/src" \
    --base-commit <commit> --target-version <新版本> --draft-pr
  ```
- 本机定时巡检脚本：`./chromium/schedule_rebase.sh` 与 `chromium/com.moltskin.chromium-rebase.plist.template`（API Key 仅放 gitignored `.env`，绝不入库）。

# Moltskin v0.13.0-beta — Windows x64 增量编译与发包交接指南

> **用途**：本文件用于将 macOS 主开发机上已完成的所有 `v0.12.0-beta → v0.13.0-beta` 改动同步交接给 **Windows x64 构建机**（当前仅有历史 `v0.9.x` / Chromium `158` 环境、无近期上下文），指导其完成 **Chromium `158 → 159.0.8154.59` 增量编译**、**新图标与 Python 依赖更新**、**便携版 `.zip` + 安装包 `Setup-x64.exe` 打包**、**独立内核包上传**及 **`v0.13.0-beta` 联合发版**。

---

## 1. 上下文同步：自 `v0.9` 以来仓库发生了哪些关键变化？

请先在 Windows 仓库根目录执行：

```powershell
git fetch origin
git checkout main
git pull --ff-only origin main
```

确认最新提交包含 `55879e3`（或更新）后，需要了解以下 6 项核心变化（**不要再用 `v0.9` 的旧假设操作**）：

1. **Chromium 上游已升级并重构补丁集**：
   - 目标版本已从 `158.0.8127.88` 锁定到 **`159.0.8154.59`**（`chromium/upstream.json`，commit `feb46ee808abee961e9321277b70b55697d3f8ad`）。
   - 早期 42 个增量补丁已合并为 **10 个正交子系统补丁**（`chromium/patches/0001-*.patch` ～ `0010-*.patch`，每个上游文件最多被 1 个补丁触碰）。
   - **重要**：`0002-moltskin-ui-panel-and-branding.patch` 已内置 `BUILDFLAG(IS_WIN)` 宏守卫，不再需要单独生成 `0040-windows-support.patch`（`build_windows.py` 中的 `windows_support.apply()` 会自动检测为已生效并跳过）。
2. **品牌图标已全新重绘**：
   - `web/browser-icon.svg` 与 `web/logo-browser.png` 已更新为极简深翡翠绿（`#176251`）变色龙环抱地球的图标。
   - **打包前必须用 `web/logo-browser.png` 重新生成 `release/windows/moltskin.ico`**，否则 `Moltskin.exe` 和安装程序仍会显示 `v0.9` 的旧图标。
3. **前端已完全模块化 + 严格 CSP**：
   - `web/index.html` 已拆分为 `web/styles/*.css`、`web/js/*.js` 与 19 种按需加载的 `web/i18n/{lang}.json`，请确保 `windows_bundle.py` 打包的是 `git pull` 后的最新 `web/` 目录。
4. **纯 `asyncio` 隐身 CDP 传输层**：
   - 新增 `moltskin/services/core/cdp_async.py`，`page_control.py` 17 个页面控制路由全部改为 `async def` 非阻塞协程，支持 20–60+ 窗口并发群控不卡线程池。
5. **12 平台 41 动作 CLI 中枢 + Agent 安全加固**：
   - 新增 `moltskin/site_cli.py`（带 Tier 1 代理 OPSEC 保护与 Tier 2 标签页复用防旧 DOM 竞态）、`docs/cli-reference.md`、`docs/platform-cli-benchmark.md`。
   - 新增 Chromium 159 真机指纹实测报告 `docs/fingerprint-verification-report.md`（BrowserScan `100%`、CreepJS `0% headless / 0% stealth`）。
6. **便携 Python 依赖可能有增量**：
   - 发包前必须对便携 Python 目录（例如 `C:\portable-python-3.12`）重新执行 `pip install -r requirements.txt --upgrade`。

---

## 2. 第一步：Chromium `158 → 159.0.8154.59` 增量同步与编译

> **核心原则：绝对不要删除现有的 `src\out\Moltskin` 目录！**
> 保留 `out\Moltskin` 可以复用 `158` 已编译的大量未变更 `.obj` / `third_party` 目标文件，把 3–6 小时的全量编译压缩到 **30–90 分钟增量编译**。

假设你的 Chromium 源码树在 `C:\chromium-baseline`（若在 `G:\chromium-baseline` 请自行替换路径），在 **VS 2022 x64 Native Tools / Developer PowerShell**（确保 `depot_tools` 在 `PATH` 最前面）中执行：

### 2.1 清理旧的 `0.9` 时代 158 补丁提交（保留 `out/` 编译缓存）

```powershell
cd C:\chromium-baseline\src

# 查看当前 HEAD，确认自己在旧的 158 补丁分支上
git status --short
git log -n 3 --oneline

# 放弃工作区脏改动，但绝对保留 out/ 目录（不要运行 git clean -fdx！）
git checkout -- .
git clean -fd -e out/

# 仅拉取目标 commit（浅拉取，省流量省时间）
git fetch origin feb46ee808abee961e9321277b70b55697d3f8ad --depth=1
git checkout --force FETCH_HEAD
```

### 2.2 增量同步第三方依赖与 hooks

```powershell
cd C:\chromium-baseline
gclient.bat sync --no-history --revision src@feb46ee808abee961e9321277b70b55697d3f8ad
```

确认同步后的 `src` 精确停在目标 commit：

```powershell
git -C C:\chromium-baseline\src rev-parse HEAD
# 必须输出：feb46ee808abee961e9321277b70b55697d3f8ad
```

### 2.3 打入 10 组正交补丁并执行增量编译

回到 Moltskin 仓库根目录：

```powershell
cd <Moltskin仓库路径>

# --prepared 会跳过重复 gclient sync，自动依次打入 0001..0010 补丁、检查 args.windows.gn、
# 运行 gn gen + autoninja 增量编译 chrome.exe，并自动探针校验 159.0.8154.59 与全部桌面能力
python chromium\build_windows.py C:\chromium-baseline --prepared --jobs 12
```

> **常见排查提示**：
> - 如果 `build_windows.py` 提示 `Build settings differ at ...\out\Moltskin\args.gn`：对比 `out\Moltskin\args.gn` 与仓库的 `chromium\args.windows.gn`，确认无误后覆盖为仓库版本即可（无需删 `out\Moltskin` 其他文件）。
> - 如果 `0001..0010` 某个补丁在 Windows 报 CRLF 换行问题：确认 `git config --global core.autocrlf false`，重新 `git checkout -- chromium/patches/` 后重试。
> - 如果编译中途因内存不足（OOM）中断：把 `--jobs` 从 `12` 调低到 `6` 或 `8` 重新执行同一条命令即可无缝断点续编。
> - 编译成功标志：终端打印 `Verified Moltskin Chromium 159.0.8154.59` 以及 `chrome.exe` 路径。

---

## 3. 第二步：更新新版 Windows 图标与便携 Python 依赖

### 3.1 从最新 `web/logo-browser.png` 重新生成 `release/windows/moltskin.ico`

```powershell
cd <Moltskin仓库路径>
python -c "from PIL import Image; img = Image.open('web/logo-browser.png').convert('RGBA'); img.save('release/windows/moltskin.ico', format='ICO', sizes=[(16,16),(24,24),(32,32),(48,48),(64,64),(128,128),(256,256)])"
```

（若本机 Python 未装 Pillow，先 `pip install pillow`。）

### 3.2 升级便携 Python 目录中的依赖

假设便携 Python 在 `C:\portable-python-3.12`：

```powershell
C:\portable-python-3.12\python.exe -m pip install --upgrade -r requirements.txt
```

### 3.3 确认版本号对齐 `0.13.0-beta`

检查 `moltskin/__init__.py` 中的 `__version__`：
- 如果尚未从 `0.12.0-beta` 改为 `0.13.0-beta`，打包时请显式传入 `-Version "0.13.0-beta"`（并在发版前统一提交版本号变更）。

---

## 4. 第三步：一键打包 Windows x64 便携版 + 安装程序

在 **VS 2022 x64 Developer PowerShell**（需要 `rc.exe`、`cl.exe`，以及可选的 Inno Setup 6 `ISCC.exe`）中执行：

```powershell
cd <Moltskin仓库路径>

.\release\windows\build_release.ps1 `
    -RuntimeDir C:\chromium-baseline\src\out\Moltskin `
    -PythonDir C:\portable-python-3.12 `
    -Version "0.13.0-beta"
```

脚本会自动完成以下 5 步并在 `dist\` 下产出：
1. 编译带新图标与 HiDPI 清单的 `Moltskin.exe` 原生启动器；
2. 组装 `dist\Moltskin-0.13.0-beta-Windows-x64\`（含 `Browser\chrome.exe`、全部 DLL/PAK/manifest/locales、最新 `web/` 与 `moltskin/`、`python/`）；
3. 压缩便携包 `dist\Moltskin-0.13.0-beta-Windows-x64.zip`；
4. 若本机装了 Inno Setup 6，自动生成安装程序 `dist\Moltskin-0.13.0-beta-Setup-x64.exe`；
5. 生成 `dist\SHA256SUMS.txt`。

> **代码签名（如有证书）**：如果 Windows 构建机配置了代码签名证书，请在压缩 `.zip` 和编译 `Setup.exe` 之前对 `Moltskin.exe`、`Browser\chrome.exe`、`Browser\chrome.dll` 签名，并在生成后对 `Moltskin-0.13.0-beta-Setup-x64.exe` 签名，然后重新计算 `SHA256SUMS.txt`。若暂无证书，保持与 `v0.9` 一致并在 Release Notes 中如实标注未签名。

---

## 5. 第四步：打包 Windows 独立内核包（补齐多内核目录）

为了让 Windows 用户也能在面板「内核管理」中一键下载/切换 Chromium `159.0.8154.59` 独立内核，请把 `dist\Moltskin-0.13.0-beta-Windows-x64\Browser` 单独压一个独立内核包：

```powershell
cd <Moltskin仓库路径>
$KernelZip = "dist\moltskin-kernel-159.0.8154.59-windows-x64.zip"
if (Test-Path $KernelZip) { Remove-Item -Force $KernelZip }
Compress-Archive -Path "dist\Moltskin-0.13.0-beta-Windows-x64\Browser\*" -DestinationPath $KernelZip -CompressionLevel Optimal
$KernelHash = (Get-FileHash -Algorithm SHA256 -Path $KernelZip).Hash.ToLowerInvariant()
$KernelSizeMB = [math]::Round((Get-Item $KernelZip).Length / 1MB)
Write-Host "SHA256: $KernelHash | Size: ${KernelSizeMB} MB"
```

将独立内核包上传到 `chromium-kernels` Release，并回填 `chromium/kernels_catalog.json` 中 `159.0.8154.59` → `downloads.windows_x64` 的 `url`、`sha256`、`size_mb`：

```powershell
gh release upload chromium-kernels dist\moltskin-kernel-159.0.8154.59-windows-x64.zip --clobber
```

---

## 6. 第五步：Windows 真机冒烟验收清单（发包前必做）

解压 `dist\Moltskin-0.13.0-beta-Windows-x64.zip` 到一个干净目录（例如 `C:\MoltskinTest`），双击 `Moltskin.exe` 逐项验证：

- [ ] **面板与图标**：任务栏和窗口显示全新深翡翠绿变色龙图标，面板正常打开且无控制台报错 / CSP 报错。
- [ ] **内核版本与探针**：新建一个 Windows 窗口并启动，地址栏访问 `chrome://version`，确认版本为 **`159.0.8154.59`**。
- [ ] **指纹检测实测**：在该窗口打开 `https://www.browserscan.net/` 与 `https://abrahamjuliot.github.io/creepjs/`：
  - BrowserScan 评分应为 `100%`（`Bot Detection: No`），`navigator.webdriver === false`。
  - 截图保存（可用于补充 Windows 真机验证报告）。
- [ ] **异步 CDP 与 CLI 验证**：在终端运行：
  ```powershell
  python -m moltskin.browser_cli site hn top --limit 5 --format table
  python -m moltskin.browser_cli site youtube search "AI agent" --limit 5 --format table
  ```
  确认能正常复用/启动窗口并返回结构化结果。
- [ ] **代理隔离与关闭**：绑定一个本地/远程代理测试窗口可正常出网且无直连泄漏；关闭面板后无僵尸 `chrome.exe` / `pythonw.exe` 进程残留。
- [ ] **安装程序验证**（如生成了 `Setup-x64.exe`）：安装、启动、卸载流程走通。

---

## 7. 第六步：提交变更与上传 `v0.13.0-beta` Release 产物

### 7.1 提交 Windows 侧变更回 `main`

仅提交以下必要文件（**切勿提交 `dist/`、`data/`、`.venv/` 或本地日志**）：

```powershell
cd <Moltskin仓库路径>
git status -s
git add release/windows/moltskin.ico chromium/kernels_catalog.json
# 如有 Windows 侧代码修复，一并 add 并确保 ruff + pytest 通过
git commit -m "chore(windows): refresh icon and register Chromium 159 windows-x64 kernel for v0.13.0-beta"
git push origin main
```

### 7.2 上传 Windows 产物到 `v0.13.0-beta` Release

- **如果 `v0.13.0-beta` Release 已由 macOS 端创建**：直接追加上传 Windows 产物：

```powershell
gh release upload v0.13.0-beta `
    dist\Moltskin-0.13.0-beta-Windows-x64.zip `
    dist\Moltskin-0.13.0-beta-Setup-x64.exe `
    dist\SHA256SUMS.txt `
    --clobber
```

  （注意：如果 macOS 端也上传了 `SHA256SUMS.txt`，建议把 Windows 校验文件重命名为 `Moltskin-0.13.0-beta-Windows-x64.sha256` 再上传，避免互相覆盖！）

```powershell
Copy-Item dist\SHA256SUMS.txt dist\Moltskin-0.13.0-beta-Windows-x64.sha256
gh release upload v0.13.0-beta `
    dist\Moltskin-0.13.0-beta-Windows-x64.zip `
    dist\Moltskin-0.13.0-beta-Setup-x64.exe `
    dist\Moltskin-0.13.0-beta-Windows-x64.sha256 `
    --clobber
```

- **如果 `v0.13.0-beta` 尚未创建**：先保留在 `dist\`，通知 macOS 端一起打 tag `v0.13.0-beta` 创建 Pre-release，然后双方分别上传 macOS `.dmg` 与 Windows `.zip` / `Setup-x64.exe`。

---

## 8. 最终交付物核对表（Windows 端）

| 产物 | 目标 Release | 说明 |
| :--- | :--- | :--- |
| `Moltskin-0.13.0-beta-Windows-x64.zip` | `v0.13.0-beta` | 免安装便携版（含 Chromium 159 + 便携 Python + `Moltskin.exe`） |
| `Moltskin-0.13.0-beta-Setup-x64.exe` | `v0.13.0-beta` | Inno Setup 6 安装程序（可选但强烈建议） |
| `Moltskin-0.13.0-beta-Windows-x64.sha256` | `v0.13.0-beta` | Windows 产物 SHA256 校验文件 |
| `moltskin-kernel-159.0.8154.59-windows-x64.zip` | `chromium-kernels` | 独立内核包（并回填 `chromium/kernels_catalog.json`） |
| `release/windows/moltskin.ico` | `main` 分支 | 由新版 `web/logo-browser.png` 生成 |

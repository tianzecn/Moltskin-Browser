# Moltskin Windows x64 交接指南：产品重打包 + Chromium 156 (ES) 内核编译与发布

> **用途**：本文件用于交接给 **Windows x64 构建机**（当前已具备 `Chromium 159.0.8154.59` 编译环境与新版图标），完成两件事：
> 1. **产品功能同步重打包（~2 分钟，无需重编 159 内核）**：拉取 `main` 最新产品功能与 UI/Agent 逻辑，直接复用已有 `out\Moltskin`（`159.0.8154.59`）重新打包 Windows 便携版 `.zip` 与安装程序 `Setup-x64.exe`。
> 2. **补齐 Windows `Chromium 156.0.8078.129`（企业扩展稳定版 ES）独立内核**：编译并打包 `moltskin-kernel-156.0.8078.129-windows-x64.zip`，上传至 GitHub `chromium-kernels` Release，回填 `chromium/kernels_catalog.json`，实现 Windows 端 `159 / 158 / 156` 三大内核全部齐备。

---

## 0. 当前内核与代码状态总览

| 平台 | `159.0.8154.59` (最新稳定版) | `158.0.8127.88` (N-1 稳定版) | `156.0.8078.129` (企业扩展版 ES) |
| :--- | :---: | :---: | :---: |
| **macOS arm64** | 已发布 | 已发布 | 已发布 |
| **Windows x64** | 已发布（已内置） | 已发布（已从 `v0.9.0-beta.2` 提取上线） | **待本次编译发布** |

### 自 `622e518`（上次 Windows 159 发包）以来 `main` 新增的产品功能与逻辑更新

以下改动均为 **Python 后端 + 前端 UI 变更**，**未改动 `chromium/upstream.json`、`chromium/patches/` 和 `requirements.txt`**：

1. **窗口与所属模块体系升级**：
   - 取消独立「分组」页，改为窗口支持多选 `所属模块`（`社媒运营 / AI 网页矩阵 / 跨境电商 / 数据采集`），并在各子模块自动预置常用模板窗口。
   - 支持**拖拽表格行调整窗口序号**（`sort_order` 持久化）。
   - `自定义网站` / `企业邮箱` 账号支持自定义网站 URL 并同步凭证库。
   - 移除「浏览器窗口」顶栏冗余的 `窗口排列 / 同步器 / 书签预设` 按钮。
2. **数据采集窗口与权限重构**：
   - 自动初始化默认无账号纯净 `数据采集` 窗口；支持将任意窗口设为 `作为默认且允许完全使用`（`policy="default"`）。
   - `采集窗口` 页面使用原生组件重构默认采集窗口展示，并常驻 `+ 新建采集窗口` 按钮。
3. **AI Agent 拖拽联动、现场截图与多格式导出**：
   - 支持从左侧把 **CLI 端点卡片** 或 **任意窗口行** 直接拖拽到右侧 Agent 对话框，并自动注入上下文消除代词歧义。
   - 所有浏览器采集均自动捕获对应抓取标签页的实时高清截图，结果卡片支持 `表格预览 / 现场截图 / JSON` 三视图切换与大图灯箱。
   - 新增纯 Python 多格式数据导出（`.xlsx` / `.csv` / `.json` / `.md`），并新增 `export_data_table`、`create_profile` Agent 工具及 0 条数据三选项诊断引导。
4. **全局导航统一与一键检查更新**：
   - 5 个工作区底部统一为 `代理 IP → 时间片与内存池 → 定时任务 → 操作日志 → 设置`。
   - 侧边栏底部新增 **`检查更新`** 按钮与 `GET /api/v1/system/update-check` 接口（通过 GitHub `releases.atom` 检测新版本，避免未认证 API 60 次/小时限流）。
5. **版本校验兼容**：
   - `chromium.check_profile_version` 兼容 3 段式 beta 版本号（如 `158.0.1-beta.41`）。

> **重要执行顺序提醒**：
> **请务必先执行「任务 1（产品重打包）」，再执行「任务 2（编译 156 内核）」！**
> 原因：任务 1 可直接复用你现有 `C:\chromium-baseline\src\out\Moltskin` 里的 `159.0.8154.59` 二进制，2 分钟即可产出最新 Windows 安装包；若先切源码编 `156` 再打产品包，会导致需要切回 `159` 才能打应用包。

---

## 1. 任务 1：拉取最新代码并重新打包 Windows 产品版（无需重编 159）

在 **VS 2022 x64 Developer PowerShell** 中执行：

### 1.1 拉取最新 `main` 代码

```powershell
cd <Moltskin仓库路径>
git fetch origin
git checkout main
git pull --ff-only origin main
git log -n 5 --oneline
```

确认最新提交包含 `e52d55e`（或更新）。

### 1.2 确认便携 Python 依赖为最新

```powershell
C:\portable-python-3.12\python.exe -m pip install --upgrade -r requirements.txt
```

### 1.3 直接复用现有 `159.0.8154.59` 产物重新打包应用

确认 `C:\chromium-baseline\src\out\Moltskin\chrome.exe` 仍为 `159.0.8154.59`：

```powershell
cd <Moltskin仓库路径>
python -c "from chromium import native; print(native.probe_capabilities(r'C:\chromium-baseline\src\out\Moltskin\chrome.exe')[:2])"
# 应输出包含：'159.0.8154.59'
```

执行一键打包脚本（若计划发新版本如 `0.13.1-beta` 请替换 `-Version`，否则沿用 `0.13.0-beta`）：

```powershell
.\release\windows\build_release.ps1 `
    -RuntimeDir C:\chromium-baseline\src\out\Moltskin `
    -PythonDir C:\portable-python-3.12 `
    -Version "0.13.0-beta"
```

产出位于 `dist\`：
- `dist\Moltskin-0.13.0-beta-Windows-x64.zip`
- `dist\Moltskin-0.13.0-beta-Setup-x64.exe`（若本机装有 Inno Setup 6）
- `dist\SHA256SUMS.txt`

> **必做备份（只需 5 秒）**：打包完成后，把 `159` 运行时目录备份出来，后续任务 2 就可以放心**直接复用 `out\Moltskin` 的 Ninja 编译缓存**来增量编译 `156`，不需要重编 `159` 也能随时再打 `159` 产品包：
>
> ```powershell
> Copy-Item -Recurse -Force "dist\Moltskin-0.13.0-beta-Windows-x64\Browser" "C:\moltskin-159-runtime-backup"
> ```
>
> （即使以后换机器或没留备份，也可以直接从 `chromium-kernels` Release 下载 `moltskin-kernel-159.0.8154.59-windows-x64.zip` 解压作为 `-RuntimeDir` 打包。）

---

## 2. 任务 2：增量编译并发布 Windows x64 `Chromium 156.0.8078.129`（ES）独立内核

> **核心提速原则：直接复用现有的 `out\Moltskin` 编译缓存（不要删 `out\Moltskin`，也不要新建空 `out` 目录）！**
> `chromium/args.windows.gn` 未启用 `sccache`，Windows 端依赖 Ninja 在同一个 `out\Moltskin` 目录下的 `.obj` / `third_party` 增量缓存。复用 `out\Moltskin` 可以保留大量未变更目标文件，把 3–6 小时全量编译压缩到 **30–90 分钟增量编译**。
> （因为 `chromium/upstream.json` 当前锁定在 `159.0.8154.59`，不能直接跑 `build_windows.py`，请按下方命令手动切换至 `156.0.8078.129` 的 commit `1a2e4e6fe632976b81792a677a258fff32de7c05`。）

### 2.1 切换 Chromium 源码树到 `156.0.8078.129` 并同步依赖

在 **VS 2022 x64 Developer PowerShell**（确保 `depot_tools` 在 `PATH` 最前面）中执行：

```powershell
cd C:\chromium-baseline\src

# 清理 159 的补丁工作区改动，但务必保留 out/ 目录（切勿运行 git clean -fdx！）
git checkout -- .
git clean -fd -e out/

# 浅拉取 156.0.8078.129 目标 commit
git fetch origin 1a2e4e6fe632976b81792a677a258fff32de7c05 --depth=1
git checkout --force FETCH_HEAD

# 同步第三方依赖与 hooks
cd C:\chromium-baseline
gclient.bat sync --no-history --revision src@1a2e4e6fe632976b81792a677a258fff32de7c05

# 校验 HEAD 精确停在 156.0.8078.129
git -C C:\chromium-baseline\src rev-parse HEAD
# 必须输出：1a2e4e6fe632976b81792a677a258fff32de7c05
```

### 2.2 按序打入 Moltskin 10 组正交 C++ 补丁

回到 Moltskin 仓库根目录，依次将 `chromium\patches\0001-*.patch` ～ `0010-*.patch` 打入 `C:\chromium-baseline\src`：

```powershell
$RepoRoot = "<Moltskin仓库路径>"
$ChromiumSrc = "C:\chromium-baseline\src"

Get-ChildItem "$RepoRoot\chromium\patches\*.patch" | Sort-Object Name | ForEach-Object {
    $patch = $_.FullName
    Write-Host "Applying $($_.Name)..." -ForegroundColor Cyan
    git -C $ChromiumSrc apply --index --whitespace=nowarn $patch
    if ($LASTEXITCODE -ne 0) {
        Write-Host "Direct apply failed, retrying with --3way for $($_.Name)..." -ForegroundColor Yellow
        git -C $ChromiumSrc apply --3way --index --whitespace=nowarn $patch
        if ($LASTEXITCODE -ne 0) {
            throw "Patch $($_.Name) has conflicts on Chromium 156; resolve manually in $ChromiumSrc before continuing."
        }
    }
    git -C $ChromiumSrc commit --allow-empty-message -m "Apply $($_.BaseName)" | Out-Null
}

# 检查 Windows 宏守卫（0002 补丁已内置 IS_WIN，通常会输出 0 处修改）
python -c "import sys; sys.path.insert(0, r'$RepoRoot'); from chromium import windows_support; print(windows_support.apply(r'$ChromiumSrc'))"
```

> **若某个补丁在 `156` 上报 minor context conflict**：
> - 先检查 `git config --global core.autocrlf false` 避免 CRLF 冲突。
> - 绝大多数差异仅出现在 `156 → 159` 之间的邻近行，按 `git diff` 手动解冲突后 `git add` + `git commit`，继续下一个补丁即可。

### 2.3 复用 `out\Moltskin` 缓存增量编译 `chrome.exe`

```powershell
$OutDir = "C:\chromium-baseline\src\out\Moltskin"

# 清理残留的 159.x.manifest，避免稍后打包时把旧版本 manifest 一并打进 156 内核包
Remove-Item -Force -ErrorAction SilentlyContinue "$OutDir\*.manifest"

# 确保 args.gn 与仓库一致（不删 out\Moltskin 里的 .obj 缓存）
Copy-Item -Force "<Moltskin仓库路径>\chromium\args.windows.gn" "$OutDir\args.gn"

cd C:\chromium-baseline\src
gn.bat gen out\Moltskin
autoninja.bat -C out\Moltskin -j 12 chrome
```

> 若内存吃紧（OOM），将 `-j 12` 调低为 `-j 6` 或 `-j 8` 重新执行 `autoninja.bat` 即可断点续编。

### 2.4 校验 `156.0.8078.129` 版本号与全部原生指纹能力

```powershell
cd <Moltskin仓库路径>
python -c "
from chromium import native
binary, ver, caps = native.probe_capabilities(r'C:\chromium-baseline\src\out\Moltskin\chrome.exe')
missing = native.DESKTOP_CAPABILITIES - caps
print('Binary:', binary)
print('Version:', ver)
print('Capabilities:', len(caps), 'Missing:', sorted(missing))
assert ver == '156.0.8078.129', f'Unexpected version: {ver}'
assert not missing, f'Missing capabilities: {missing}'
print('OK: Moltskin Chromium 156.0.8078.129 verified!')
"
```

必须看到 `OK: Moltskin Chromium 156.0.8078.129 verified!` 且 `Missing: []`。

### 2.5 打包独立内核包 `moltskin-kernel-156.0.8078.129-windows-x64.zip`

> **目录结构要求**：压缩包内顶层必须为 `Browser/`（即 `Browser/chrome.exe`、`Browser/chrome.dll`、`Browser/156.0.8078.129.manifest`、`Browser/locales/*.pak` 等），不含 `.pdb` 等构建临时文件，与 `kernel_manager.py` 的 `_find_extracted_binary` 及 `158` 内核包 100% 一致。

直接运行以下 Python 脚本即可精准提取运行时文件、压缩并计算 `SHA-256` 与 `size_mb`：

```powershell
cd <Moltskin仓库路径>
python - <<'PY'
import hashlib, os, zipfile
from pathlib import Path
from chromium import windows_bundle

runtime_dir = Path(r"C:\chromium-baseline\src\out\Moltskin")
out_zip = Path("dist/moltskin-kernel-156.0.8078.129-windows-x64.zip")
out_zip.parent.mkdir(parents=True, exist_ok=True)
if out_zip.exists():
    out_zip.unlink()

files = [
    f for f in windows_bundle.runtime_files(runtime_dir)
    if not (f.suffix == ".manifest" and f.name != "156.0.8078.129.manifest")
]
with zipfile.ZipFile(out_zip, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
    for f in files:
        rel = f.relative_to(runtime_dir).as_posix()
        zf.write(f, arcname=f"Browser/{rel}")

size = out_zip.stat().st_size
h = hashlib.sha256()
with out_zip.open("rb") as fp:
    for chunk in iter(lambda: fp.read(1024 * 1024), b""):
        h.update(chunk)

print(f"Packed {len(files)} files -> {out_zip}")
print(f"Size: {size} bytes ({round(size / (1024 * 1024))} MB)")
print(f"SHA256: {h.hexdigest()}")
PY
```

### 2.6 上传内核包到 `chromium-kernels` Release 并更新目录清单

```powershell
cd <Moltskin仓库路径>
gh release upload chromium-kernels `
    dist\moltskin-kernel-156.0.8078.129-windows-x64.zip `
    --repo yushui2022/Moltskin-Browser `
    --clobber
```

然后编辑 `chromium/kernels_catalog.json`，将 `156.0.8078.129` → `downloads.windows_x64` 更新为上一步输出的 `sha256` 和 `size_mb`：

```json
        "windows_x64": {
          "url": "https://github.com/yushui2022/Moltskin-Browser/releases/download/chromium-kernels/moltskin-kernel-156.0.8078.129-windows-x64.zip",
          "sha256": "<替换为上一步输出的64位小写SHA256>",
          "size_mb": 190
        },
```

校验测试并提交推送 `main`：

```powershell
cd <Moltskin仓库路径>
pytest -q tests/test_kernel_manager.py
git status -s
git add chromium/kernels_catalog.json
git commit -m "chore(kernels): publish Windows x64 Chromium 156.0.8078.129 (ES) kernel"
git push origin main
```

---

## 3. 任务 3：Windows 真机冒烟验收清单

解压任务 1 产出的 `dist\Moltskin-0.13.0-beta-Windows-x64.zip` 到干净目录（例如 `C:\MoltskinTest`），双击 `Moltskin.exe` 验证：

- [ ] **最新产品功能**：
  - 侧边栏底部能看到 **`检查更新`** 按钮，点击可正常返回最新版本信息（无 403 限流报错）。
  - 5 个工作区底部统一显示 `代理 IP / 时间片与内存池 / 定时任务 / 操作日志 / 设置`。
  - 「浏览器窗口」顶栏已移除 `窗口排列 / 同步器 / 书签预设`；窗口行支持拖拽排序、多选 `所属模块`。
  - 「采集窗口」页默认 `数据采集` 窗口正常展示；从左侧拖拽窗口或 CLI 端点到右侧 Agent 对话框可触发抓取并展示 `表格预览 / 现场截图 / JSON` 与 `.xlsx/.csv/.json/.md` 导出。
- [ ] **三内核齐备验证**（在「设置 → 浏览器内核」中）：
  - `159.0.8154.59` 显示 **已内置**（默认主力）。
  - `158.0.8127.88` 显示 **下载安装**，点击可自动下载、校验 SHA-256 并安装成功。
  - `156.0.8078.129` 显示 **下载安装**，点击可自动下载、校验 SHA-256 并安装成功；新建窗口选择 `156.0.8078.129` 启动，访问 `chrome://version` 确认为 `156.0.8078.129`。

---

## 4. 最终交付物核对表

| 产物 | 目标位置 | 说明 |
| :--- | :--- | :--- |
| `Moltskin-0.13.0-beta-Windows-x64.zip` | 产品 Release（如 `v0.13.0-beta` / 新版本） | 包含最新产品功能 + 内置 `159.0.8154.59` 便携版 |
| `Moltskin-0.13.0-beta-Setup-x64.exe` | 产品 Release | Inno Setup 6 安装程序（可选） |
| `moltskin-kernel-156.0.8078.129-windows-x64.zip` | `chromium-kernels` Release | Windows x64 `156` (ES) 独立内核包（顶层 `Browser/`） |
| `chromium/kernels_catalog.json` | `main` 分支 | 已回填 `156` Windows `url / sha256 / size_mb` |

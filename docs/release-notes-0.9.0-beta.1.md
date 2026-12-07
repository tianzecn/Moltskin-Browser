# Moltskin 0.9.0-beta.1 公测版（macOS Apple Silicon）

> **首个 Beta 里程碑版本（`v0.9.0-beta.1`）**
>
> 自研 **Moltskin Chromium `158.0.8127.88`** 内核（完整内置 `0001`–`0036` 共 36 项 C++ 根级隐私与硬件防关联补丁）、60fps 零跳前二进制 WebSocket 内嵌四宫格实时同屏墙、支持 9 大主流与自定义兼容接口的多厂商真并发 AI 编排中控与 57 工具无痕 MCP 全量就绪。

![Moltskin v0.9.0-beta.1 全景展示](https://raw.githubusercontent.com/yushui2022/Moltskin/main/docs/screenshots/product-showcase.png)

## 安装包下载与校验

- **安装包**：`Moltskin-0.9.0-beta.1-macOS-arm64.zip`（188 MB，内置完整自研 `Moltskin Browser.app` 内核包，零外部浏览器依赖）
- **SHA-256**：`8d3ec2feac458b572dcc76fdfd866ba634d34262f58d006a1f245298b4aefda8`
- **校验附件**：`Moltskin-0.9.0-beta.1-macOS-arm64.zip.sha256`

```bash
shasum -a 256 -c Moltskin-0.9.0-beta.1-macOS-arm64.zip.sha256
```

## 适用环境

- macOS 14 Sonoma 及以上
- Apple Silicon（M1 / M2 / M3 / M4，`arm64`）
- Python 3.10+（首次运行 `Setup.command` 自动初始化本地 `.venv`）

## 快速安装与启动

1. 解压 `Moltskin-0.9.0-beta.1-macOS-arm64.zip`，建议将文件夹移至固定位置（例如 `~/Applications/Moltskin`）。
2. 首次运行右键 **`Setup.command`** → **打开**，自动创建本地虚拟环境并安装轻量依赖。
3. 双击 **`Start Moltskin.command`** 打开独立 **`Moltskin`** 桌面工作台（首次启动自动初始化 8 路跨平台矩阵环境模板与独立 Persona 记忆）。
4. 可选：双击 **`Install Moltskin.command`** 将 `Moltskin.app` 启动器安装至 `~/Applications`。

若首次运行遇到 macOS Gatekeeper 未公证拦截，执行一次清理隔离属性即可：

```bash
xattr -dr com.apple.quarantine "/你的路径/Moltskin-0.9.0-beta.1-macOS-arm64"
```

---

## v0.9.0-beta.1 核心升级亮点

### 1. 零跳前 60fps 内嵌二进制实时视口与 2×2 四宫格同屏墙（`live_view.py`）
- **后台静默保帧不抢焦点**：启动或由 AI 操控多个浏览器窗口时，外部浏览器窗口全程静默留在后台（`panel_dock_shim.m` Dock 隔离组件 + `--disable-backgrounding-occluded-windows` 保持遮挡窗口合成器 60fps 渲染），绝不弹窗抢占当前桌面焦点。
- **二进制 WebSocket 低延迟同屏墙与大屏一键接管**：右侧中控自动按窗口序号挂载 2×2 四宫格实时画面并同步渲染真实 AI 指针；点击任意窗口的 **「内嵌操控 / 接管操控」** 即可在控制台大屏直接完成鼠标点击、滚轮滑动、标签页切换与中文输入法扫码登录。

### 2. 多厂商 API 与多窗口真并发 AI 编排中控（`agent.py`）
- **全厂商模型接口与独立加密密钥库**：除官方 DeepSeek V4.1 Flash / R1 外，原生内置 OpenAI、Anthropic Claude（原生 `/v1/messages` 流式工具协议）、Google Gemini、通义千问（百炼）、火山方舟（豆包）、Moonshot（Kimi）、OpenRouter 以及自定义 OpenAI 兼容接口（中转站 / 本地 Ollama），各服务商 API Key 经 `Fernet` 独立加密保存，底部输入框支持跨厂商一键切换。
- **多线程并发波次执行**：跨不同窗口的跳转、自动填表、双字母组零剪贴板拟人敲字与元素点击通过 `ThreadPoolExecutor` 真并发波次调度，同屏墙多窗口同步亮起炫彩受控边框并驱动各自独立的原生箭头指针。
- **三档安全策略与发布前审批拦截卡**：支持一键切换 **`审批模式`**、**`自动模式`** 与 **`Solo模式`**；在自动/审批模式下，最终提交动作前自动并发预落点鼠标并挂起结构化审批拦截卡，单次点击即可批量放行多窗口发布。
- **每窗口独立 Persona 与 SOP 标准作业流程沉淀**：每个浏览器环境独立存储账号人设（`persona`）、标准操作流程（`sop_playbook`，后台旁路低频自动提炼跑通的操作路径与入口提示，零阻塞正常对话）、固定规则（`facts`）与最近操作轨迹，通过 `@` 窗口芯片精准圈定上下文。

### 3. 自研 Moltskin Chromium `158.0.8127.88`（可复现补丁链 `0001`–`0036`）
- **完整补丁链闭环校验**：全部 36 个补丁可在上游 `158.0.8127.88`（`0cefb18236a23db1ebb6b2bc040fbbaf8cbe759e`）上按序无损 `git apply`，包含 `0034` WebRTC IPv6 中继防泄漏、`0035` macOS 原生语音默认项随网站语言自动联动（保留 180 个真实 Apple 声音），以及 `0036` 本地化 UI 资源包随 `--moltskin-locale` 切换（修复 HTML5 `validationMessage` 与内置按钮泄漏宿主中文）及 macOS 菜单栏 `screen.availTop`（刘海屏 `37px` / 普通屏 `25px`）还原。
- **真机硬件规格校准与一键随机语言/时区联动**：严格对齐 Apple Silicon 官方真机核数（`M1/M2/M3: 8核`、`M1 Pro: 8/10核`、`M2 Pro: 10/12核`、`M3 Pro: 11/12核`、`M4: 10核`）及 Retina `@2` 像素比；「一键生成 / 换一套」同步联动生成成对的网站语言与时区（已绑定代理时自动对齐代理出口国家与时区），高风控场景默认推荐同宿主原生画像，跨系统 Windows 兼容模式升级为按输入 GLSL 动态保留符号的 D3D11 HLSL `WEBGL_debug_shaders` 源码生成。
- **代理地区轮换自动跟随与 WebRTC 说明**：新增 `locale_auto` 状态位，代理切换出口国家或重测时自动同步刷新绑定窗口的时区与语言（手动锁定值除外）；WebRTC 策略通过禁用非代理 UDP 与 `--moltskin-webrtc-public-ip` 重写 IPv4 STUN/SDP 公网候选地址（实网 TURN 中继与原生 IPv6 媒体路径取决于上游代理能力）。

### 4. 对标商用旗舰的社媒矩阵套件、智能代理解析与全新工作台设计
- **全站官方品牌矢量图标与多平台绑定**：覆盖 TikTok、X、Instagram、YouTube、Reddit、Discord、Facebook、LinkedIn、Telegram、Pinterest、Amazon，内置 `Fernet` 加密凭证库、实时 6 位 2FA（RFC 6238 TOTP）动态码、一键表单自动填充、多窗口同步器、共享书签栏与书签定时预加载。
- **智能代理解析与加密认证桥修复**：支持直接粘贴 Decodo / Oxylabs 等代理商整段 `curl -U ... -x ...` 命令，修复加密代理账密二次校验比对问题，全程通过本地回环认证桥免弹窗直连。
- **工作台视觉精修**：内置离线 `Outfit 650` 几何品牌字标（`moltskin-wordmark.woff2`）、克制统一的黑白灰架构台账、侧栏快速查找（`⌘K`）与原生隐态变色龙留白空态。

## 本地数据目录

安装包不包含任何个人数据库、环境缓存或密钥；所有本地数据加密保存在：

```text
~/Library/Application Support/Moltskin
```

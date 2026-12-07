# Moltskin Platform CLI (`moltskin-browser site`) Verification & Benchmark Report

- **Tested At**: `2026-12-06 20:34:44 +08:00` (`2026-12-06T12:34:44Z`)
- **Host Environment**: `macOS arm64` · Python `3.12` · Moltskin Chromium `159.0.8154.59`
- **Scope**: **12 Platforms · 41 Vertical Actions** (`moltskin/site_cli.py` + `moltskin/browser_cli.py`)

---

## 1. Offline Unit Test Coverage (`pytest`)

- `tests/test_browser_cli.py` + `tests/test_site_cli.py`: **All passed (`0` failed)**
  - Verifies 12 platform registrations & 41 actions (`youtube`, `x`, `tiktok`, `instagram`, `linkedin`, `bilibili`, `douyin`, `xhs`, `amazon`, `reddit`, `github`, `hn`)
  - Verifies platform aliases (`yt`, `twitter`, `ig`, `bili`, `dy`, `xiaohongshu`, `amz`, `li`, `gh`)
  - Verifies URL builders across all 12 platforms
  - Verifies output formatters (`--format json`, `--format md`, `--format table`)
  - Verifies input validation errors for unknown platforms, unsupported actions, and missing required queries

---

## 2. Live Execution Benchmark (`2026-12-06 20:34:44 +08:00`)

Measured end-to-end against live public sites and Moltskin's local daemon (`127.0.0.1:8765`, Chromium `159.0.8154.59`) with zero manual environment variables:

| Platform | Action | Execution Mode | Measured `elapsed_ms` | Result | Notes |
| :--- | :--- | :--- | ---: | :--- | :--- |
| **Bilibili** | `user 946974` | `fast_api` | **156 ms** | PASS (`profile_meta`) | Creator stats (19.26M followers, 134M likes, 959 videos) |
| **Bilibili** | `hot --limit 5` | `fast_api` | **169 ms** | PASS (`5` items) | Live popular feed with views & BV links |
| **Bilibili** | `video BV1ypkyzWEus` | `fast_api` | **178 ms** | PASS (`video`) | Video stats (views, likes, coins, replies, desc) |
| **Hacker News** | `search chromium --limit 5` | `fast_api` | **755 ms** | PASS (`5` items) | Algolia HN JSON API |
| **Hacker News** | `top --limit 5` | `fast_api` | **809 ms** | PASS (`5` items) | Front page stories with points & comment counts |
| **YouTube** | `search "AI agent" --limit 5` | `isolated_browser` | **96 ms** | PASS (`5` items) | Reused open tab; returned title, author, duration, views, URL |
| **TikTok** | `profile @tiktok --limit 4` | `isolated_browser` | **109 ms** | PASS (`profile_meta` + `4` items) | Followers (`97.5M`), likes (`470.6M`), bio & recent videos |
| **GitHub** | `trending --limit 5` | `isolated_browser` | **2,903 ms** | PASS (`5` items) | Trending repositories with stars & descriptions |
| **YouTube** | `channel @JeffSu --limit 4` | `isolated_browser` | **8,131 ms** | PASS (`profile_meta`) | Channel name & bio extracted (video grid hydrates lazily) |
| **Xiaohongshu** | `search "效率工具"` | `isolated_browser` | **2,691 ms** | LOGIN WALL (`login_required: true`) | Cleanly detected login modal; works after 1-time QR login in profile |
| **Reddit** | `hot --limit 5` | `isolated_browser` | **1,895 ms** | LOGIN WALL (`login_required: true`) | Cleanly detected network gate on exit IP; works after login |
| **X (Twitter)** | `search "moltskin"` | `isolated_browser` | **9,340 ms** | LOGIN REQUIRED | X search requires 1-time login in the bound profile |
| **Amazon** | `search "usb c hub" --limit 5` | `isolated_browser` (`cli-amazon`) | **4,577 ms** (冷启动) / **1,401 ms** (复用新词) / **235 ms** (同页复用) | PASS (`5` items) | 使用独立侦察窗口 `cli-amazon`，自动跳过主力店铺 `Amazon · US 店` 保护 |

---

## 2.1 冷启动 vs 复用窗口耗时实测对比（`2026-12-06 20:39 +08:00`）

为了让耗时口径完全透明，以下在同一台机器上对 `cli-amazon` 做了连续三次真实计时：

| 阶段 | 命令 | 实测耗时 (`elapsed_ms`) | 返回条数 | 说明 |
| :--- | :--- | ---: | ---: | :--- |
| **1. 冷启动（Cold Start）** | `moltskin-browser site amazon search "usb c hub" --limit 5` | **4,577 ms** | 5 | 自动新建隔离环境 + 拉起全新 Chromium 159 进程 + 加载页面并提取 |
| **2. 复用窗口 · 新关键词（Warm New Query）** | `moltskin-browser site amazon search "mechanical keyboard" --limit 5` | **1,401 ms** | 5 | 复用已运行窗口，仅执行新页面导航 + 隔离世界提取（提速 **3.3×**） |
| **3. 复用窗口 · 同页提取（Warm Same Tab）** | `moltskin-browser site amazon search "usb c hub" --limit 5` | **235 ms** | 5 | 标签页已加载，直接隔离世界秒级提取（提速 **19.5×**） |

> 完整命令清单与各命令典型耗时见 [cli-reference.md](cli-reference.md)。

---

## 2.2 四级采集通道实测速度对比（`2026-12-07 11:28 +08:00`）

新增 **方案一（`window_fetch`：隔离世界白名单原生 `fetch`，走窗口代理与 Cookie，含限速与 429/403 熔断）** 与 **方案二（`network_intercept`：CDP `Network` 旁路 JSON 截获 + 自动 DOM 回退）** 后，在本机 macOS Apple Silicon + Chromium `159.0.8154.59` 上实测四级通道真实耗时如下：

| 通道层级 | 平台 & 动作 | 实际命中模式 (`mode`) | 实测耗时 (`elapsed_ms`) | 结果与观测 |
| :--- | :--- | :--- | ---: | :--- |
| **Tier 1 宿主机公共 API** | `bilibili hot --limit 5` | `fast_api` | **543 ms** | PASS (`5` 条，未绑代理直连) |
| **Tier 1 宿主机公共 API** | `hn top --limit 5` | `fast_api` | **1,099 ms** | PASS (`5` 条，Algolia JSON) |
| **方案一 · 窗口内白名单 `fetch`** | `bilibili video BV1ypkyzWEus --profile cli-bilibili` | `window_fetch` | **407 ms** | PASS（精确整数 `views=1,154,290`，走窗口网络栈且免整页刷新） |
| **方案一 · 窗口内白名单 `fetch`** | `bilibili user 946974 --profile cli-bilibili` | `window_fetch` | **637 ms** | PASS（2 路接口合并，`followers=19,268,707`） |
| **方案一 · 窗口内白名单 `fetch`** | `bilibili hot --profile cli-bilibili --limit 5` | `window_fetch` | **990 ms** | PASS (`5` 条，含同源建页复用) |
| **方案一 · 熔断实测** | `reddit hot LocalLLaMA` / `github repo` | `window_fetch` | **520–543 ms** | 触发匿名 IP HTTP `403`，**500ms 内自动冷却熔断 (`120s`)** 并提示在可见窗口登录，无空等卡死 |
| **Tier 2B 隔离世界 DOM（热复用）** | `github search "fingerprint browser"` | `isolated_browser` | **173 ms** | PASS (`5` 条，热标签页直接提取) |
| **Tier 2B 隔离世界 DOM（热复用）** | `hn top --profile cli-hn` | `isolated_browser` | **216 ms** | PASS (`5` 条，热标签页直接提取) |
| **Tier 2B 隔离世界 DOM（新词导航）** | `bilibili search "AI agent"` | `isolated_browser` | **2,345 ms** | PASS (`5` 条，SSR 首页不发搜索 XHR，已自动跳过旁路等待) |
| **方案二 · 旁路 JSON 截获** | 抖音 / 小红书 / TikTok / X（需登录态或 XHR 驱动） | `network_intercept` → 自动回退 `isolated_browser` | **0.8–2.5 s**（命中 XHR）/ 回退兜底 | 已登录窗口打开 XHR 驱动页直接拿原始精确整数 JSON；未登录或 SSR 页无缝回退 DOM（40 项单测含 Mock WebSocket 全覆盖） |

### 实测结论
1. **绑了代理也能跑出亚秒级纯 API 速度**：方案一（`window_fetch`）在 `cli-bilibili` 热窗口下查询视频详情仅需 **407 ms**、查询 UP 主粉丝数据 **637 ms**，相比整页渲染（2.3–8s）提速 **3.6× – 5.7×**，同时 100% 走窗口专属代理 IP 与 Chromium BoringSSL 指纹。
2. **反爬/限流快速失败**：面对 GitHub 匿名限流（`403`）或 Reddit 匿名 IP 拦截（`403`），熔断器在 **~520 ms** 内直接返回 `login_required: true` 并冷却 `120s`，避免反复重试触发风控。
3. **SSR vs XHR 智能分流**：B 站/YouTube 搜索首屏由 SSR 直出 HTML，保留在 DOM 通道（热复用 **173–2,345 ms**）；抖音 / 小红书 / TikTok / X 等纯 XHR 重型 SPA 优先走方案二旁路 JSON 截获。

---

## 3. Reproducing This Benchmark

```bash
# Run offline unit tests
uv run pytest tests/test_browser_cli.py tests/test_site_cli.py -q

# Inspect the 12-platform directory
moltskin-browser site list --format md

# Sample fast-path & isolated-browser live checks
moltskin-browser site bilibili hot --limit 5 --format table
moltskin-browser site bilibili user 946974 --format table
moltskin-browser site hn top --limit 5 --format table
moltskin-browser site youtube search "AI agent" --limit 5 --format table
moltskin-browser site tiktok profile "@tiktok" --limit 4 --format table
```

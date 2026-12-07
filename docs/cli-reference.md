# Moltskin CLI 命令大全（12 大平台 · 41 条垂直命令）

> **实测基准时间**：`2026-12-06 20:39 +08:00`（`macOS arm64` · Moltskin Chromium `159.0.8154.59`）  
> 完整实测数据与复现脚本见 [platform-cli-benchmark.md](platform-cli-benchmark.md)。

`moltskin-browser` 是面向 **终端用户** 与 **AI Agent（Claude Code / OpenAI Codex / Google Antigravity / Cursor）** 的开源多账号隔离浏览器 CLI：
- **Tier 1 · Fast API 毫秒级路径**（`~150–800 ms`）：公开 JSON 接口直连，无需启动浏览器渲染；
- **Tier 2 · 隔离浏览器路径**：
  - **冷启动（首次拉起隔离 Chromium 进程）**：`~2.5–4.8 s`
  - **复用窗口 · 新页面/新关键词**：`~0.9–1.8 s`
  - **复用窗口 · 同标签页提取**：`~65–250 ms`

---

## 一、全局参数与核心命令（5 个）

| 命令 | 说明 | 典型耗时 |
| :--- | :--- | :--- |
| `moltskin-browser status` | 检查本地 Moltskin 服务、已装 Chromium 内核与运行中窗口 | `~30 ms` |
| `moltskin-browser site list [--format md\|table\|json]` | 查看全部 12 平台 41 条命令 + 检测本机已装官方 CLI（`douyin-open-cli`、`gh`） | `~20 ms` |
| `moltskin-browser site <平台> <动作> [参数]` | 执行内置 12 平台结构化命令（支持 `--profile`、`--limit`、`--format`、`--proxy`、`--kernel`） | 见下表 |
| `moltskin-browser run [--profile <名>] <<'EOF' ... EOF` | 通用批处理脚本（支持任意网站点击、填表、滚动、`@N` 快照、`wait_for_human()` 人工接管） | 视步骤而定 |
| `moltskin-browser install-skills` | 一键安装 `~/.local/bin/moltskin-browser` 并软链 Skill 到 Claude / Codex / Antigravity / Cursor | `~50 ms` |

**通用输出格式参数（`site` 命令）**：
- `--format json`（默认）：结构化 JSON，最省 AI Token；
- `--format table`：终端对齐列表，适合命令行阅读与截图；
- `--format md`：Markdown 表格，可直接粘贴进文档/Notion。

---

## 二、12 大平台垂直命令清单（41 条）

> 支持平台简称别名：`yt`→`youtube`、`twitter`→`x`、`ig`/`ins`→`instagram`、`li`→`linkedin`、`bili`→`bilibili`、`dy`→`douyin`、`xiaohongshu`/`red`→`xhs`、`amz`→`amazon`、`gh`→`github`、`hackernews`→`hn`。

### 1. YouTube (`youtube` / `yt`) — 5 条
| 命令 | 功能 | 登录要求 | 典型耗时（冷启动 / 复用新页 / 同页复用） |
| :--- | :--- | :--- | :--- |
| `moltskin-browser site youtube search "<词>"` | 搜索视频（标题、频道、时长、播放量、链接） | 免登录 | `~3.2s` / `~1.6s` / `~96ms` |
| `moltskin-browser site youtube trending` | 热门趋势视频榜 | 免登录 | `~3.2s` / `~1.5s` / `~120ms` |
| `moltskin-browser site youtube channel "@handle"` | 频道画像（频道名、简介、近期视频列表） | 免登录 | `~3.5–8s` / `~1.6s` |
| `moltskin-browser site youtube transcript "<URL或ID>"` | 提取视频元信息与字幕逐字稿（json3/XML） | 免登录 | `~3–6s` / `~1.8s` |
| `moltskin-browser site youtube comments "<URL或ID>"` | 抓取高赞评论区与点赞数 | 免登录 | `~3.5–6s` / `~2.0s` |

### 2. Bilibili / B 站 (`bilibili` / `bili`) — 5 条
| 命令 | 功能 | 登录要求 | 典型耗时 |
| :--- | :--- | :--- | :--- |
| `moltskin-browser site bilibili hot` | 全站热门视频榜（播放/点赞/BV号） | 免登录 | **`~169ms`**（Fast API） |
| `moltskin-browser site bilibili user <UID>` | UP 主画像（粉丝数、关注、获赞、投稿数、签名） | 免登录 | **`~156ms`**（Fast API） |
| `moltskin-browser site bilibili video <BV号>` | 单视频数据（播放/点赞/投币/收藏/评论/简介） | 免登录 | **`~178ms`**（Fast API） |
| `moltskin-browser site bilibili search "<词>"` | 搜索 B 站视频 | 免登录 | `~3.2s` / `~1.4s`（隔离窗） |
| `moltskin-browser site bilibili comments <BV号>` | 抓取视频热门评论 | 免登录 | `~3.5s` / `~1.8s`（隔离窗） |

### 3. TikTok (`tiktok`) — 4 条
| 命令 | 功能 | 登录要求 | 典型耗时（冷启动 / 复用） |
| :--- | :--- | :--- | :--- |
| `moltskin-browser site tiktok profile "@handle"` | 达人画像（粉丝数、总获赞、简介、近期视频） | 免登录 | `~3.5s` / **`~109ms`** |
| `moltskin-browser site tiktok video "<URL>"` | 单条视频详情（作者、文案、点赞/评论/分享） | 免登录 | `~3.5s` / `~1.5s` |
| `moltskin-browser site tiktok search "<词>"` | 搜索 TikTok 视频 | 部分需登录 | `~3.8s` / `~1.8s` |
| `moltskin-browser site tiktok feed` | 推荐流浏览提取 | 免登录 | `~3.5s` / `~1.5s` |

### 4. 抖音 (`douyin` / `dy`) — 4 条
> 如本机已安装官方 `douyin-open-cli`，`moltskin-browser site list` 会自动识别联动；未安装时可直接走隔离窗口。

| 命令 | 功能 | 登录要求 | 典型耗时（冷启动 / 复用） |
| :--- | :--- | :--- | :--- |
| `moltskin-browser site douyin hot` | 抖音实时热点榜 | 免登录 | `~3.5s` / `~1.5s` |
| `moltskin-browser site douyin search "<词>"` | 搜索抖音视频 | 建议登录 | `~4.0s` / `~1.8s` |
| `moltskin-browser site douyin profile "<主页URL>"` | 达人主页（昵称、粉丝/获赞、简介、作品） | 建议登录 | `~4.0s` / `~1.8s` |
| `moltskin-browser site douyin video "<URL>"` | 单条视频详情（作者、标题、点赞/评论/收藏） | 建议登录 | `~3.8s` / `~1.6s` |

### 5. X / Twitter (`x` / `twitter`) — 4 条
| 命令 | 功能 | 登录要求 | 典型耗时（冷启动 / 复用） |
| :--- | :--- | :--- | :--- |
| `moltskin-browser site x search "<词>"` | 实时推文搜索（作者、正文、赞/转/评） | 需登录 1 次 | `~4.0s` / `~1.6s` |
| `moltskin-browser site x home` | 时间线推荐流 | 需登录 1 次 | `~3.8s` / `~1.4s` |
| `moltskin-browser site x profile "@handle"` | 博主画像（简介、粉丝/关注、近期推文） | 需登录 1 次 | `~3.8s` / `~1.5s` |
| `moltskin-browser site x thread "<推文URL>"` | 提取整条长推 Thread 与热门回复 | 需登录 1 次 | `~4.0s` / `~1.6s` |

### 6. 小红书 (`xhs` / `xiaohongshu`) — 4 条
| 命令 | 功能 | 登录要求 | 典型耗时（冷启动 / 复用） |
| :--- | :--- | :--- | :--- |
| `moltskin-browser site xhs search "<词>"` | 笔记搜索（标题、作者、点赞、链接） | 需扫码登录 1 次 | `~3.5s` / `~1.5s` |
| `moltskin-browser site xhs explore` | 发现页热门笔记 | 需扫码登录 1 次 | `~3.5s` / `~1.4s` |
| `moltskin-browser site xhs user "<主页URL>"` | 博主主页（昵称、简介、粉丝/获赞、近期笔记） | 需扫码登录 1 次 | `~3.8s` / `~1.6s` |
| `moltskin-browser site xhs note "<笔记URL>"` | 单篇笔记详情（正文、点赞、评论区热评） | 需扫码登录 1 次 | `~3.8s` / `~1.6s` |

### 7. Instagram (`instagram` / `ig`) — 3 条
| 命令 | 功能 | 登录要求 | 典型耗时（冷启动 / 复用） |
| :--- | :--- | :--- | :--- |
| `moltskin-browser site ig profile "@handle"` | 博主主页（帖子/粉丝/关注数、简介、近期作品） | 需登录 1 次 | `~3.8s` / `~1.5s` |
| `moltskin-browser site ig search "<标签>"` | 按 Hashtag 浏览热门帖子 | 需登录 1 次 | `~3.8s` / `~1.6s` |
| `moltskin-browser site ig post "<URL>"` | 单条帖子/Reel 链接与文案提取 | 需登录 1 次 | `~3.5s` / `~1.5s` |

### 8. LinkedIn (`linkedin` / `li`) — 3 条
| 命令 | 功能 | 登录要求 | 典型耗时（冷启动 / 复用） |
| :--- | :--- | :--- | :--- |
| `moltskin-browser site linkedin search "<词>"` | 综合搜索人脉与公司 | 需登录 1 次 | `~4.0s` / `~1.8s` |
| `moltskin-browser site linkedin jobs "<职位>"` | 招聘职位检索 | 免登录/登录更全 | `~3.8s` / `~1.6s` |
| `moltskin-browser site linkedin profile "<URL>"` | 个人主页（姓名、头衔、地区） | 需登录 1 次 | `~3.8s` / `~1.6s` |

### 9. Amazon (`amazon` / `amz`) — 2 条
> 默认自动使用独立侦察窗口 `cli-amazon`，绝不触碰你的主力卖家店铺窗口。

| 命令 | 功能 | 登录要求 | 实测耗时（冷启动 / 复用新词 / 同页复用） |
| :--- | :--- | :--- | :--- |
| `moltskin-browser site amazon search "<词>"` | 商品搜索（ASIN、价格、评分、评论数、是否广告） | 免登录 | **`4,577ms`** / **`1,401ms`** / **`235ms`** |
| `moltskin-browser site amazon product <ASIN>` | 单品深度解析（品牌、价格、评分、库存、五点卖点） | 免登录 | `~4.5s` / `~1.5s` |

### 10. Reddit (`reddit`) — 2 条
| 命令 | 功能 | 登录要求 | 典型耗时（冷启动 / 复用） |
| :--- | :--- | :--- | :--- |
| `moltskin-browser site reddit search "<词>"` | 全站帖子搜索 | 视出口 IP 需登录 | `~3.2s` / `~1.5s` |
| `moltskin-browser site reddit hot [板块名]` | 热门帖或指定 Subreddit 热榜 | 视出口 IP 需登录 | `~3.0s` / `~1.4s` |

### 11. GitHub (`github` / `gh`) — 3 条
| 命令 | 功能 | 登录要求 | 典型耗时 |
| :--- | :--- | :--- | :--- |
| `moltskin-browser site github repo <owner/name>` | 仓库详情（Star/Fork/License/最新 Release/Topics） | 免登录 | **`~300–600ms`**（Fast API） |
| `moltskin-browser site github search "<词>"` | 仓库按 Star 搜索 | 免登录 | **`~300–600ms`**（Fast API） |
| `moltskin-browser site github trending` | GitHub 今日趋势榜 | 免登录 | **`~2.9s`**（冷启动）/ `~1.1s`（复用） |

### 12. Hacker News (`hn`) — 2 条
| 命令 | 功能 | 登录要求 | 实测耗时 |
| :--- | :--- | :--- | :--- |
| `moltskin-browser site hn top` | 首页热榜（标题、分数、评论数、原链接） | 免登录 | **`~809ms`**（Fast API） |
| `moltskin-browser site hn search "<词>"` | 历史与最新文章检索 | 免登录 | **`~755ms`**（Fast API） |

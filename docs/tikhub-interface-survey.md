# TikHub 接口规模调研

数据来源：`https://api.tikhub.io/openapi.json`（公开 OpenAPI 文档，V5.3.2，调研时间 2026-12-07）。

## 总量

- **GET/POST 接口共 1087 个**，覆盖 `Douyin / TikTok / Xiaohongshu / Lemon8 / Bilibili / Kuaishou / Pipixia / Weibo / WeChat / Instagram / YouTube / Twitter / Threads / Reddit / Zhihu / LinkedIn / Telegram` 等。
- 同一平台按**接入渠道**拆分为多个分组（Web / App / 创作者后台 / 商业数据 …），同一能力常有 V1/V2/V3 多个版本，所以数字很大。

## 大分组（接口数）

| 分组 | 数量 | 分组 | 数量 |
|---|---|---|---|
| TikTok-Web / App-V3 | 58 / 58 | Instagram V1 / V2 / V3 | 28 / 28 / 37 |
| Douyin-Web | 57 | Reddit-APP | 28 |
| Douyin-Index | 51 | Kuaishou-App | 26 |
| Douyin-Xingtu-V2 | 50 | YouTube-Web-V2 | 26 |
| **Bilibili-Huahuo** | **45** | Twitter-Web | 25 |
| **Bilibili-Web** | **44** | Xiaohongshu-App-V2 | 20 |
| Zhihu-Web | 41 | LinkedIn-Web-V2 | 13 |
| Weibo-Web-V2 | 35 | **Threads-Web** | **14** |
| **Bilibili-App** | **11** | Facebook | **0（TikHub 未提供）** |

## Bilibili（你给的链接）：共 100 个

- **Web 44**：视频详情/播放信息/字幕/弹幕、热搜、综合搜索、用户主页/投稿/收藏/关系数据、评论与回复、动态、直播间、游戏中心（详情/评论/排行/新游测试）等。
- **App 11**：视频、评论、用户、首页推荐流、热门流、搜索、番剧/影院 tab。
- **Huahuo（花火商业平台）45**：UP 主商业画像、涨粉/稿件趋势、相似/重叠 UP、热门商品、MCN 等，**属于商业数据服务，需要平台商务授权，不适合自建采集**。

可自建的只有 Web + App 约 55 个；其中大量接口依赖 WBI 签名/App 签名，本项目的安全策略明确不做签名逆向（见 `SECURITY.md`），只覆盖无签名的公共接口与页面抓取。

## Threads：14 个（我们已接入 7 个）

`fetch_user_info / user_posts / user_reposts / user_replies / post_detail(v1-3) / post_comments / search_top / search_recent / search_posts / search_profiles(v1-2)`，已覆盖用户主页、回复、转发、帖子详情、热门/最新搜索、账号搜索。

## Facebook

TikHub 没有 Facebook 分组。本项目新增的 Facebook 为**浏览器页面抓取**，多数入口需要登录。

## 对我们的结论

1. **数字差距主要来自"版本重复 + 渠道拆分 + 商业数据"**，真正独立的能力远少于 1087。
2. 我们的 105 个接口按"能力"口径计，核心覆盖面已不差；差距在**稳定性与每个接口的深度**，而不是数量。
3. 下一步更有价值的是：逐接口真机验证并标注实测耗时、为高频接口（评论分页、用户作品翻页）补专门抓取逻辑。

---
name: data-scrape
title: 数据采集（接口市场 / 达人与评价抓取）
summary: 211 个平台采集接口（YouTube、TikTok、Instagram、Reddit、Amazon、Facebook 等）；先查接口再运行，比手动翻网页快得多。
workspace: scraper
tools: search_scrape_endpoints, run_scrape, list_profiles, snapshot_page, run_browser_steps
---
# 数据采集

## 什么时候用
查达人主页/粉丝、搜关键词视频帖子、看热榜、查商品与评价、抓字幕与评论、提取公开联系方式。

## 标准流程
1. 用 `search_scrape_endpoints` 按平台 / 类型 / 关键词找接口，每次最多返回 15 个，**不要**一次要全部。
2. 用 `run_scrape(platform, action, query, limit)` 运行。结果里的 `mode` 说明走了哪条通道：
   - `fast_api` / `local_compute`：公共接口直连或本地计算，约 0.1–1 秒；
   - `window_fetch`：在指纹窗口内请求公开 JSON；
   - `isolated_browser` / `network_intercept`：打开页面抓取，较慢，字段可能不齐。
3. 数据质量差或没有对应接口时，才退回 `run_browser_steps` 手动抓取。

## 用哪个窗口（每个窗口有采集权限）
- 公共直连接口（`route=api`，如 YouTube RSS、Bilibili、GitHub、HN）**不需要窗口**，不要指定 `profile`，也不会弹卡片。
- 需要浏览器的接口：直接调用 `run_scrape`，**不要自己填 `profile`，也不要用文字去问用户**。窗口的采集权限由用户在「采集窗口」页设置：
  - **允许完全使用**：系统直接用这个窗口，不弹卡片、不询问（包括它已登录的账号）；
  - **使用前询问**（默认）：采集前系统弹「选择采集窗口」卡片，由用户点选，同一段对话内沿用；
  - **拒绝作为采集窗口**：不会出现在卡片里，指定它也会被拦截，不要重试。
- 用户取消卡片：不要重试，询问用户是否换窗口或不采集了。
- 卡片里标「运营号」的是绑定了社媒账号的窗口，不建议用于采集；用户自己点选才算同意。
- 即使「允许完全使用」，也只使用窗口里已登录的会话，**不要**为采集调用 `autofill_login` 填写账号密码。
- 接口要求登录（`login=required`）而该窗口没登录时，会返回 `login_required`：告诉用户去该窗口里登录一次，不要自己换窗口重试。

## 红线
- 返回 `login_required` / 验证码 / 限流提示时**立即停止**，告诉用户去可见窗口处理，不要换窗口重试或绕过。
- 不做签名破解，不调用页面里改写过的 fetch。
- 同一平台不要连续高频请求；被限流后冷却期内不要再试。
- 开启「店铺防关联保护」的窗口不能用于采集。
- 采集到的邮箱、联系方式只用于用户明确的业务目的，不外发。

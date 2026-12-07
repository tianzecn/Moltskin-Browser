---
name: ecommerce
title: 跨境电商（店铺窗口 / 固定 IP / Cookie 导入）
summary: 管理跨境店铺窗口：一店一固定代理 IP、测试宽带/机房 IP、老店 Cookie 免登录导入。
workspace: ecommerce
tools: list_profiles, launch_profile, assign_profile_proxy, navigate_page, snapshot_page, screenshot_page, autofill_login, get_profile_totp, read_window_memory, save_window_memory
---
# 跨境电商

## 什么时候用
管理 Amazon、Shopify、Temu、Shopee、eBay、Etsy、Walmart 等店铺窗口，检查 IP、登录店铺后台。

## 要点
- **一店一窗口一固定 IP**。绝不能把两个店铺放在同一个窗口或共用 IP。
- 店铺窗口开启「防关联保护」时，**禁止**拿来做数据采集、养号或访问无关网站。
- 换代理会影响店铺关联，必须先向用户确认，并说明新的出口 IP 与国家。
- 后台登录用 `autofill_login` / `get_profile_totp`；不要在聊天里回显密码和动态码。
- 选品、竞品调研请用**数据采集**技能，不要在店铺窗口里做。

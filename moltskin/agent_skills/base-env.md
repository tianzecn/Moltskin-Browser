---
name: base-env
title: 基础环境（指纹窗口 / 代理 / 窗口排布）
summary: 查找、启动、关闭指纹窗口，绑定代理，排布多窗口。任何操作前的第一步。
workspace: base
tools: list_profiles, ask_account_choice, launch_profile, batch_launch_profiles, stop_profile, arrange_windows, assign_profile_proxy, read_window_memory, save_window_memory
---
# 基础环境

## 什么时候用
用户要找某个账号/窗口、启动或关闭窗口、给窗口换代理、把多个窗口摆成宫格时。几乎所有任务都先走这里。

## 标准流程
1. 用户已 `@` 绑定窗口：直接用绑定窗口。否则 `list_profiles`（可按 `platform` / `query` 筛）。
2. 命中多个无法确定：调用 `ask_account_choice` 弹卡片，**不要**让用户手输 ID。
3. 需要操作网页前先 `launch_profile`；多个窗口用 `batch_launch_profiles`，必要时带 `arrange_layout` 排布。
4. 换代理用 `assign_profile_proxy`；换完要告知出口 IP 与国家。

## 注意
- 窗口都在后台静默启动，不要抢占用户前台。
- 开启「电商店铺防关联保护」的窗口不能用于采集或养号，遇到要提示用户。
- 关闭窗口（`stop_profile`）会丢失未保存的页面状态，批量关闭前先确认。

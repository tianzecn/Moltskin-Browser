---
name: memory
title: 记忆（窗口人设 / SOP / 规则）
summary: 读写每个窗口的独立长期记忆：人设、标准流程 SOP、规则事实、最近操作。
workspace: all
tools: read_window_memory, save_window_memory
---
# 记忆

## 什么时候保存
用户明确交代“记一下”：账号定位和语气、发帖语言、赛道标签、内容禁忌、跑通的操作流程。

## 保存规则
- 记忆**按窗口隔离**，写之前确认是哪个窗口；不确定就先问。
- `persona` 写整体定位；`sop_playbook` 写入口 URL + 步骤顺序 + 避坑；`key/value` 写单条规则。
- **绝不保存**密码、Cookie、API Key、验证码、TOTP 动态码。
- 只存对以后有用的稳定信息，不存一次性的聊天内容。
- 读到的记忆与用户当前指令冲突时，以用户当前指令为准，并询问是否更新记忆。

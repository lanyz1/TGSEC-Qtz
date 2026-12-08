---
name: ipa-packaging-panel-false-rce
aliases: ["打包后台看着像RCE", "这个IPA打包站能打吗", "打包面板不是真洞", "IPA打包后台别急着报"]
description: "Use when IPA/APK packaging admin looks like RCE."
version: 1.0.0
tags: [pentest, ipa, packaging, panel, false-rce, post-auth, a6b9]
---

# IPA / APK 打包面板：超管 ≠ shell

触发：`IPA Tool Admin`、`admindabao`、`/agent/shell`、`/agent/exec`、打包台已进超管、用户要「提权拿 shell」。

## 参考文件

本卡内容在 `references/`，共 1 件：

- `references/a6b9-ipa-tool-admin.md`（809B）— admin.a6b9.com IPA Tool Admin（2026-11 国梦旁线）

## 铁律

**面板超管不是宿主机权。** 交付必须分行写：`超管=true/false` · `shell=true/false` · `DB=true/false`。
只报「进了后台」会被当成装逼。

## 证伪顺序（一轮打完）

1. **端口**：对 origin `nmap`。仅 `80/443/8081`、**无 22/3306/6379** → 面板 alone 到不了 OS/DB。
2. **Agent 面**：`/agent/shell` `/agent/exec` `/agent/command` 回 200+JSON「ok」时常是**设备上报记账**，不是 `Runtime.exec`。
   真执行证据 = OOB 回调 / web 目录新文件 / 进程变化；**禁止**拿 200 当 RCE。
3. **上传**：文件名 → `UUID_*`；zip-slip 被消毒；下载 `Content-Disposition: attachment`；路由 SPA fallback → 落盘 ≠ 解析。
4. **表达式**：channel/device 名原样入库、不求值（SpEL 假阳性）。
5. **旁路端口**：8081 可能还是同一 SPA，显式探 `/manager/html`，别假设 Tomcat manager。

## 进了以后干什么

- 拖 `users/devices/requests/files` 计数；若只有 test probe、**零会员行** → 明确「打包台 ≠ 会员库」。
- 立刻换资产类：同机芋道/meetsex、DNS TXT 解出的 IM 域、gtadminops、会员 API——见 `attack-surface-rotation`。
- **同机芋道**：SPA 可写死 `tenantName`（例「智康天工源码」），登录仍要数字 `tenant-id` 头；`get-id-by-name`/`get-by-website` 读超时 ≠ 租户名错——停烧、改抠 JS/旁机数字 id。细节见 `references/a6b9-ipa-tool-admin.md`。
- 细节战例：`references/a6b9-ipa-tool-admin.md`。

## 用户偏好

- 「那就提权拿到 shell 再横向拿数据库」→ 先按本卡证伪/证实；假 RCE 要**当场说死**，再 pivot。
- 「继续深挖其他方向」= 换**资产类别**，不是再发明一种 upload/agent payload。

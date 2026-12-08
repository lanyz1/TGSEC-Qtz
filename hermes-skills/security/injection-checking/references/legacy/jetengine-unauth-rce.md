---
name: jetengine-unauth-rce
aliases: ["jetengine插件什么版本", "crocoblock那套插件", "wordpress插件没登录能打吗", "先翻readme看版本号"]
description: >-
 授权 WordPress 上 Crocoblock JetEngine CVE-2026-66613 未认证 SSTI/RCE 版本指纹。
 用户提到 JetEngine、jet-engine、Crocoblock、CVE-2026-66613 时使用。
 只核对 readme 版本，禁止自造 SSTI。其它 WP 插件 ATO 走
 wordpress-plugin-unauth-takeover。
---

<!-- archived from /root/.hermes/skills/security/jetengine-unauth-rce/SKILL.md on 2026-10-21 -->

> 归档卡：原目录 `/root/.hermes/skills/security/jetengine-unauth-rce`。卡内 `references/…`、`scripts/…`、`templates/…` 均相对原目录；读取用 `read_file('/root/.hermes/skills/security/jetengine-unauth-rce/…')`，不要相对 `references/legacy/` 解析。

# JetEngine 未授权 RCE（版本闸）

**前提**：目标在 `config/scope*.json`。无公开 sink，**禁止自造 `{{` / Twig**。

| 档 | 成立 | 不算 |
|----|------|------|
| L1 | `jet-engine/readme.txt` 且 Stable tag ≤3.8.14 | 插件目录 403；`3.8.14.1+` 已修 |
| L2 | 默认停，等公开注入点 | 把「插件在」写成已 RCE |

```bash
python3 tools/ops/jetengine_surface_probe.py --base https://授权站 --case <案卷>
```

## 四刀

1. **GET readme** — `/wp-content/plugins/jet-engine/readme.txt`  
2. **比版本** — `Stable tag` ≤ `3.8.14` 才报 L1  
3. **停** — 没有公开参数/路由就不要喷模板表达式  
4. **同站其它插件** — 切 `wordpress-plugin-unauth-takeover` / `wordpress-attack-router`

真源：`docs/playbooks/WordPress-JetEngine未授权RCE手法.md`

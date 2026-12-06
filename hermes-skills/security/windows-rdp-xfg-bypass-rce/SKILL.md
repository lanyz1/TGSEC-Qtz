---
name: windows-rdp-xfg-bypass-rce
aliases: ["远程桌面能直接打出命令吗", "打3389打出代码执行", "termsrv那个洞怎么打", "xfg保护怎么绕过去"]
layer: material
description: "Use when 打 Windows RDP：termsrv 未初始化指针 + XFG 绕。"
---

# Windows RDP termsrv.dll 未初始化指针 → 绕过 CFG/XFG/DEP 完整 RCE（CVE-2026-56190）

源：`danarhirany300-ctrl/CVE-2026-56190-RCE`。目标 Windows Server 2022 Build 20348.2849...[truncated]
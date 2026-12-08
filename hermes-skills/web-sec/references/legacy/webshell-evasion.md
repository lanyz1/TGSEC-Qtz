<!-- archived from /root/.hermes/skills/security/webshell-evasion/SKILL.md on 2026-10-21 -->

---
name: webshell-evasion
description: WebShell 免杀生成与权限管理：静态免杀/动态免杀/内存马/多语言WebShell/2026最新检测绕过/WAF穿透/一过性WebShell/冰蝎哥斯拉蚁剑免杀配置
---

> 归档卡：原目录 `/root/.hermes/skills/security/webshell-evasion`。卡内 `references/…`、`scripts/…`、`templates/…` 均相对原目录；读取用 `read_file('/root/.hermes/skills/security/webshell-evasion/…')`，不要相对 `references/legacy/` 解析。

# SKILL: WebShell Evasion — 免杀生成、混淆、管理与穿透

> **AI LOAD INSTRUCTION**: Covers static evasion (variable obfuscation, string encryption, comment obfuscation, code compression, function name randomization), dynamic evasion (behavior masquerading, delay execution, traffic masquerading, User-Agent whitelist, Referer validation, password verification), multi-language WebShell (PHP/ASP/ASPX/JSP/Java/Node.js/Python CGI), 2026 latest evasion techniques (AI-generated WebShell mutation, LLM-based WAF bypass, AST-based code deformation, LLM-based WebShell obfuscator), WebShell management tools (AntSword/Behinder/Godzilla evasion config, traffic encryption, heartbeat masquerading), memory horse techniques (Java Filter/Listener/Servlet, Godzilla memory horse, PHP memory horse, ASP.NET memory horse), 2026 latest detection bypass (Alibaba Cloud WAF, Tencent Cloud WAF, Cloudflare, Imperva), one-shot WebShell (fileless, log-based, registry-based, scheduled task-based), WAF penetration (chunked transfer, compression transfer, TLS fingerprint masquerading, HTTP/2 multiplexing), and real-world scenarios (file upload bypass + evasion + persistence full chain).



> **🧩 切片技能** — 本 SKILL.md 为索引。详细内容在 `references/`，每份 < 4500 字符（不会被压缩器裁剪）。
> 按需加载: `skill_view(name, file_path="references/章节文件.md")`。多切片章节加载后按文末导航续读。

---

- **00** RELATED ROUTING → `references/chapter-00-related-routing.md`
- **01** WEBSHELL STATIC EVASION → `references/chapter-01-webshell-static-evasion-01.md` (+1 续篇)
- **02** WEBSHELL DYNAMIC EVASION → `references/chapter-02-webshell-dynamic-evasion-01.md` (+1 续篇)
- **03** MULTI-LANGUAGE WEBSHELL → `references/chapter-03-multi-language-webshell-01.md` (+3 续篇)
- **04** 2026 LATEST EVASION TECHNIQUES → `references/chapter-04-2026-latest-evasion-techniques-01.md` (+2 续篇)
- **05** WEBSHELL MANAGEMENT TOOLS (EVASION CONFIGURATION) → `references/chapter-05-webshell-management-tools-evas-01.md` (+1 续篇)
- **06** MEMORY HORSE TECHNIQUES (内存马) → `references/chapter-06-memory-horse-techniques-01.md` (+2 续篇)
- **07** 2026 LATEST DETECTION BYPASS → `references/chapter-07-2026-latest-detection-bypass.md`
- **08** ONE-SHOT WEBSHELL (一过性 WebShell) → `references/chapter-08-one-shot-webshell-webshell.md`
- **09** WAF PENETRATION (WAF 穿透传递) → `references/chapter-09-waf-penetration-waf-01.md` (+1 续篇)
- **10** REAL-WORLD SCENARIOS (实战场景) → `references/chapter-10-real-world-scenarios-01.md` (+1 续篇)
- **11** TOOL INTEGRATION REFERENCE → `references/chapter-11-tool-integration-reference.md`
- **12** REFERENCES → `references/chapter-12-references.md`

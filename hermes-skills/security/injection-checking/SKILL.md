---
name: injection-checking
aliases: ["注入类型怎么选", "参数进数据库还是进命令", "该走哪个注入流程"]
description: >-
  Entry P1 category router for injection testing. Use when routing between XSS,
  SQLi, SSRF, XXE, SSTI, command injection, and NoSQL injection workflows based
  on how attacker-controlled input is consumed.（含 122 张归档子卡索引）
---

# Injection Testing Router

<!-- MERGED-INDEX:START -->
## 参考文件

本卡是索引/归档卡，`references/` 下共 **127** 件，不逐个列。

入口：
- `references/index-part-01.md`（11.7K）— 子卡索引 第 1/4 片（33 张，admin-backend-source-audit → handlebars-ast-injection-rce）
- `references/index-part-02.md`（11.7K）— 子卡索引 第 2/4 片（28 张，hfs2-unauth-template-rce → mssql-injection-family）
- `references/index-part-03.md`（11.8K）— 子卡索引 第 3/4 片（37 张，mssql-september-2026-rce-batch → ssrf-testing）
- `references/index-part-04.md`（9.3K）— 子卡索引 第 4/4 片（24 张，ssti-exploit → zimbra-snmp-rce）
- `references/index.md`（530B）— 子卡索引（122 张，分 4 片，每片 ≤12KB）

取用方式：先用标题定位分片，再 `read_file` 打开对应文件。

## 归档子卡（已合并 122 张）

- 索引：`references/index.md`
- 加载：`skill_view(name='injection-checking', file_path='references/legacy/<name>.md')`
- 子卡脚本/字典仍在原目录（索引里给了绝对路径），可直接 `read_file` / `terminal`。
- **先按本卡判据决策**；本卡不够时才展开对应子卡，不要一次全读。
<!-- MERGED-INDEX:END -->


This is the routing entry point when input reaches a dangerous interpreter or execution environment.

After confirming this is an injection-class issue, use it to decide whether it is mainly browser context, database, template engine, server-side requests, XML parsing, or system commands.

## When to Use

- Input reaches HTML, JS, SQL, templates, URL fetchers, XML parsers, or shell
- You have not yet decided whether to start with XSS, SQLi, SSRF, XXE, SSTI, CMDi, or NoSQL
- You need to choose the correct deep-topic skill based on input flow

## Skill Map

- [XSS Cross Site Scripting](../xss-cross-site-scripting/SKILL.md)
- [SQLi SQL Injection](../sqli-sql-injection/SKILL.md)
- [SSRF Server Side Request Forgery](../ssrf-server-side-request-forgery/SKILL.md)
- [XXE XML External Entity](../xxe-xml-external-entity/SKILL.md)
- [SSTI Server Side Template Injection](../ssti-server-side-template-injection/SKILL.md)
- [CMDi Command Injection](../cmdi-command-injection/SKILL.md)
- [NoSQL Injection](../nosql-injection/SKILL.md)
- [Deserialization Insecure](../deserialization-insecure/SKILL.md)
- [JNDI Injection](../jndi-injection/SKILL.md)
- [Expression Language Injection](../expression-language-injection/SKILL.md)
- [CRLF Injection](../crlf-injection/SKILL.md)
- [Extra Injection Types (SSI, LDAP, XPath)](./EXTRA_INJECTION_TYPES.md)
- [Request Smuggling](../request-smuggling/SKILL.md)
- [Prototype Pollution](../prototype-pollution/SKILL.md)
- [Type Juggling](../type-juggling/SKILL.md)
- [HTTP Parameter Pollution](../http-parameter-pollution/SKILL.md)
- [XSLT Injection](../xslt-injection/SKILL.md)
- [CSV Formula Injection](../csv-formula-injection/SKILL.md)

## Recommended Flow

1. First identify the final sink of the input
2. Then choose the topic skill that best matches that interpreter
3. Small payload samples and quick triage are merged into each main skill; no extra payload router is needed

## Related Categories

- [file-access-vuln](../file-access-vuln/SKILL.md)


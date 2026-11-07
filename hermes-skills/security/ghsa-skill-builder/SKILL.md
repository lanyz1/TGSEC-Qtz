---
name: ghsa-skill-builder
description: "Use when 自动扩产技能卡：GHSA/H1 → skill 四模式。"
---

# 漏洞模式技能生产线（GHSA / HackerOne → SKILL）

来源 yhy0/ghsa-skill-builder。解决「技能库怎么持续扩产」：把公开漏洞库和公开 bug bounty 报告自动转成审计/渗透卡。

## 四个模式

| 说 | 模式 |
|---|---|
| 「拉最近三年 Python 高危漏洞，生成审计 skills」 | **A 全量构建** |
| 「更新漏洞 skills」「看看有没有新漏洞」 | **B 增量检查** |
| 「分析 GHSA-xxxx-yyyy-zzzz 加到 skills 里」 | **C 单条分析** |
| 「从 HackerOne 拉 SSRF 报告做 skill」 | **D H1 Hacktivity 构建** |

## 模式 A：全量构建

**阶段 1 — 批量拉索引**（几分钟）
```bash
python3 scripts/fetch_ghsa.py PIP  --since 3y
python3 scripts/fetch_ghsa.py GO   --since 3y
python3 scripts/fetch_ghsa.py NPM  --since 3y
```
存 `data/{ecosystem}.json`（GHSA ID / CVSS / CWE / summary）。参数：`--min-cvss`(默认 8)、`--severity`(默认 CRITICAL,HIGH)、`--since`(3y/1y/6m/30d)。

**阶段 2 — 按 CWE 拉完整详情**（逐条 REST）
```bash
python3 scripts/fetch_details.py data/pip.json --cwe "77|78|89|94"   # 注入
python3 scripts/fetch_details.py data/pip.json --cwe "22|23|73"      # 路径遍历
python3 scripts/fetch_details.py data/pip.json --cwe "502"           # 反序列化
python3 scripts/fetch_details.py data/pip.json --cwe "287|288|306"   # 认证绕过
python3 scripts/fetch_details.py data/pip.json                        # 不过滤
python3 scripts/fetch_details.py data/pip.json --cwe "77|78|89|94" --top 10   # 快速试
```
存 `data/{ecosystem}_details_{cwe}.json`（完整 description + patch commit URL）。

**阶段 3 — 分析候选 → 生成 SKILL → 校验**
```bash
python3 scripts/test_pentest_skills.py        # 结构自检
python3 scripts/test_go_vuln_skills.py
python3 scripts/test_vuln_patterns_skills.py
```

## 模式 D：HackerOne Hacktivity → pentest-* 卡
```bash
python3 scripts/fetch_h1_hacktivity.py
python3 scripts/fetch_h1_details.py
```
公开报告 → 按漏洞类型聚族 → 每族一张 `pentest-<class>`。

## 产出结构（三类）
- `vuln-patterns-*` — 代码审计向（按语言生态 + CWE 分类）
- `go-vuln-*` — Go 专项：auth-bypass / crypto-tls / dos / info-disclosure / injection / path-traversal / ssrf-requestforgery
- `pentest-*` — 渗透向：access-control / auth-bypass / business-logic / command-injection / deserialization-xxe / idor / info-disclosure / memory-corruption / path-traversal / request-forgery / sqli / ssrf / xss

每张卡两件：`SKILL.md` + `references/cases.md`（真实 GHSA/H1 案例编号 + 根因 + 修复 commit）。

## 生产纪律
- **只拉 CRITICAL/HIGH**（`--min-cvss 8`），低危不进库。
- 每批生成后跑 `test_*_skills.py`，frontmatter 与 case 数量不过关就重做。
- GHSA ID 去重：`check_existing_skills.py` 对比已有库，只补新增。
- 生成卡走 `skill-engineering` 的质量口径：description 前 57 字自带触发、正文「指纹 → 手法 → 判据 L1/L2/L3 → 坑」。
- 本库落位时**别整仓堆叠**：`vuln-patterns-*` 按语言并进对应审计卡，`pentest-*` 按类并进既有卡。

## 附件
- `references/original.md` — 原文 SKILL 全文
- `references/skill-structure.md` / `references/case-template.md` — 卡规格与案例模板
- `references/samples/` — 附带的 28 张现成样例（7 张 go-vuln + 13 张 pentest + 6 张 vuln-patterns）
- `scripts/` — fetch_ghsa / fetch_details / fetch_h1_hacktivity / fetch_h1_details / check_existing_skills / 三个 test 脚本

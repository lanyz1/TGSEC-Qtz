---
name: claude-bughunter
aliases: ["漏洞赏金怎么挖", "已披露报告哪里找", "SRC报告能复现吗", "bounty目标怎么选"]
description: "Use for bug bounty and disclosed-report hunts."
version: 2.0.0
tags: [bug-bounty, cbh, claude-bughunter, hunt, disclosed-reports, 赏金, 漏洞赏金, skill-bundle, 索引]
---

# Claude-BugHunter — 索引卡

`elementalsouls/Claude-BugHunter` 的**索引**。83 个 skill 已全部落成本库的独立同名卡，不再需要源目录。

## 三块资产的归宿

| 资产 | 状态 | 去哪找 |
|---|---|---|
| **83 个 skill** | ✅ 已全部落成独立卡 | 直接 `skill_view(name='hunt-<class>')`，如 `hunt-xxe` / `hunt-ssrf` |
| **engine/ 引擎**（3,215 行） | ✅ 已吸收 | `skill_view(name='cbh-engine-architecture')` |
| **47 类映射表 + 47 条 curl** | ✅ 已落 | `cbh-engine-architecture` 的 `references/cbh_maps.json` |
| 15 个 slash commands | 部分吸收（工作流已固化在本库 state machine） | 见下 |
| docs/disclosed-reports 37 篇 | 未单独落（pattern 已融进各 hunt-* 卡） | — |
| docs/verification 25 篇 | 未单独落（验证法已融进 `agent-evidence-gate`） | — |

## 83 个 skill 的检索方式

本库里它们**都是独立卡**，名字就是 `hunt-<class>`：

```bash
# 按漏洞类
skill_view(name='hunt-sqli')      skill_view(name='hunt-ssrf')
skill_view(name='hunt-xxe')       skill_view(name='hunt-idor')
skill_view(name='hunt-ssti')      skill_view(name='hunt-lfi')
skill_view(name='hunt-xss')       skill_view(name='hunt-dom')
skill_view(name='hunt-rce')       skill_view(name='hunt-file-upload')

# 按技术栈
skill_view(name='hunt-nextjs')    skill_view(name='hunt-nodejs')
skill_view(name='hunt-springboot') skill_view(name='hunt-aspnet')
skill_view(name='hunt-laravel')   skill_view(name='hunt-k8s')

# 按流程
skill_view(name='hunt-ato')       skill_view(name='hunt-auth-bypass')
skill_view(name='hunt-jwt-crypto') skill_view(name='hunt-business-logic')
```

口语检索也行：`skill_find "SSRF 打云元数据"` / `skill_find "JWT alg none"`。

## 15 个 slash command 的对应

原仓库是 Claude Code 的斜杠命令，本库里对应到已有卡或流程：

```
command          本库对应
─────────────────────────────────────────────────────────
autopilot   →   engagement-dag-dryrun + run_engagement.py
chain       →   bug-chain-escalation-matrix
hunt        →   hunt-* 系列（按 class 挑）
intel       →   intel-ingest
pickup      →   engagement-resume-ops
recon       →   site-triage-fast + recon-toolchain-profiles
report      →   pentest-working-report
scope       →   engagement-scope-gating
surface     →   spa-js-api-mapping + api-recon-runtime-harvest
token-scan  →   github-secret-hunting
triage      →   triage-validation
validate    →   agent-evidence-gate + exploit-claim-verification
web3-audit  →   smart-contract-onchain-audit
remember    →   本库 memory
memory-gc   →   本库 memory
```

## 原仓库三句最有价值的话

1. **"skills add ~0 capability on benchmarkable tasks"** — 83 个 skill 加载给 agent，能力增益 ≈ 0，代价 12–15k token/agent。杠杆在引擎，不在卡数量。
2. **"A report that lists only findings silently implies everything else was checked and clean"** — 只报发现的报告，静默暗示其余都干净。这是渗透交付物最危险的默认。→ 覆盖率闸。
3. **"hunt-dispatch is an internal loader... intentionally not listed here"** — 分派器本身不承接任何攻击类，别把它算进映射表。

## 相关卡

- `cbh-engine-architecture` — 引擎架构 + 三张映射表（**先看这张**）
- `engagement-dag-dryrun` — 本库的 13 环状态机
- `hunt-*` 75 张 — 攻击类卡

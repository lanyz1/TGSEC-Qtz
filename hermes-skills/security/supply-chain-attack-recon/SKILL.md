---
name: supply-chain-attack-recon
aliases: ["先摸一遍流水线配置", "看看他们用了哪些开源组件", "SBOM里能不能挖出东西", "依赖清单扒到内网地址", "只做侦察先不投毒"]
description: GitHub Actions 注入面；SBOM 挖掘；只做侦察与识别；不做投毒发布；触发词；supply chain recon；dependency confusion；包名抢注；SBOM； 口语；External recon for software supplychain
sources: alex-birsan-dependency-confusion, supply-chain-research, github-actions-security, cisa-advisories, mandiant-tag, github-security-blog, snyk-research
report_count: 12
tags: [github-actions-injection, sbom-mining, dependency-confusion-check, typosquat-candidates, npm-pypi-org-presence]
---

> 完整原文（含完整 CVE 表 / 变体矩阵 / 命令全集）：`skill_view(name='supply-chain-attack-recon', file_path='references/full.md')`


<!-- split-index -->

## Section index

- [When to use](references/split-01-when-to-use.md)
- [The supply-chain attack surface map](references/split-02-the-supply-chain-attack-surface-map.md)
- [Step 1 — GitHub org discovery](references/split-03-step-1-github-org-discovery.md)
- [Step 2 — Enumerate public repos for sensitive artifacts](references/split-04-step-2-enumerate-public-repos-for-sensit.md)
- [Step 3 — Internal package-name discovery](references/split-05-step-3-internal-package-name-discovery.md)
- [Step 4 — Dependency-confusion vulnerability check](references/split-06-step-4-dependency-confusion-vulnerabilit.md)
- [Step 5 — Typosquat candidates (around external dependencies)](references/split-07-step-5-typosquat-candidates-around-exter.md)
- [Step 6 — GitHub Actions workflow injection scan](references/split-08-step-6-github-actions-workflow-injection.md)
- [Step 7 — Docker / container image registry mining](references/split-09-step-7-docker-container-image-registry-m.md)
- [Step 8 — SBOM / artifact metadata leakage](references/split-10-step-8-sbom-artifact-metadata-leakage.md)
- [Step 9 — Internal registry URL leakage](references/split-11-step-9-internal-registry-url-leakage.md)
- [Step 10 — npm/PyPI organizational presence](references/split-12-step-10-npm-pypi-organizational-presence.md)
- [Step 11 — Frontend and third-party dependency checks](references/split-13-step-11-frontend-and-third-party-depende.md)
- [Tooling](references/split-14-tooling.md)
- [Severity scoring guidance](references/split-15-severity-scoring-guidance.md)
- [Anti-patterns](references/split-16-anti-patterns.md)
- [What constitutes a deliverable finding](references/split-17-what-constitutes-a-deliverable-finding.md)
- [Bridge to neighboring skills](references/split-18-bridge-to-neighboring-skills.md)
- [External-only boundary check](references/split-19-external-only-boundary-check.md)
- [Real-world references](references/split-20-real-world-references.md)
- [Disclosed-case catalogue (citations)](references/split-21-disclosed-case-catalogue-citations.md)
- [Related Skills & Chains](references/split-22-related-skills-chains.md)

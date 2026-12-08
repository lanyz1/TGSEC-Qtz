---
name: recon-for-sec
aliases: ["从哪开始摸资产", "第一步先探什么", "资产测绘怎么铺开", "打点前先摸清家底"]
description: >-
  Entry P1 category router for reconnaissance and methodology. Use when mapping
  scope, discovering assets, fingerprinting technology, building endpoint
  inventory, and choosing the first high-value security testing path.（含 87 张归档子卡索引）
---

# Recon and Methodology Router

<!-- MERGED-INDEX:START -->
## 参考文件

本卡是索引/归档卡，`references/` 下共 **92** 件，不逐个列。

入口：
- `references/index-part-01.md`（11.6K）— 子卡索引 第 1/4 片（29 张，401-403-bypass-techniques → hunt-mfa-bypass）
- `references/index-part-02.md`（11.7K）— 子卡索引 第 2/4 片（22 张，hunt-subdomain → re-tls）
- `references/index-part-03.md`（11.5K）— 子卡索引 第 3/4 片（34 张，recon → web2-recon）
- `references/index-part-04.md`（593B）— 子卡索引 第 4/4 片（2 张，webapp-rebuild-from-recon → xunruicms-recon）
- `references/index.md`（474B）— 子卡索引（87 张，分 4 片，每片 ≤12KB）

取用方式：先用标题定位分片，再 `read_file` 打开对应文件。

## 归档子卡（已合并 87 张）

- 索引：`references/index.md`
- 加载：`skill_view(name='recon-for-sec', file_path='references/legacy/<name>.md')`
- 子卡脚本/字典仍在原目录（索引里给了绝对路径），可直接 `read_file` / `terminal`。
- **先按本卡判据决策**；本卡不够时才展开对应子卡，不要一次全读。
<!-- MERGED-INDEX:END -->


This is the starting router for new targets and unknown attack surfaces.

## When to Use

- You just received a new target and do not yet know what to test first
- You need to begin with asset discovery, tech fingerprinting, endpoint inventory, and test-route planning
- You want to build follow-up testing on structured methodology instead of random payload enumeration

## Skill Map

- [Recon and Methodology](../recon-and-methodology/SKILL.md)
- [Insecure Source Code Management](../insecure-source-code-management/SKILL.md) — .git/.svn/.hg exposure detection
- [Dependency Confusion](../dependency-confusion/SKILL.md) — Supply chain reconnaissance for internal package names

## Recommended Flow

1. First confirm in-scope assets and target type
2. Then perform asset discovery, port/service identification, technology fingerprinting, and endpoint collection
3. Route based on collected findings to [api-sec](../api-sec/SKILL.md), [auth-sec](../auth-sec/SKILL.md), [injection-checking](../injection-checking/SKILL.md), or [business-logic-vuln](../business-logic-vuln/SKILL.md)


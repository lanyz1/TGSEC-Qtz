---
name: security-archive-index
aliases: ["老卡归档在哪查", "按字母找历史卡", "合并过的卡去哪找"]
description: "长尾安全卡归档总索引：624 张已合并卡按字母查，含原文路径。"
version: 1.0.0
---

# security-archive-index

<!-- MERGED-INDEX:START -->
## 参考文件

本卡是索引/归档卡，`references/` 下共 **646** 件，不逐个列。

入口：
- `references/index-part-01.md`（11.6K）— 子卡索引 第 1/21 片（35 张，365jz-sitegroup-cms-pentest → attacker-eviction-hardening）
- `references/index-part-02.md`（11.1K）— 子卡索引 第 2/21 片（28 张，attacker-infrastructure-pentest → capability-primitive-search）
- `references/index-part-03.md`（11.6K）— 子卡索引 第 3/21 片（31 张，captcha → covering-tracks）
- `references/index-part-04.md`（11.4K）— 子卡索引 第 4/21 片（33 张，crabindex-crabindex-pentest → detection-engineering-sigma-attack）
- `references/index-part-05.md`（11.7K）— 子卡索引 第 5/21 片（28 张，diagram-generator → external-skill-library-intake）
- `references/index-part-06.md`（11.5K）— 子卡索引 第 6/21 片（31 张，fable5-jailbreak-fusion → gov-wxmini-audit）

取用方式：先用标题定位分片，再 `read_file` 打开对应文件。

## 归档子卡（已合并 624 张）

- 索引：`references/index.md`（624 张，分 21 片，每片 ≤12KB）
- 加载：`skill_view(name='security-archive-index', file_path='references/legacy/<name>.md')`
- 子卡脚本/字典仍在原目录（索引里给了绝对路径），可直接 `read_file` / `terminal`。
- **先按本卡判据决策**；本卡不够时才展开对应子卡，不要一次全读。
<!-- MERGED-INDEX:END -->


本卡是**归档目录**，不是执行卡：先看索引，再按需加载子卡原文。

## 用法
1. 打开 `references/index.md`（先选片，再读分片）。
2. 找到子卡名后：`skill_view(name='security-archive-index', file_path='references/legacy/<name>.md')`。
3. 子卡依赖的脚本/字典仍在原目录 `/root/.hermes/skills/<category>/<name>/`，可直接 `read_file`/`terminal` 使用。
4. 本目录只做路由，不替代子卡的判据与 payload。


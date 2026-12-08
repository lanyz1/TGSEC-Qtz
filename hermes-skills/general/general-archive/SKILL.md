---
name: general-archive
aliases: ["非安全类的卡放哪了", "模型部署的卡怎么找", "办公类技能去哪查"]
description: "非安全类技能归档：GitHub/创意/办公/模型部署/研究/邮件等 99 张已合并卡，按类查。"
version: 1.0.0
---

# 非安全技能归档

本卡是**归档目录**。子卡原文在 `references/legacy/<name>.md`，依赖文件仍在原目录（索引给了绝对路径）。

## 参考文件

本卡是索引/归档卡，`references/` 下共 **102** 件，不逐个列。

入口：
- `references/index-part-01.md`（14.6K）— 子卡索引 第 1/2 片（78 张，claude-code → llm-wiki）
- `references/index-part-02.md`（4.5K）— 子卡索引 第 2/2 片（21 张，ai-ide-ops → windows-scheduled-task-ops）
- `references/index.md`（307B）— 子卡索引（99 张，分 2 片，每片 ≤15KB）

取用方式：先用标题定位分片，再 `read_file` 打开对应文件。

## 用法
1. 打开 `references/index.md`，按类（github / creative / productivity / mlops / research / software-development / ...）找卡。
2. `skill_view(name='general-archive', file_path='references/legacy/<name>.md')`。
3. 子卡脚本/模板在原目录，可直接 `read_file` / `terminal`。

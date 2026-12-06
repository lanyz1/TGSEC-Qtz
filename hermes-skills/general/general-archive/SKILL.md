---
name: general-archive
aliases: ["非安全类的卡放哪了", "模型部署的卡怎么找", "办公类技能去哪查"]
layer: material
description: "非安全类技能归档：GitHub/创意/办公/模型部署/研究/邮件等 99 张已合并卡，按类查。"
version: 1.0.0
---

# 非安全技能归档

本卡是**归档目录**。子卡原文在 `references/legacy/<name>.md`，依赖文件仍在原目录（索引给了绝对路径）。

## 用法
1. 打开 `references/index.md`，按类（github / creative / productivity / mlops / research / software-development / ...）找卡。
2. `skill_view(name='general-archive', file_path='references/legacy/<name>.md')`。
3. 子卡脚本/模板在原目录，可直接 `read_file` / `terminal`。

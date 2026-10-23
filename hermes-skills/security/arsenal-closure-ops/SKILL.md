---
name: arsenal-closure-ops
description: Use when 吸收/复盘收尾：重建索引→检索验证→案例课→发布。
---

# arsenal-closure-ops — 技能库收尾闭环

外部包吸收完、战后复盘回写完、新建或拆分技能卡之后，都要跑这套收尾。
**落盘 ≠ 交付**：只 patch 技能卡不重建索引，新卡根本检索不到，等于白加。

## 六步闭环（缺一步主人会问「ops 还差吗」）

### 1. 军械库重建三连

```bash
cd /root/.hermes/arsenal
python3 arsenal_build.py    # total 应 = 原数 + 新增卡数
python3 vuln_build.py       # entries 递增 + zero=true
python3 selftest.py         # 路由回归应 30/30
```

参考基线（2026-10-22）：arsenal 2,176 张（enabled 377 / disabled 1,799）；vuln 8,007 条；selftest 30/30。

### 2. 实测检索命中（别凭「应该能搜到」）

```bash
python3 /root/.hermes/arsenal/skill_find.py "<新卡关键词>" --phase recon
```

- ⚠️ **看完整 hits 列表，别 `head -6`** —— 实测新卡排在**第 2 位**，被 head 截断后误判成「没进索引」，白折腾一轮
- `[E]` = enabled → 直接 `skill_view(name)`
- `[D]` = 禁用归档 → 走该行 `load:` 给的 `catalog` + `references/legacy/<卡名>.md`
- 新卡描述太素时会被归档老卡压分：把关键词（产品名/症状/手法名）写进 description 与正文首段即可上浮

### 3. 案例课回写

TTP 进技能卡解决的是「知道怎么做」；同面开打时还需要 case 才能「看过别人怎么做」。

- 位置：`TGSEC-Qtzuu/domains/<面>/case-lessons/<slug>.md`
- 格式：**一句话 / 链 / 判据表 / 边界坑 / 检查清单**
- case 与 TTP 分工：技能卡写可复用打法，案例课写这一场的完整攻击顺序与死路
- 原文全文不入库；凭据/PII 一律 `[REDACTED]`

### 4. 索引计数用实数

```bash
cd /root/TGSEC-Qtzuu
find domains -path "*/case-lessons/*.md" ! -name "README.md" | wc -l
```

各域 `README.md` 会混进口径——实测把 142 篇写成 143（含 README 的口径）。CASE-INDEX 头部计数、增补日期、末尾表格三处要同步改。

### 5. 推前扫敏感串

用 `search_files` 工具跑：`tga_|tgb_|BEGIN (RSA|OPENSSH) PRIVATE|sk-[A-Za-z0-9]{20}`。
复杂内联 grep 正则会触发 hardline 拦截——写成脚本或用 `search_files`，别在 terminal 里硬拼多分支正则。

命中先看是不是**方法论/检测规则文本**（如 dork 词表里的 `BEGIN RSA PRIVATE KEY` 字符串），那不算泄露。

### 6. 定向 add + push

```bash
git add <本次改的每一个文件，逐个列名>
git commit -m "ingest: <批次> -> N case-lessons; CASE-INDEX a->b"
git push origin HEAD
```

- **`git add .` 禁止**：工作区常年有 `docs/playbooks/`、`docs/learning/` 类历史残留，一把 add 全推上去
- 推完核对 `git log --oneline -1` 与 push 输出的 commit 区间

## 交付账本要含

重建后张数 / vuln 条数 / selftest 结果 / 新增课名单 / CASE-INDEX 前后值 / commit 区间。

**报账时说清「还差什么」**：能自动化的都跑完；剩下的只有人工选择项（清原件、清未跟踪文件），一句话列出来让主人决定，不要自己擅自删。

## 反模式

- ❌ 吸收完只回一句「已落位 35 处」，不重建索引 → 新卡等于不存在
- ❌ 拿 `head -6` 的检索结果下结论
- ❌ 手算课数（139+4=143），不跑 `find`
- ❌ 用 `git add .` 收拾工作区
- ❌ 把「要不要清原件/清残留」也当成待办拖着 —— 明确抛给主人一句话

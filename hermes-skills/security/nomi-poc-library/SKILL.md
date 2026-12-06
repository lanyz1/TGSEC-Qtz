---
name: nomi-poc-library
aliases: ["按CVE找PoC", "nomi库里查一下有没有", "本地有没有现成利用", "上游仓库和本地副本对一下"]
description: Use when 要按 CVE 找 PoC 执行：查本地 nomi 全量库三层（索引卡/上游仓/本地副本）。
metadata:
  hermes:
    tags: nomi nomi-sec poc-in-github cve poc exploit 本地副本 索引卡 vuln_find 0day 1day 拉取 按需拉取 on-demand clone 补货 台账
---

# nomi-poc-library — 11,444 CVE 全量 PoC 库的取货流程

## 什么时候用
拿到一个 CVE 号（或产品+版本要反查 CVE）要 PoC 复现/利用时。先查本库，再考虑 GitHub 现搜。

## 三层口径（先认层，别把索引卡当可执行 PoC）

| 层 | 内容 | 位置 | 量（2026-11-22） |
|---|---|---|---|
| L0 CVE 全量元数据 | NVD 2025/2026 全部 CVE：CVSS/严重度/CWE/CPE 产品/描述，FTS5 全文检索 | `/root/cvefeed/cve_all.db` | 141,119 CVE（2025: 45,544 / 2026: 95,575；其中 6,312 有公开 PoC） |
| L1 索引卡 | 每 CVE 一 md：描述 + 上游 repo 链接 + 本地副本清单 | `TGSEC-Qtzuu/domains/0day-exploits/poc-catalog/nomi-index/<CVE>.md` | 13,760 张 |
| L2 上游仓 | nomi-sec/PoC-in-GitHub 索引的 repo 清单 | 同上卡内 `## PoC 仓库` | 11,444 CVE |
| L3 本地副本 | 只留实战碰过的，其余全按需 | `TGSEC-Qtzuu/domains/0day-exploits/_auto-poc/<CVE>/<owner__repo>/` | 7 CVE / 24 脚本 / 1.3M |

已全部刷进 `~/.hermes/arsenal/vuln.db`（kind=poc-file 14,910 / kind=poc-dir(auto-poc) 119）。

## 全量 CVE 索引（L0，2025-2026 全部可搜）

`vuln_find` 现在三路合并：本地 poc-dir → PoC 索引卡 → **NVD 全量元数据**（`kind=cve-meta`）。

```bash
vuln_find "CVE-2025-9999"            # 没 PoC 也出 CVSS/产品/CWE
vuln_find "chrome skia integer overflow"   # 产品/描述关键词直出 NVD 条目
python3 /root/cvefeed/build_cve_all.py     # 重拉 NVD 2025/2026 重建（先下载 nvdcve-2.0-<年>.json.gz）
```

- 有 PoC 的标 `has_poc=1`：`[CVE]` 行会提示 `vuln_find <CVE>` 直接拉取；无 PoC 的给 `poc_get.py <CVE> --repo owner/name` 手动指定。
- FTS5 查询：多词默认 AND，无结果自动降 OR；`order by bm25`。
- 元数据来源 NVD 2.0 feed；重建 50s / 276MB（含 FTS）。

## 取货：一条命令

```bash
vuln_find "CVE-2026-48519" --top 3
# [POC] 本地 PoC 副本 (1 脚本)
#   dir: .../_auto-poc/CVE-2026-48519
#   files: lukehebe__IBM-Langflow-CVE-2026-48519-poc/rce.py
#   run:  cd .../CVE-2026-48519 && python3 .../rce.py
#   read: read_file('.../_auto-poc/CVE-2026-48519')
```

- 返回 kind=poc-dir → 有本地副本，直接按 `run:` 跑（先 `read` 目录里的 README 确认参数）。
- 只返回 poc-file（nomi-index 卡）→ 只有上游链接：`git clone --depth 1 https://github.com/<repo>` 再读 README。
- 产品反查：`vuln_find "langflow rce"` / `vuln_find "WordPress 插件名"`。

## 取货：按需拉取（默认策略，2026-11-22 起）

磁盘只剩 ~5.5G，全量 L3 缺口 10,683 CVE ≈ 41G，**不预拉整库**。同一个 CVE 查第二次直接用本地副本。

```bash
vuln_find CVE-2026-0013             # 精确 CVE 且本地无副本 → 自动 [PULL] 后返回 poc-dir
vuln_find CVE-2026-0013 --no-pull   # 只看索引卡，不联网
python3 /root/poc_get.py CVE-2026-0013                     # 手动单拉（--json / --no-db）
python3 /root/poc_get.py CVE-2026-0013 --repo owner/name   # 指定仓库
```

`poc_get.py` 取源顺序：`nomi_index.json` → `poc_search.jsonl`（nomi 未收录、GitHub 匿名搜出来的）→ GitHub 现搜一次；最多试 3 个仓库，depth-1，磁盘 <1G 拒拉；成功后立刻 upsert `vuln.db`（kind=poc-dir，含脚本清单+README 摘要），下一次 `vuln_find` 直接命中 poc-dir。日志 `/root/poc_get_log.jsonl`。

盘点/刷库（增量补货后跑）：

```bash
python3 /root/poc_local_inv.py      # 盘点副本 → poc_local_inventory.jsonl
python3 /root/refresh_local_poc.py  # 刷进 vuln.db（先 --dry）
python3 /root/gen_nomi_ledger.py    # CVE 级台账 CSV
```

批量克隆 `poc_clone_l3.py` 保留，只在明确要预拉某年段时用（磁盘 <3G 自停）；日常不要开。

## 索引优先（2026-11-22 07:23 再精简）

本地副本从 111 CVE / 414M 再砍到 **7 CVE / 1.3M**（只留会话里真碰过的），其余 767 个全在 manifest 里，随时按需拉。

`vuln_find` 同步做了内存优化：不再 `SELECT *` 全表载入 Python。

- 精确 CVE → 走 `idx_cve`，只取命中行；关键词 → SQL 先过滤（≤4000 候选，poc-dir 优先排序）再打分。
- 实测：精确查 71MB→22MB RSS、0.33s→0.09s；关键词查 ~0.4s / 35MB。

索引本体不动：13,760 张 L1 卡（55M md）+ vuln.db（22k 条）就是查询面，不占内存。

## 保留集策略（两次修剪汇总）

- 第一轮：774 → 111（专属卡/家族矩阵/案例/会话）
- 第二轮：111 → **8**（只按会话/拉取记录），腾出 3.5G 总计，根分区 9.0G 可用
- 全部被删项写 manifest：`/root/poc_pruned_manifest_20261122.jsonl` + `_b.jsonl`（767 行含上游 repo）

修剪/恢复：

```bash
python3 /root/poc_prune_index_only.py          # dry-run：只留会话碰过的
python3 /root/poc_prune_index_only.py --apply  # 真删 + 清 vuln.db + 写 _b manifest
python3 /root/poc_keep_core.py                 # （可选）要留“专属卡家族”那档时重算
python3 /root/poc_restore.py --list            # 看 767 个被修剪项
python3 /root/poc_restore.py --year 2026 --limit 20
python3 /root/poc_restore.py CVE-2012-1823
```

manifest：`/root/poc_pruned_manifest_20261122.jsonl`（664 行，含上游 repo，删了也能原样拉回）。

按需拉过的 CVE 会留在本地（用得多的自动长进保留集）；下次腾盘重跑 `poc_keep_core.py` → `poc_prune_apply.py --apply` 再砍一轮。

日志: `/root/poc_clone_l3_log.jsonl`；缺口计算: `/root/poc_gap.py`（注意：nomi-index 卡入库后 `missing` 口径会被算成 0，L3 缺口要用 nomi_index 减本地目录）。

## 磁盘账（硬约束）

- 平均 3.8 MB/CVE；全量 L3 剩余 10,683 CVE ≈ 41 GB。根分区现在 **9.0 GB 可用**（两轮修剪后）。
- 策略：**索引常驻 + 副本按需**。`vuln_find` 查索引（精确 CVE 走 idx_cve，0.09s / 22MB），命中没本地副本就自动 `[PULL]`（~2.5s）；拉过的留在本地，下轮修剪按会话使用再判定。
- 台账/进度：`TGSEC-Qtzuu/domains/0day-exploits/NOMI-ABSORB-STATUS-20261122.md`、`NOMI-POC-LEDGER-20261122.csv`。

## 坑

- 上游 repo 会删/转私有（2026 新洞尤其），clone 失败是常态，换第二个 repo；`poc_clone.py` 每 CVE 挑 2 个、L3 挑 1 个。
- `gen_poc_card_all.py` 生成的卡里 title 可能是 `info:`（取自库内条目），检索靠 CVE 号/描述词，不靠 title。
- 中文卡里贴真 CVE 号会被显示层打码成 `CVE-2026-[PWD]`，脚本里从 `nomi_index.json` 取键，别手打。

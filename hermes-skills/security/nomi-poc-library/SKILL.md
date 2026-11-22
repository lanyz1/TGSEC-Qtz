---
name: nomi-poc-library
description: Use when 要按 CVE 找 PoC 执行：查本地 nomi 全量库三层（索引卡/上游仓/本地副本）。
metadata:
  hermes:
    tags: nomi nomi-sec poc-in-github cve poc exploit 本地副本 索引卡 vuln_find 0day 1day 拉取 clone 台账
---

# nomi-poc-library — 11,444 CVE 全量 PoC 库的取货流程

## 什么时候用
拿到一个 CVE 号（或产品+版本要反查 CVE）要 PoC 复现/利用时。先查本库，再考虑 GitHub 现搜。

## 三层口径（先认层，别把索引卡当可执行 PoC）

| 层 | 内容 | 位置 | 量（2026-11-22） |
|---|---|---|---|
| L1 索引卡 | 每 CVE 一 md：描述 + 上游 repo 链接 + 本地副本清单 | `TGSEC-Qtzuu/domains/0day-exploits/poc-catalog/nomi-index/<CVE>.md` | 13,760 张 |
| L2 上游仓 | nomi-sec/PoC-in-GitHub 索引的 repo 清单 | 同上卡内 `## PoC 仓库` | 11,444 CVE |
| L3 本地副本 | 已 clone 可跑的仓库 | `TGSEC-Qtzuu/domains/0day-exploits/_auto-poc/<CVE>/<owner__repo>/` | 492 CVE / 14,592 脚本 / 1.85G |

已全部刷进 `~/.hermes/arsenal/vuln.db`（kind=poc-file 13,760 / kind=poc-dir 608）。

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

## 补货：批量克隆

```bash
python3 /root/poc_clone_l3.py 200       # 最多 200 个 CVE，2026→ 年份倒序，每 CVE 1 仓，磁盘 <3G 自动停
python3 /root/poc_local_inv.py           # 盘点现有副本 → poc_local_inventory.jsonl
python3 /root/refresh_local_poc.py       # 把副本刷进 vuln.db（先 --dry 看量）
python3 /root/gen_nomi_ledger.py         # 输出 CVE 级台账 CSV
```

日志: `/root/poc_clone_l3_log.jsonl`；缺口计算: `/root/poc_gap.py`（注意：nomi-index 卡入库后 `missing` 口径会被算成 0，L3 缺口要用 nomi_index 减本地目录）。

## 磁盘账（硬约束）

- 平均 3.8 MB/CVE；全量 L3 剩余 10,962 CVE ≈ 41 GB。根分区只剩 ~6 GB。
- 策略：按年份倒序拉到 3G 水位；旧 CVE（≤2020）基本带公开 exploit-db 替代，按需拉。
- 台账/进度：`TGSEC-Qtzuu/domains/0day-exploits/NOMI-ABSORB-STATUS-20261122.md`、`NOMI-POC-LEDGER-20261122.csv`。

## 坑

- 上游 repo 会删/转私有（2026 新洞尤其），clone 失败是常态，换第二个 repo；`poc_clone.py` 每 CVE 挑 2 个、L3 挑 1 个。
- `gen_poc_card_all.py` 生成的卡里 title 可能是 `info:`（取自库内条目），检索靠 CVE 号/描述词，不靠 title。
- 中文卡里贴真 CVE 号会被显示层打码成 `CVE-2026-[PWD]`，脚本里从 `nomi_index.json` 取键，别手打。

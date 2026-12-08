# 按需拉取型 PoC 库：终态、脚本、修剪与验收

2026-11-22 定稿。适用范围：nomi-sec 全量索引落库后的本地副本管理（任何「索引几万条、代码层按需拉」的语料库同构）。

## 1. 终态数字（可当基线对照，别背成目标）

| 层 | 内容 | 位置 | 量 |
|---|---|---|---|
| L0 | NVD 2025/2026 全量元数据（FTS5） | `/root/cvefeed/cve_all.db` | 141,119 CVE / 6,312 有 PoC |
| L1 | 每 CVE 一张索引卡 | `TGSEC-Qtzuu/domains/0day-exploits/poc-catalog/nomi-index/` | 13,760 张 / 55M |
| L2 | 上游 repo 链接（卡内） | 同上 `## PoC 仓库` | 11,444 CVE |
| L3 | 本地可执行副本 | `.../0day-exploits/_auto-poc/<CVE>/<owner__repo>/` | 7 CVE / 24 脚本 / 1.3M |

- `vuln.db`：`kind=poc-file` 14,910、`kind=poc-dir` 119、`kind=cve-meta` 141k。
- 全程修剪：774 CVE / 3.3G → 111 / 414M → 7 / 1.3M，累计腾 ~3.5G，根分区 9.0G 可用。
- 平均体积 3.8 MB/CVE ⇒ 剩余 10,683 CVE ≈ 41G，**全量预拉永远不可行**。

## 2. 脚本清单（都在 /root）

| 脚本 | 作用 |
|---|---|
| `poc_get.py <CVE> [--repo o/n] [--json] [--no-db]` | 单 CVE 按需拉取；源序 nomi_index.json → poc_search.jsonl → GitHub 现搜；最多 3 仓、depth-1、磁盘 <1G 拒拉；成功即 upsert `vuln.db`；日志 `poc_get_log.jsonl` |
| `poc_keep_core.py` | 重算保留集（证据源：专属 CVE 卡 / 家族矩阵 / case-lessons / 拉取日志） |
| `poc_prune_index_only.py [--apply]` | 最激进一档：只留会话真碰过的；dry-run 先看 keep/drop 与 MB |
| `poc_prune_apply.py [--apply]` | 通用修剪：删目录 + 清 `vuln.db` 失效 `poc-dir` 行 + 写 manifest |
| `poc_restore.py [--list] [--year N] [CVE]` | 按 manifest 原样拉回 |
| `poc_local_inv.py` → `refresh_local_poc.py [--dry]` | 盘点目录树脚本清单 → 回填 `poc-dir` 的 files/excerpt（顺序不能反，rebuild 会冲掉） |
| `gen_nomi_ledger.py` | CVE 级台账 CSV |
| `poc_gap.py` | 缺口计算（注意口径，见 §5） |

## 3. 保留集证据源：合法 vs 污染

| 证据源 | 判定 |
|---|---|
| 卡名带 CVE 的专属技能卡 | ✅ |
| `FAMILY-CVE-MATRIX.md` 点名的家族主力 | ✅ |
| `poc_get_log.jsonl` 真拉过的 / 会话里用过的 | ✅ |
| `case-lessons/` 明确点名的 CVE | ✅ |
| `CVE-MASTER*` / `*LEDGER*` / `*STATUS*` / `poc-catalog/**` | ❌ 批量台账，列了全部 CVE |
| 全仓 `grep -r 'CVE-20'` 一把梭 | ❌ 实测 774 个里 770 被判保留，修剪白做 |

## 4. 修剪 SOP（可逆）

```bash
python3 /root/poc_prune_index_only.py            # dry-run：打印 keep / drop / 释放 MB
# 确认后：
python3 /root/poc_prune_index_only.py --apply    # 删目录 + 清 vuln.db + 写 _b manifest
python3 /root/poc_restore.py --list | head       # 确认 manifest 可读
python3 /root/poc_restore.py CVE-2012-1823       # 抽样验证能原样拉回（~2.4s）
```

硬规则：**manifest 先落盘再删**；删目录同轮清 `vuln.db` 的 `poc-dir` 行（否则 `vuln_find` 返回不存在的路径）；`.gitignore` 里已排除 `_auto-poc/`，副本不入库。

## 5. 验收与坑

```bash
# 查询内存/耗时（精确 CVE）
/usr/bin/time -v vuln_find "CVE-2026-48519" --no-pull --top 1 2>&1 | grep -E "Maximum resident|Elapsed"
# 本地副本数
ls /root/TGSEC-Qtzuu/domains/0day-exploits/_auto-poc | wc -l
# 库行一致性（无指向空目录的行）
python3 -c "import sqlite3,os;d=sqlite3.connect('/root/.hermes/arsenal/vuln.db');r=d.execute(\"select count(*) from entries where kind='poc-dir'\").fetchone()[0];print('poc-dir rows',r)"
```

- **`vuln_find` 默认自动联网**：精确 CVE 无本地副本时 `[PULL]` ~2.5s；盘点/对账/批量查询加 `--no-pull`。
- **全表载入是真开销**：改造前 `SELECT * FROM entries` = 71MB RSS / 0.33s；SQL 侧过滤后 22MB / 0.09s。
- **`poc_gap.py` 的 missing 口径自毁**：索引卡以 `poc-file` 入库后 missing 立刻为 0；真实 L3 缺口 = `nomi_index` CVE 集合 − `_auto-poc/` 目录集合。
- **卡改完必须刷库**：`rebuild_if_stale.py` 不跑，tags/desc/headings 不进 `arsenal.db`，检索等于没改。
- **改卡后 tags 缩进**：嵌套形态 `metadata:` → `hermes:` → `tags:` 必须 4 空格；2 空格会让 tags 静默变空串。验：`select name,tags from skills where name='<卡>'`。
- **共享机提交纪律**：只 `git add` 自己改的路径；别的执行体留下的 `tools/ops/*.py` 脏文件不 add、不 stash。技能卡先 `cp` 到 `TGSEC-Qtzuu/hermes-skills/<cat>/<卡>/SKILL.md` 再 add。

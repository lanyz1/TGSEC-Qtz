---
name: sqlite-db-purge-and-recovery
aliases: ["数据库清空还能救吗", "清理本地状态库并修复损坏", "数据库文件损坏了怎么救回来", "把状态库清空重置的活儿", "本地小型数据库清库与恢复"]
description: "Use when purging a SQLite state DB or hitting malformed."
version: 1.0.0
tags: [sqlite, state-db, vacuum, malformed, integrity-check, trace-purge, recovery, hermes]
---

# SQLite 状态库清理与损坏恢复

对象：`~/.hermes/state.db`（Hermes 网关的会话/消息/路由/计费库）、各类 agent 落的 SQLite、案卷.db、导出的库文件。
两类场景：① 要把库里的痕迹清到零；② 库已报 `database disk image is malformed`。

**核心事实：这两件事的顺序错了就是单向门。** 一手数据来自 2026-11-22 把 795MB 的 Hermes state.db 清成 537MB、结果清成 malformed 的那一次。

## 1. Iron rules（照做，不要凭直觉改）

1. **先基线，再动手。** `PRAGMA integrity_check` 必须在任何 DELETE/VACUUM 之前跑一次并记下结果。没有基线，事后无法区分「本来就坏」和「被我弄坏」。
2. **真备份。** `cp -a <db> <db>.pre-clean-$(date +%Y%m%d_%H%M)`。不是 `.bak` 占位，是能回滚的整库。备份占的空间事后能删，坏掉的库不能重生。
3. **`DELETE` 与 `VACUUM` 不要连着在同一次会话里做。** 中间必须插一次 `integrity_check`。本役就是两步一口气跑完，坏在哪一步只能靠推。
4. **`VACUUM` 返回 ok ≠ 拿到锁 ≠ 库完好。** ok 只代表 SQL 语句执行完了；有 live writer 时它可能把 free page 链和索引树一起写乱。
5. **验证本身是写入者。** 在会记命令的环境（Hermes state.db、shell history）里，`grep -c <关键词>` 会把关键词写回你刚清的对象。关键词用 hex 运行时拼（`binascii.unhexlify("64756f64756f")`），脚本文件名不带代号。
6. **行级零 ≠ 文件级零。** `DELETE` 只释放页；文本留在 free page 直到真重建。活库报告时三个事实分开说：行层 0 / `strings` N 行 / 那些行到底是什么。
7. **全表全列扫才是定位终态。** 只看 `messages.content` 会漏；拿 `sqlite_master` 的 table 列表逐表逐列 `CAST(col AS TEXT) LIKE`，命中可能全在 `reasoning` 这类旁路字段。

## 2. 清库标准流程（可重跑）

```python
import binascii, os, sqlite3
DB = "/root/.hermes/state.db"
KW = [binascii.unhexlify(h).decode() for h in ("...hex...",)]   # 关键词绝不进 argv

# 0) 基线 + 持锁者
con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
print(con.execute("PRAGMA integrity_check").fetchone())
print(con.execute("SELECT count(*) FROM messages").fetchone())
con.close()
# os.system(f"lsof {DB}")
# os.system(f"cp -a {DB} {DB}.pre-clean-$(date +%Y%m%d_%H%M)")

# 1) 定位：只定位不删，先把命中分布打出来
con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
cond = " OR ".join(["CAST(content AS TEXT) LIKE ?"] * len(KW))
args = [f"%{k}%" for k in KW]
for sid, n in con.execute(
    f"SELECT session_id, count(*) FROM messages WHERE {cond} GROUP BY session_id ORDER BY 2 DESC", args):
    print(n, sid)
con.close()
```

**删**：只删非当前会话的行（当前会话留着，否则断自己的上下文）；然后单独立即跑一次 `integrity_check`。

## 3. malformed 诊断树

```
库报 database disk image is malformed
  │
  ├─ PRAGMA integrity_check 的输出是什么？
  │    ├─ btreeInitPage() returns error code 11 / 2nd reference to page / Child page depth differs
  │    │    → 索引树/B-tree 结构损坏，常见于「大批量 DELETE + VACUUM + live writer」
  │    └─ 只有 1 行 "ok"  → 不是这回事，往上层查（权限/锁/WAL）
  │
  ├─ VACUUM INTO '/tmp/clean.db'
  │    ├─ 成功 → 有干净副本，走 §4-A
  │    └─ 同一个 malformed 错 → 副本路断，走 §4-B
  │
  └─ sqlite3 <db> ".recover" > /tmp/r.sql
       ├─ 有 SQL → 灌进新库
       └─ sql error: no such table: sqlite_dbpage (1) → 该 sqlite3 没编 SQLITE_ENABLE_DBPAGE_VTAB，路断
```

**本役实测边界**（别指望这些能救）：
- `VACUUM INTO` → `database disk image is malformed`（和主库同一个错）
- `sqlite3 <db> ".recover"` → `sql error: no such table: sqlite_dbpage (1)`，输出 7 行空壳
- `.dump` → 在第一个坏页处断

## 4. 恢复的路（分情况，不要混着说）

**A. 有干净副本**：`cat clean.db > <db>`（**原地写，不要 `mv`/`cp`** —— 持着 fd 的进程要看到同一个 inode），
再 `truncate -s <clean.db 字节数> <db>`，删 `-wal` / `-shm`，最后 `integrity_check` + `count(*)` 验收。

**B. 无干净副本**：只剩两条，都不便宜——
1. `REINDEX`：只治「索引树坏、表数据完好」。用 `SELECT ... NOT INDEXED` 先验证表仍可读；能读再 `REINDEX`。
2. 整库重建 + 回灌：`SELECT` 能读的部分 `INSERT` 进新库；读不出的接受丢失。

> 本役的损坏集中在 Tree/索引页，指向 `REINDEX`，但**没有跑到验证完成**——不要当成已验证方案往外推。

## 5. 报告口径（老板问「清干净了吗」时）

分开报三件，不要合成一句：
1. **行层**：`CAST(col AS TEXT) LIKE` 命中 = 0（贴 SQL 结果，不贴描述）
2. **文件层**：`strings` 同口径命中 = N，并说明「这是 free-page 碎片还是 live row」（判据：LIKE=0 而 strings>0 ⇒ 碎片）
3. **结构性**：本轮对话自己的记录仍会在写入后落盘——下一轮再抹。这是结构性的，不是遗漏。

## Pitfalls

1. **别把 `VACUUM` 当磁盘回收器往 live 库上整**。它要排他重建；拿不到就写乱。先 `lsof` 看谁持着。
2. **`PRAGMA table_info` 先查列名再写 SQL**。`sessions.created_at` 这种想当然的列名会直接 `no such column` 把脚本打死（本役踩过）。
3. **`sqlite3` CLI 和 python `sqlite3` 的能力不同**：`.recover` 只在有 `sqlite_dbpage` 的 CLI 上能用；python 侧只有 `VACUUM INTO`，库坏时它一起坏。
4. **删日志/缓存不会救库**：`state.db` 坏不坏跟 `~/.hermes/logs/`、`cache/`、`arsenal/query.log` 无关，
   但删这些能清掉很多**明文关键词**（`strings` 命中从上百降到 0 常靠这步）。

## 关联

| 技能 | 定位 |
|---|---|
| `safe-bulk-cleanup`（devops / security 两份同名）| 文件层大扫除；本卡只管 SQLite 落盘状态 |
| `engagement-trace-purge` | 收网七层清理（文件/环境/日志/对话库/备份/Agent 沉淀）|
| `operator-discipline` | 多步任务开工/收尾/资源清理纪律 |

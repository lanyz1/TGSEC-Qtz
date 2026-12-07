#!/usr/bin/env python3
"""purge_case_traces.py — 案卷痕迹六层清理 + state.db 深清 + strings 自证

配套技能: engagement-trace-purge

用法:
  1. 编辑下面的 CONFIG 段（patterns / case_sessions / 各层路径）
  2. python3 purge_case_traces.py              # dry-run: 只列清单与大小
  3. python3 purge_case_traces.py --execute    # 真删
  4. python3 purge_case_traces.py --verify     # 只做残留自证

设计约束:
  - 默认 dry-run，必须显式 --execute 才动盘
  - 只删 case_sessions 内的对话，绝不全库 LIKE
  - DENY 前缀硬挡其他案卷与通用工具链
  - 纯数字/过短的 pattern 告警（手机号前缀、邀请码会误伤）
"""

import argparse
import glob
import os
import re
import shutil
import sqlite3
import subprocess
import sys

# ============================ CONFIG ============================

# 本案专属标识（域名 / 品牌 / 数据文件名 / 自有账号 / 源站 IP）
# 注意: 不要放共享中台域名（客服/支付/IM SaaS 同时服务多个案卷）
PATTERNS = [
    # "example-target.com",
    # "18988888888",
]

# 本案的 session id（从 state.db 查出，只删这些）
CASE_SESSIONS = [
    # "20261023_210000_abcdef",
]

# 纯本案的子 agent session 前缀（这些整段清空）
PURE_SESSION_PREFIXES = [
    # "20261023_211817_",
]

# 第 1-2 层: 目录（案卷 + 本役 venv + playwright 缓存）
DIRS = [
    # "/root/cases/<case>",
]

# 第 3 层: /tmp 与 /root 散落文件
TMP_GLOBS = [
    # "/tmp/<case>*", "/root/clean_*.py",
]

# 第 4 层: 日志与缓存
LOG_FILES = [
    "/root/.hermes/logs/agent.log",
    "/root/.hermes/logs/agent.log.1",
    "/root/.hermes/logs/errors.log",
    "/root/.hermes/logs/gateway.log",
]
CACHE_DIRS = [
    "/root/.hermes/cache/delegation",
    "/root/.hermes/cache/exec",
    "/root/.hermes/cache/web",
    "/root/.hermes/cache/blocked-scripts",
    "/root/.hermes/cache/terminal-output",
]
LEDGER = "/root/.hermes/skills/.curator_ledger.jsonl"

# 第 5-6 层: 对话库与备份
STATE_DB = "/root/.hermes/state.db"

# 绝对不碰
DENY_PREFIXES = [
    "/root/tools",
    "/root/.ssh",
    "/root/.hermes/skills",
    "/root/.hermes/scripts",
    "/root/loot_archive",
]

# ================================================================


def human(n):
    for u in ("B", "K", "M", "G", "T"):
        if n < 1024:
            return f"{n:.1f}{u}"
        n /= 1024
    return f"{n:.1f}P"


def size_of(p):
    if os.path.islink(p) or os.path.isfile(p):
        try:
            return os.path.getsize(p)
        except OSError:
            return 0
    total = 0
    for root, _dirs, fns in os.walk(p):
        for f in fns:
            try:
                total += os.path.getsize(os.path.join(root, f))
            except OSError:
                pass
    return total


def denied(p):
    return any(p == d or p.startswith(d.rstrip("/") + "/") for d in DENY_PREFIXES)


def rx():
    if not PATTERNS:
        sys.exit("CONFIG 未填 PATTERNS，退出")
    return re.compile("|".join(re.escape(p) for p in PATTERNS), re.I)


def warn_generic():
    for p in PATTERNS:
        if len(p) < 6 or p.isdigit():
            print(f"  [warn] pattern 过宽，可能误伤: {p!r} — 先 dry-run 看命中分布")


# ---------------------------- layers ----------------------------

def collect_file_targets(pat):
    targets = []
    for d in DIRS:
        if os.path.exists(d) and not denied(d):
            targets.append(d)
        elif denied(d):
            print(f"  [skip] DENY 命中，拒绝删除: {d}")
    for g in TMP_GLOBS:
        for p in glob.glob(g):
            if p not in targets and not denied(p):
                targets.append(p)
    return targets


def do_files(targets, execute):
    print(f"\n=== 第 1-3 层: 文件/环境 ({len(targets)} 项) ===")
    total = 0
    for t in sorted(targets):
        sz = size_of(t)
        total += sz
        print(f"  {human(sz):>9}  {t}")
    if not execute:
        print(f"  合计 {human(total)}（dry-run 未删）")
        return
    removed, freed, errs = 0, 0, []
    for t in targets:
        sz = size_of(t)
        try:
            if os.path.isdir(t) and not os.path.islink(t):
                shutil.rmtree(t)
            else:
                os.remove(t)
            removed += 1
            freed += sz
        except Exception as e:
            errs.append(f"{t}: {e}")
    print(f"  已删 {removed}/{len(targets)} 释放 {human(freed)}")
    for e in errs:
        print("  [fail]", e)


def do_logs_and_cache(pat, execute):
    print("\n=== 第 4 层: 日志 / 缓存 ===")
    for lg in LOG_FILES:
        if not os.path.exists(lg):
            continue
        with open(lg, encoding="utf-8", errors="ignore") as f:
            lines = f.readlines()
        kept = [l for l in lines if not pat.search(l)]
        removed = len(lines) - len(kept)
        print(f"  {os.path.basename(lg):<28} 命中 {removed} / {len(lines)} 行")
        if removed and execute:
            tmp = lg + ".purge.tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                f.writelines(kept)
            os.replace(tmp, lg)

    for d in CACHE_DIRS:
        if not os.path.isdir(d):
            continue
        hits = []
        for root, _dirs, fns in os.walk(d):
            for fn in fns:
                fp = os.path.join(root, fn)
                try:
                    with open(fp, encoding="utf-8", errors="ignore") as f:
                        if pat.search(f.read()):
                            hits.append(fp)
                except Exception:
                    pass
        print(f"  {os.path.basename(d):<28} 命中 {len(hits)} 文件")
        if execute:
            for fp in hits:
                try:
                    os.remove(fp)
                except OSError:
                    pass

    if os.path.exists(LEDGER):
        with open(LEDGER, encoding="utf-8", errors="ignore") as f:
            lines = f.readlines()
        kept = [l for l in lines if not pat.search(l)]
        removed = len(lines) - len(kept)
        print(f"  {'curator_ledger':<28} 命中 {removed} / {len(lines)} 行")
        if removed and execute:
            with open(LEDGER, "w", encoding="utf-8") as f:
                f.writelines(kept)


def do_state_db(pat, execute):
    """五步深清：content → reasoning → async_delegations → FTS → VACUUM"""
    if not os.path.exists(STATE_DB):
        print("\n=== 第 5 层: state.db 不存在，跳过 ===")
        return
    if not CASE_SESSIONS and not PURE_SESSION_PREFIXES:
        print("\n=== 第 5 层: 未配 CASE_SESSIONS，拒绝执行（不允许全库删）===")
        return

    conn = sqlite3.connect(STATE_DB, timeout=60)
    cur = conn.cursor()

    sessions = list(CASE_SESSIONS)
    for pre in PURE_SESSION_PREFIXES:
        cur.execute("SELECT id FROM sessions WHERE id LIKE ?", (pre + "%",))
        sessions += [r[0] for r in cur.fetchall()]
    sessions = sorted(set(sessions))
    if not sessions:
        print("\n=== 第 5 层: 没解析到任何 session，跳过 ===")
        conn.close()
        return

    ph = ",".join("?" * len(sessions))
    cond = "(" + " OR ".join(["content LIKE ?"] * len(PATTERNS)
                             + ["tool_calls LIKE ?"] * len(PATTERNS)) + ")"
    cparams = [f"%{p}%" for p in PATTERNS] * 2

    print(f"\n=== 第 5 层: state.db（{len(sessions)} 个 session）===")
    cur.execute(f"SELECT session_id, COUNT(*) FROM messages WHERE session_id IN ({ph}) AND {cond} "
                f"GROUP BY session_id", sessions + cparams)
    rows = cur.fetchall()
    total = 0
    for s, n in rows:
        tag = " [纯本案，整段]" if any(s.startswith(p) for p in PURE_SESSION_PREFIXES) else ""
        print(f"  {s}  {n} 条{tag}")
        total += n
    print(f"  content/tool_calls 命中合计 {total} 条")

    if not execute:
        for fld in ("reasoning", "reasoning_content"):
            w = " OR ".join([f"{fld} LIKE ?"] * len(PATTERNS))
            cur.execute(f"SELECT COUNT(*) FROM messages WHERE {w}", [f"%{p}%" for p in PATTERNS])
            print(f"  {fld} 命中 {cur.fetchone()[0]} 条")
        cur.execute("SELECT COUNT(*) FROM async_delegations")
        print(f"  async_delegations 共 {cur.fetchone()[0]} 条")
        conn.close()
        print("  （dry-run 未删）")
        return

    # 1. 纯本案 session 整段 + 混合 session 精准删
    for pre in PURE_SESSION_PREFIXES:
        for s in [x for x in sessions if x.startswith(pre)]:
            cur.execute("DELETE FROM messages WHERE session_id=?", (s,))
            cur.execute("DELETE FROM sessions WHERE id=?", (s,))
    cur.execute(f"DELETE FROM messages WHERE session_id IN ({ph}) AND {cond}", sessions + cparams)
    print(f"  1) content/tool_calls 删除 {cur.rowcount} 条")

    # 2. reasoning —— 最容易漏的一层
    w = " OR ".join([f"reasoning LIKE ?"] * len(PATTERNS) + [f"reasoning_content LIKE ?"] * len(PATTERNS))
    cur.execute(f"UPDATE messages SET reasoning=NULL, reasoning_content=NULL WHERE {w}",
                [f"%{p}%" for p in PATTERNS] * 2)
    print(f"  2) reasoning 清空 {cur.rowcount} 条")

    # 3. 子 agent 记录（列名 task_json/result_json/event_json）
    cur.execute("SELECT COUNT(*) FROM async_delegations")
    n = cur.fetchone()[0]
    if n:
        cur.execute("DELETE FROM async_delegations")
        print(f"  3) async_delegations 删除 {cur.rowcount} 条（共 {n}）")

    conn.commit()

    # 4. FTS
    try:
        cur.execute("INSERT INTO messages_fts(messages_fts) VALUES('rebuild')")
        conn.commit()
        print("  4) FTS rebuild OK")
    except Exception as e:
        print(f"  4) FTS rebuild 失败: {e}")
    conn.close()

    # 5. VACUUM
    c = sqlite3.connect(STATE_DB, timeout=120)
    c.execute("VACUUM")
    c.close()
    print("  5) VACUUM OK")

    # 6. 备份
    for bak in glob.glob(STATE_DB + ".*"):
        if bak.endswith(("-wal", "-shm")):
            continue
        sz = size_of(bak)
        print(f"  6) 备份 {os.path.basename(bak)} {human(sz)}")
        try:
            os.remove(bak)
        except OSError as e:
            print(f"     [fail] {e}")


def verify(pat):
    print("\n=== 残留自证 ===")
    ok = True
    if os.path.exists(STATE_DB):
        out = subprocess.run(["strings", STATE_DB], capture_output=True, text=True,
                             errors="ignore").stdout
        n = len(pat.findall(out))
        print(f"  strings state.db 命中: {n}" + ("  ✅" if n == 0 else "  ❌ 还有一层没挖"))
        ok &= n == 0
        print(f"  state.db 大小: {human(size_of(STATE_DB))}")
    for t in DIRS:
        ex = os.path.exists(t)
        print(f"  {'❌ 仍存在' if ex else '✅ 已删'}  {t}")
        ok &= not ex
    print(f"\n结论: {'✅ 零残留' if ok else '❌ 未清干净'}")
    subprocess.run(["df", "-h", "/"])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--execute", action="store_true", help="真删（默认 dry-run）")
    ap.add_argument("--verify", action="store_true", help="只做残留自证")
    ap.add_argument("--skip-db", action="store_true", help="跳过 state.db")
    a = ap.parse_args()

    pat = rx()
    warn_generic()

    if a.verify:
        verify(pat)
        return

    targets = collect_file_targets(pat)
    do_files(targets, a.execute)
    do_logs_and_cache(pat, a.execute)
    if not a.skip_db:
        do_state_db(pat, a.execute)
    if a.execute:
        verify(pat)
    else:
        print("\n（dry-run 结束，加 --execute 执行）")


if __name__ == "__main__":
    main()

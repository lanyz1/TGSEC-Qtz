#!/usr/bin/env python3
"""
壳/全文同步器（legacy_sync.py）
==============================
技能库是两级存储：
  现役壳   skills/<name>/SKILL.md        ← 检索命中、被编辑的那份
  归档全文 <catalog>/references/legacy/<name>.md  ← [D] 卡 load 时真正读的那份

两者是独立文件，改一边另一边不变。本脚本负责对账与同步。

  python3 legacy_sync.py --check           # 只报告
  python3 legacy_sync.py --sync            # 断差：壳新的覆盖；壳有新知识但更小的追加
  python3 legacy_sync.py --rebuild-fts     # 同步后重建 FTS
  python3 legacy_sync.py --check --json out.json

判据（--sync 的两种动作）：
  A. 壳 > 全文 且 全文独有行 ≤3（都是归档注记）→ 壳整体覆盖全文
  B. 全文 > 壳 但 壳独有非空行 >3            → 在全文末尾追加「## 壳层新增」，不覆盖
  C. 全文独有 >3 且 壳更大                   → 只追加，不覆盖（丢内容比不同步更糟）
"""
import sqlite3, os, sys, json, argparse, shutil

DB = os.environ.get("ARSENAL_DB", "/root/.hermes/arsenal/arsenal.db")
MARK = "## 壳层新增（2026-11-21 同步）"


def load(con):
    return con.execute(
        """select name, path, legacy from skills
           where status='disabled' and legacy is not null and legacy != ''"""
    ).fetchall()


def scan(con):
    res = {"overwrite": [], "append": [], "risky": [], "ok": 0, "missing": []}
    for name, p, l in load(con):
        if not (p and os.path.exists(p)) or not os.path.exists(l):
            res["missing"].append(name)
            continue
        sp, sl = os.path.getsize(p), os.path.getsize(l)
        a = [x for x in open(p, errors="replace").read().splitlines() if x.strip()]
        b = [x for x in open(l, errors="replace").read().splitlines() if x.strip()]
        sb = set(b)
        only_shell = [x for x in a if x not in sb]
        only_legacy = [x for x in b if x not in set(a)]
        if sp >= sl:
            if len(only_legacy) <= 3:
                if sp > sl:
                    res["overwrite"].append((name, sp, sl, len(only_shell)))
                else:
                    res["ok"] += 1
            else:
                res["risky"].append((name, sp, sl, len(only_legacy), len(only_shell)))
        else:
            if len(only_shell) > 3:
                res["append"].append((name, sp, sl, len(only_shell)))
            else:
                res["ok"] += 1
    return res


def do_sync(con, res):
    n1 = n2 = 0
    mp = {n: p for n, p, _ in load(con)}
    ml = {n: l for n, _, l in load(con)}
    for name, sp, sl, _ in res["overwrite"]:
        shutil.copyfile(mp[name], ml[name])
        n1 += 1
    for name, sp, sl, cnt in res["append"]:
        body = open(ml[name], errors="replace").read().rstrip()
        if MARK in body:
            continue
        a = [x for x in open(mp[name], errors="replace").read().splitlines() if x.strip()]
        b = set(x for x in open(ml[name], errors="replace").read().splitlines() if x.strip())
        only = [x for x in a if x not in b]
        open(ml[name], "w").write(body + "\n\n" + MARK + "\n\n" + "\n".join(only) + "\n")
        n2 += 1
    for name, sp, sl, n_leg, n_shell in res["risky"]:
        body = open(ml[name], errors="replace").read().rstrip()
        if MARK in body:
            continue
        a = [x for x in open(mp[name], errors="replace").read().splitlines() if x.strip()]
        b = set(x for x in open(ml[name], errors="replace").read().splitlines() if x.strip())
        only = [x for x in a if x not in b]
        open(ml[name], "w").write(body + "\n\n" + MARK + "\n\n" + "\n".join(only) + "\n")
        n2 += 1
    con.commit()
    return n1, n2


def rebuild_fts(con):
    cur = con.cursor()
    cur.execute("delete from body_fts")
    n = 0
    for sid, bp, p in cur.execute("select id, body_path, path from skills").fetchall():
        f = bp if bp and os.path.exists(bp) else p
        if not f or not os.path.exists(f):
            continue
        cur.execute("insert into body_fts(rowid,text) values(?,?)", (sid, open(f, errors="replace").read()))
        n += 1
    con.commit()
    cur.execute("insert into fts(fts) values('rebuild')")
    con.commit()
    return n


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--sync", action="store_true")
    ap.add_argument("--rebuild-fts", action="store_true")
    ap.add_argument("--json")
    a = ap.parse_args()
    con = sqlite3.connect(DB)
    if not (a.check or a.sync or a.rebuild_fts):
        ap.print_help(); return
    if a.check or a.sync:
        res = scan(con)
        print(f"覆盖型（壳更新，全文仅归档注记）: {len(res['overwrite'])}")
        print(f"追加型（壳有新知识，全文更大）  : {len(res['append'])}")
        print(f"需人工（全文独有>3行）          : {len(res['risky'])}")
        print(f"已同步                          : {res['ok']}")
        print(f"文件缺失                        : {len(res['missing'])}")
        for t in res["append"][:10]:
            print(f"   追加 +{t[3]:3d}行  {t[0]}")
        for t in res["risky"][:10]:
            print(f"   人工 全文独有{t[3]:3d}行 壳独有{t[4]:3d}行  {t[0]}")
        if a.json:
            json.dump(res, open(a.json, "w"), ensure_ascii=False, indent=1)
        if a.sync:
            n1, n2 = do_sync(con, res)
            print(f"\n已同步: 覆盖 {n1} 张 / 追加 {n2} 张")
            print(f"FTS 重建 {rebuild_fts(con)} 条")
    elif a.rebuild_fts:
        print(f"FTS 重建 {rebuild_fts(con)} 条")


if __name__ == "__main__":
    main()

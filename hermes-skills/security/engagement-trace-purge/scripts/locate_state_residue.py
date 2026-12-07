#!/usr/bin/env python3
"""locate_state_residue.py — 关键词到底藏在 state.db 的哪张表哪一列

用法:
  python3 locate_state_residue.py 3udk4f o8ycc6 htyyds
  python3 locate_state_residue.py --db /path/state.db kw1 kw2

为什么需要它: strings 命中 > 0 但 messages 查询为 0 —— 数据在别的表里。
实测 delivery_obligations.content 存着每一条发出的战报全文；按列名白名单去猜
必漏，本脚本对 **所有表 x 所有列** 做 CAST(col AS TEXT) LIKE，只读不写。

输出可直接用于构造 DELETE: HIT 行给出表名/列名/命中数/rowid 样本。
"""
import os
import sqlite3
import sys


def main():
    args = sys.argv[1:]
    db = "/root/.hermes/state.db"
    if "--db" in args:
        i = args.index("--db")
        db = args[i + 1]
        del args[i:i + 2]
    if not args:
        print(__doc__)
        return 1
    if not os.path.exists(db):
        print("no such db:", db)
        return 1

    c = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    cur = c.cursor()
    tabs = [r[0] for r in cur.execute("SELECT name FROM sqlite_master WHERE type='table'")]

    total = 0
    for t in tabs:
        try:
            cols = [r[1] for r in cur.execute(f"PRAGMA table_info('{t}')")]
        except Exception:
            continue
        for col in cols:
            where = " OR ".join([f'CAST("{col}" AS TEXT) LIKE ?' for _ in args])
            params = [f"%{k}%" for k in args]
            try:
                n = cur.execute(f"SELECT COUNT(*) FROM '{t}' WHERE {where}", params).fetchone()[0]
            except Exception:
                continue
            if not n:
                continue
            total += n
            print(f"HIT {t}.{col} = {n}")
            try:
                q = (f'SELECT rowid, substr(CAST("{col}" AS TEXT),1,200) '
                     f"FROM '{t}' WHERE {where} LIMIT 3")
                for rid, prev in cur.execute(q, params):
                    print("   rowid", rid, "->", str(prev).replace("\n", " ")[:180])
            except Exception:
                pass

    print("\n-- 非空表行数 --")
    for t in tabs:
        try:
            n = cur.execute(f"SELECT COUNT(*) FROM '{t}'").fetchone()[0]
        except Exception:
            continue
        if n:
            print(f"   {t}: {n}")

    print(f"\n总命中 {total}" + ("  <- 0 才算干净" if total == 0 else "  <- 按上面表名列名精准 DELETE，再 checkpoint + VACUUM"))
    c.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""state.db 关键词 purge —— 关键词走 hex 传入，避免把明文再次写回当前轮 tool_calls。

用法（后台跑，大库 727M 实测 30s~3min）：
    cp state_db_purge_hex.py /root/api_maintenance_task.py   # 中性名，别让同轮清���脚本命中
    python3 /root/api_maintenance_task.py 6c6379756e66656e66 6d73677333 ...

行为：
  1. 对 messages / delivery_obligations / async_delegations 三张表，**所有列** CAST(col AS TEXT) LIKE
     （不要按列名白名单猜，reasoning/tool_calls/task_json 都会漏）；
  2. 只删命中行，不按 session_id 整段删（混合作战会话里别的案卷同库共存）；
  3. rebuild messages_fts 与 messages_fts_trigram 两张索引（漏一张 = 纸面残留）；
  4. wal_checkpoint(TRUNCATE) → VACUUM（不做 = free pages 里 strings 照样能扫到）。

结案判据：最后一步自己跑 strings 复查，不是看本脚本的 exit code。
"""
import sqlite3
import sys

DB = "/root/.hermes/state.db"

def main() -> None:
    keys = [bytes.fromhex(h).decode("utf-8") for h in sys.argv[1:]]
    if not keys:
        print("usage: state_db_purge_hex.py <hexkw> [hexkw ...]")
        return
    print(f"keys={len(keys)}", flush=True)

    con = sqlite3.connect(DB, timeout=120)
    con.execute("PRAGMA busy_timeout=120000")
    cur = con.cursor()

    def cols(t: str):
        return [r[1] for r in cur.execute(f"PRAGMA table_info({t})")]

    total = 0
    for t in ("messages", "delivery_obligations", "async_delegations"):
        cs = cols(t)
        if not cs:
            continue
        for k in keys:
            cond = " OR ".join(f"CAST({c} AS TEXT) LIKE ?" for c in cs)
            params = [f"%{k}%"] * len(cs)
            n = cur.execute(f"SELECT COUNT(*) FROM {t} WHERE {cond}", params).fetchone()[0]
            if n:
                cur.execute(f"DELETE FROM {t} WHERE {cond}", params)
                con.commit()
                total += n
                print(f"{t} del {n}", flush=True)
    print(f"deleted={total}", flush=True)

    for fts in ("messages_fts", "messages_fts_trigram"):
        try:
            cur.execute(f"INSERT INTO {fts}({fts}) VALUES('rebuild')")
            con.commit()
            print(f"rebuild {fts}", flush=True)
        except Exception as e:  # 表可能不存在
            print(f"rebuild {fts} skip {e}", flush=True)

    cur.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    con.commit()
    print("checkpoint ok", flush=True)
    cur.execute("VACUUM")
    con.commit()
    print("VACUUM ok", flush=True)
    con.close()
    print("DONE", flush=True)


if __name__ == "__main__":
    main()

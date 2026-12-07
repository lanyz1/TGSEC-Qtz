#!/usr/bin/env python3
"""Read-only view of Hermes session history, for 'where did the last round stop?'.

Usage:
  python3 session_tail.py                  # 8 newest sessions + tail 30 of the newest
  python3 session_tail.py <session_id> 60  # tail 60 user/assistant messages of that session

Reads ~/.hermes/state.db in read-only mode; never writes.
"""
import json
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

DB = Path.home() / ".hermes" / "state.db"


def ts(v):
    return datetime.fromtimestamp(v, timezone.utc).strftime("%m-%d %H:%M") if v else "?"


def main():
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row

    args = sys.argv[1:]
    if args and not args[0].startswith("-"):
        sid = args[0]
        n = int(args[1]) if len(args) > 1 and args[1].isdigit() else 30
    else:
        rows = list(con.execute(
            "select id,title,message_count,last_activity_at,cwd "
            "from sessions order by last_activity_at desc limit 8"))
        for r in rows:
            print(f"{r['id']} | {ts(r['last_activity_at'])} | msgs={r['message_count']} | "
                  f"{r['title']} | cwd={r['cwd']}")
        if not rows:
            return
        sid, n = rows[0]["id"], 30
        print(f"\n=== tail of {sid} ===")

    msgs = list(con.execute(
        "select role,timestamp,content,tool_calls from messages "
        "where session_id=? and role in ('user','assistant') "
        "order by id desc limit ?", (sid, n)))
    for m in reversed(msgs):
        text = " ".join((m["content"] or "").split())[:600]
        tools = ""
        if m["tool_calls"]:
            try:
                names = [c.get("function", {}).get("name", "?") for c in json.loads(m["tool_calls"])]
                tools = " TOOLS=" + ",".join(names)
            except Exception:
                pass
        print(f"[{ts(m['timestamp'])}] {m['role']}: {text}{tools}")


if __name__ == "__main__":
    main()

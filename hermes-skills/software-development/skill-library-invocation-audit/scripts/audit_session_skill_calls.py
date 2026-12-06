#!/usr/bin/env python3
"""会话级技能调用审计 — 回答「渗透过程中到底调没调技能库/知识卡」。

用法:
    python3 audit_session_skill_calls.py               # 最近 5 个会话
    python3 audit_session_skill_calls.py <session_id>  # 指定会话
    python3 audit_session_skill_calls.py --all         # 全库

只读 ~/.hermes/state.db。表结构按 PRAGMA 自适应，不硬编码列名。
"""
import json
import os
import re
import sqlite3
import sys

DB = os.environ.get("HERMES_STATE_DB", os.path.expanduser("~/.hermes/state.db"))

CALL_RE = re.compile(r"skill_(view|find|manage)\s*\(\s*(?:name\s*=\s*)?['\"]([^'\"]+)['\"]")
FIND_RE = re.compile(r"skill_find(?:\.py)?\s+['\"]([^'\"]+)['\"]")
JSON_RE = re.compile(r'\{"name"\s*:\s*"(skill_view|skill_find|skill_manage)"')


def table_cols(cur, table):
    cur.execute("PRAGMA table_info(%s)" % table)
    return [r[1] for r in cur.fetchall()]


def first(cands, have):
    for c in cands:
        if c in have:
            return c
    return None


def sessions_map(cur):
    cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='sessions'")
    if not cur.fetchone():
        return {}
    cols = table_cols(cur, "sessions")
    idc = first(["id", "session_id"], cols)
    if not idc:
        return {}
    title = first(["title", "name"], cols)
    started = first(["started_at", "created_at", "ts"], cols)
    sel = ",".join([idc] + [c for c in (title, started) if c])
    out = {}
    for row in cur.execute("SELECT %s FROM sessions" % sel):
        t = row[1] if (title and len(row) > 1) else ""
        s = row[2] if (started and len(row) > 2) else ""
        out[str(row[0])] = (t, s)
    return out


def extract(txt):
    """从 tool_calls 文本抠出 (tool, arg)，保序去重；含 JSON 与调用式两种写法。"""
    items = []
    for m in CALL_RE.finditer(txt):
        items.append(("skill_" + m.group(1), m.group(2)))
    for m in FIND_RE.finditer(txt):
        items.append(("skill_find", m.group(1)))
    if not items:
        try:
            data = json.loads(txt)
        except Exception:
            data = None
        if isinstance(data, list):
            for call in data:
                fn = call.get("function", {}) if isinstance(call, dict) else {}
                name = fn.get("name", "")
                if not name.startswith("skill_"):
                    continue
                args = fn.get("arguments", "")
                try:
                    args = json.loads(args) if isinstance(args, str) else (args or {})
                except Exception:
                    args = {}
                arg = args.get("name") or args.get("query") or args.get("file_path") or "-"
                items.append((name, arg))
    out, seen = [], set()
    for it in items:
        if it not in seen:
            seen.add(it)
            out.append(it)
    return out


def main():
    argv = sys.argv[1:]
    if not os.path.exists(DB):
        sys.exit("no state db: %s" % DB)
    con = sqlite3.connect("file:%s?mode=ro" % DB, uri=True)
    cur = con.cursor()
    cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='messages'")
    if not cur.fetchone():
        sys.exit("no messages table in %s" % DB)
    cols = table_cols(cur, "messages")
    tc = first(["tool_calls", "tool_call", "calls"], cols)
    sid = first(["session_id", "session", "sid"], cols)
    rid = first(["id", "message_id", "msg_id"], cols)
    if not (tc and sid):
        sys.exit("unexpected messages schema: %s" % cols)
    sel = ",".join(x for x in (rid, sid, tc) if x)
    rows = cur.execute(
        "SELECT %s FROM messages WHERE %s LIKE '%%skill_%%'" % (sel, tc)
    ).fetchall()
    idx = {name: i for i, name in enumerate(sel.split(","))}
    per, unparsed = {}, 0
    for row in rows:
        s = str(row[idx[sid]])
        txt = row[idx[tc]] or ""
        items = extract(txt)
        if not items:
            unparsed += 1
            continue
        per.setdefault(s, []).append((row[idx[rid]] if rid else 0, items))

    smap = sessions_map(cur)
    want = None
    if argv and argv[0] != "--all":
        want = argv[0]
    order = sorted(per.keys(), key=lambda k: max(m for m, _ in per[k]), reverse=True)
    if want:
        order = [k for k in order if want in k]
    elif not argv:
        order = order[:5]

    total = 0
    for s in order:
        title, started = smap.get(s, ("", ""))
        print("== %s  %s  %s" % (s, started, title))
        counts = {}
        for _, items in per[s]:
            for tool, arg in items:
                counts.setdefault(tool, []).append(arg)
        for tool in ("skill_find", "skill_view", "skill_manage"):
            hits = counts.get(tool)
            if not hits:
                continue
            total += len(hits)
            print("   %-12s %d 次" % (tool, len(hits)))
            for a in hits:
                print("      - %s" % a)
        print()
    print("合计技能工具调用 %d 次（未能解析的消息 %d 条）" % (total, unparsed))
    print("判读：次数 != 覆盖 — 按阶段看主线（recon/auth/拖库/交付）有没有对应 skill_find。")


if __name__ == "__main__":
    main()

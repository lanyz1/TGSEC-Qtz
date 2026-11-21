#!/usr/bin/env python3
"""refresh_card_index.py — 把改过的单张/多张技能卡刷进 arsenal.db（不跑全量 build）

为什么需要它：
  skill_find.py 读的是 arsenal.db，不是磁盘上的 SKILL.md。改完卡不刷库 = 改了等于没改；
  而全量 arsenal_build.py 对「只改了两三张卡」太重。本脚本只处理点名的卡。

做四件事（顺序不能反）：
  1. 重算 headings —— 跟踪 ``` 围栏，只认围栏外的 `^## `（否则代码块注释被当成标题）
  2. 刷 excerpt（正文折叠空行后前 5500 字）
  3. 重写 body_fts 行，rowid = skills.id（先 delete 再 insert）
  4. `INSERT INTO fts(fts) VALUES('rebuild')` 重建外部内容索引

用法：
  python3 refresh_card_index.py connectivity-exhaustion-proof
  python3 refresh_card_index.py card-a card-b card-c
  python3 refresh_card_index.py --all-changed      # mtime 近 24h 的卡
  python3 refresh_card_index.py --dry-run <卡名>    # 只看字段长度，不写库

装完必须验证（不只信本脚本的回显）：
  python3 /root/.hermes/arsenal/skill_find.py "<新词>" --top 3   # top1 必须是这张卡
"""
import argparse
import glob
import os
import re
import sqlite3
import sys
import time

DB = "/root/.hermes/arsenal/arsenal.db"
SKILLS_ROOT = "/root/.hermes/skills"
EXCERPT_LIMIT = 5500


def find_card(name):
    hits = glob.glob(os.path.join(SKILLS_ROOT, "**", name, "SKILL.md"), recursive=True)
    hits = [h for h in hits if "/.archive/" not in h]
    if not hits:
        return None
    if len(hits) > 1:
        print(f"  ! {name} 有 {len(hits)} 份，用第一份: {hits[0]}", file=sys.stderr)
    return hits[0]


def split_frontmatter(text):
    m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    if not m:
        return {}, text
    return parse_yaml_lite(m.group(1)), text[m.end():]


def parse_yaml_lite(block):
    """只认 name / description / tags 三个键，够用即可（不引第三方 yaml）。"""
    out = {}
    lines = block.split("\n")
    i = 0
    while i < len(lines):
        m = re.match(r"^([A-Za-z_][\w-]*):\s*(.*)$", lines[i])
        if not m:
            i += 1
            continue
        key, val = m.group(1), m.group(2).strip()
        if val in (">-", ">", "|", "|-") or val == "":
            buf = []
            i += 1
            while i < len(lines) and (lines[i].startswith(" ") or lines[i] == ""):
                buf.append(lines[i].strip())
                i += 1
            out[key] = " ".join(x for x in buf if x).strip()
            continue
        if val.startswith("[") and val.endswith("]"):
            out[key] = [x.strip().strip("'\"") for x in val[1:-1].split(",") if x.strip()]
        else:
            out[key] = val.strip("'\"")
        i += 1
    return out


def headings_of(body):
    out, fence = [], False
    for line in body.split("\n"):
        s = line.strip()
        if s.startswith("```") or s.startswith("~~~"):
            fence = not fence
            continue
        if fence:
            continue
        if line.startswith("## "):
            out.append(line[3:].strip())
        elif line.startswith("# "):
            out.append(line[2:].strip())
    return " | ".join(out)


def excerpt_of(body):
    return re.sub(r"\n{3,}", "\n\n", body)[:EXCERPT_LIMIT]


def table_cols(cur, table):
    try:
        return {r[1] for r in cur.execute(f"PRAGMA table_info({table})")}
    except sqlite3.Error:
        return set()


def refresh(cur, name, dry):
    path = find_card(name)
    if not path:
        print(f"[MISS] {name}: 磁盘上找不到 SKILL.md")
        return False
    text = open(path, encoding="utf-8", errors="replace").read()
    fm, body = split_frontmatter(text)
    row = cur.execute("SELECT id FROM skills WHERE name=?", (name,)).fetchone()
    if not row:
        print(f"[MISS] {name}: arsenal.db 里没有这条（新卡请先跑 arsenal_build.py 建行）")
        return False
    sid = row[0]

    cols = table_cols(cur, "skills")
    payload = {
        "name": fm.get("name", name),
        "description": fm.get("description", ""),
        "headings": headings_of(body),
        "excerpt": excerpt_of(body),
        "path": path,
        "body_path": path,
    }
    tags = fm.get("tags") or []
    if isinstance(tags, list) and tags:
        payload["tags"] = ",".join(tags)

    if dry:
        print(f"[DRY ] {name} id={sid} " + " ".join(
            f"{k}={len(str(payload.get(k, '')))}" for k in ("description", "tags", "headings", "excerpt")))
        return True

    sets = [f"{k}=?" for k in payload if k in cols]
    vals = [payload[k] for k in payload if k in cols]
    cur.execute(f"UPDATE skills SET {', '.join(sets)} WHERE id=?", (*vals, sid))

    if table_cols(cur, "body_fts"):
        cur.execute("DELETE FROM body_fts WHERE rowid=?", (sid,))
        try:
            cur.execute("INSERT INTO body_fts(rowid, text) VALUES(?,?)", (sid, text))
        except sqlite3.Error:
            cur.execute("INSERT INTO body_fts(docid, text) VALUES(?,?)", (sid, text))
    try:
        cur.execute("INSERT INTO fts(fts) VALUES('rebuild')")
    except sqlite3.Error as e:
        print(f"  ! fts rebuild 失败（可能是 contentless 表）: {e}", file=sys.stderr)

    print(f"[OK  ] {name} id={sid} chars={len(text)} headings={len(payload['headings'])} excerpt={len(payload['excerpt'])}")
    return True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("names", nargs="*")
    ap.add_argument("--all-changed", action="store_true", help="mtime 近 N 小时的卡")
    ap.add_argument("--hours", type=float, default=24)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--db", default=DB)
    a = ap.parse_args()

    names = list(a.names)
    if a.all_changed:
        cutoff = time.time() - a.hours * 3600
        for p in glob.glob(os.path.join(SKILLS_ROOT, "**", "SKILL.md"), recursive=True):
            if os.path.getmtime(p) >= cutoff:
                names.append(os.path.basename(os.path.dirname(p)))
    if not names:
        ap.error("给卡名，或 --all-changed")

    con = sqlite3.connect(a.db)
    cur = con.cursor()
    ok = 0
    for n in names:
        ok += 1 if refresh(cur, n, a.dry_run) else 0
    if not a.dry_run:
        con.commit()
    print(f"\n刷新 {ok}/{len(names)} 张 → {a.db}")
    print('验证别省：python3 /root/.hermes/arsenal/skill_find.py "<新词>" --top 3')


if __name__ == "__main__":
    main()

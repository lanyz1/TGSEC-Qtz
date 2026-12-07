#!/usr/bin/env python3
"""增量把新建/更新的技能卡插进 arsenal.db（skills + fts），不重建全库。

用法: python3 arsenal_add_cards.py /path/to/SKILL.md [more/SKILL.md ...]
或删除下方 NEW 常量改为 sys.argv[1:]。
验证: python3 /root/.hermes/arsenal/skill_find.py "<产品>" --phase recon | head
"""
import re
import sqlite3
import sys
from pathlib import Path

DB = "/root/.hermes/arsenal/arsenal.db"


def parse(path: Path):
    text = path.read_text(errors="ignore")
    m = re.match(r"^---\n(.*?)\n---\n(.*)$", text, re.S)
    if not m:
        raise SystemExit(f"no frontmatter: {path}")
    fm, body = m.group(1), m.group(2)
    meta = dict(re.findall(r"^([a-z_]+):\s*(.*)$", fm, re.M))

    def arr(key):
        v = meta.get(key, "")
        return " | ".join(x.strip().strip('"') for x in v.strip("[]").split(",") if x.strip())

    heads = [ln.strip() for ln in body.splitlines() if re.match(r"^#{1,3} ", ln)]
    excerpt = re.sub(r"\s+", " ", body).strip()[:600]
    name = meta.get("name") or path.parent.name
    return dict(
        name=name,
        description=meta.get("description", ""),
        tags=arr("tags"),
        category=meta.get("category") or path.parent.parent.name,
        status="enabled",
        catalog=str(path),
        legacy="",
        path=str(path.parent),
        body_path=str(path),
        headings=" | ".join(heads),
        excerpt=excerpt,
    )


def main(paths):
    db = sqlite3.connect(DB)
    cols = [r[1] for r in db.execute("PRAGMA table_info(skills)")]
    for p in paths:
        row = parse(Path(p))
        keep = {k: v for k, v in row.items() if k in cols}
        q = "INSERT INTO skills({}) VALUES({})".format(
            ",".join(keep), ",".join("?" * len(keep))
        )
        db.execute(q, list(keep.values()))
        print(f"inserted {row['name']}  ({len(keep)} cols, headings={len(row['headings'])}c)")
    db.execute("INSERT INTO fts(fts) VALUES('rebuild')")
    db.commit()
    print("total cards:", db.execute("SELECT count(*) FROM skills").fetchone()[0])


if __name__ == "__main__":
    args = sys.argv[1:]
    if not args:
        raise SystemExit(__doc__)
    main(args)

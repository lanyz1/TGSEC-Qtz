#!/usr/bin/env python3
"""Build a lookup index for the whole TGSEC repo (ROUTING + domain docs)."""
import os, re, json, sqlite3, glob

ROOT = os.environ.get("TGSEC_REPO", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.environ.get("REPO_DB", "/root/.hermes/arsenal/repo.db")
SKIP = {".git", "__pycache__", "node_modules", ".venv", "venv", "_vendor", "0day-exploits"}


def read(p, n=2000):
    try:
        with open(p, encoding="utf-8", errors="ignore") as f:
            return f.read(n)
    except Exception:
        return ""


def heading(p):
    t = read(p, 1200)
    m = re.search(r"^#\s+(.+)$", t, re.M)
    return m.group(1).strip()[:160] if m else os.path.basename(p)


def main():
    rows = []
    # 1) ROUTING.md table: signal -> paths
    rp = os.path.join(ROOT, "ROUTING.md")
    if os.path.isfile(rp):
        for line in read(rp, 200000).splitlines():
            if not line.startswith("|") or "---" in line:
                continue
            cells = [c.strip() for c in line.strip("|").split("|")]
            if len(cells) < 2 or cells[0] in ("用户话里的信号",):
                continue
            paths = re.findall(r"`([^`]+)`", line)
            paths = [p.strip() for p in paths if p.strip()]
            if not paths:
                continue
            # ROUTING uses "domains/<domain>/README.md + sibling.md"; resolve siblings
            dom = next((re.match(r"domains/([^/]+)/", p).group(1) for p in paths if re.match(r"domains/([^/]+)/", p)), "")
            fixed = []
            for p in paths:
                if dom and not p.startswith(("domains/", "/", "MASTER", "AGENTS", "ROUTING", "START", "README")):
                    p = f"domains/{dom}/{p}"
                fixed.append(p)
            rows.append(("route", cells[0][:200], cells[0][:200], fixed[0], json.dumps(fixed, ensure_ascii=False), ""))
    # 2) MASTER.md topic matrix
    mp = os.path.join(ROOT, "MASTER.md")
    if os.path.isfile(mp):
        for line in read(mp, 200000).splitlines():
            if not line.startswith("|") or "---" in line:
                continue
            cells = [c.strip().strip("`") for c in line.strip("|").split("|")]
            if len(cells) < 3 or cells[0] in ("主题域",):
                continue
            topic, cover = cells[0], cells[1]
            p = os.path.join(ROOT, "domains", topic, "README.md")
            if os.path.isfile(p):
                rows.append(("domain", f"{topic} — {cover}", cover, p, json.dumps([p]), ""))
    # 3) domain docs (skip 0day; vuln_find covers it)
    for root, dirs, files in os.walk(os.path.join(ROOT, "domains")):
        dirs[:] = [d for d in dirs if d not in SKIP]
        for fn in files:
            if not fn.lower().endswith(".md"):
                continue
            p = os.path.join(root, fn)
            if os.path.getsize(p) > 1_500_000:
                continue
            rel = os.path.relpath(p, ROOT)
            txt = read(p, 700)
            rows.append(("doc", heading(p), rel, p, json.dumps([p]), txt[:500]))
    # dedupe by (kind,path,title)
    seen = set()
    uniq = []
    for r in rows:
        k = (r[0], r[3], r[1])
        if k in seen:
            continue
        seen.add(k)
        uniq.append(r)
    db = sqlite3.connect(OUT)
    db.execute("drop table if exists entries")
    db.execute("create table entries(id integer primary key, kind text, title text, signal text, path text, paths text, excerpt text)")
    db.executemany("insert into entries(kind,title,signal,path,paths,excerpt) values(?,?,?,?,?,?)", uniq)
    db.execute("create index idx_path on entries(path)")
    db.commit()
    print(json.dumps({"db": OUT, "entries": len(uniq), "bytes": os.path.getsize(OUT)}, ensure_ascii=False))


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Index the real TGSEC 0day/PoC library plus CVE indexes and local PoC repos."""
import os, re, json, sqlite3, sys, glob

OUT = "/root/.hermes/arsenal/vuln.db"
TGSEC = "/root/TGSEC-Qtzuu"
INTEL = "/root/intel"
ZERO = os.path.join(TGSEC, "domains", "0day-exploits")
SK = "/root/.hermes/skills/security"
LOCAL = ["/root/p2s", "/root/php2shell", "/root/cve-2026-87902-poc", "/root/hunt_php2shell"]
CVE_RE = re.compile(r"CVE-\d{4}-\d{4,}", re.I)
SKIP_DIRS = {".git", "__pycache__", "node_modules", ".venv", "venv", "dist", "build"}
CODE_EXT = (".md", ".txt", ".py", ".sh", ".go", ".rs", ".js", ".ts", ".pl", ".rb", ".yml", ".yaml", ".json")

def first_heading(p, limit=220):
    try:
        with open(p, encoding="utf-8", errors="replace") as f:
            for line in f:
                s = line.strip()
                if s.startswith("#"):
                    return s.lstrip("# ").strip()[:limit]
                if s and not s.startswith("---") and not s.startswith("<!--"):
                    return s[:limit]
    except Exception:
        pass
    return ""

def read(p, limit=1200):
    try:
        with open(p, encoding="utf-8", errors="replace") as f:
            return f.read(limit)
    except Exception:
        return ""

def add(rows, kind, cve, product, title, path, dirpath="", files="", excerpt=""):
    rows.append((kind, (cve or "").upper(), product or "", title or "", path, dirpath, files, excerpt))

def build():
    rows = []
    # 1) 0day-exploits CVE directories + product dirs
    if os.path.isdir(ZERO):
        for root, dirs, files in os.walk(ZERO):
            dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
            # skip huge poc-catalog for this pass
            if "/poc-catalog/" in root + "/":
                continue
            base = os.path.basename(root)
            m = CVE_RE.search(base)
            if m:
                parent = os.path.basename(os.path.dirname(root))
                readme = ""
                title = ""
                for fn in ("README.md", "analysis.md", "summary.md"):
                    fp = os.path.join(root, fn)
                    if os.path.isfile(fp):
                        readme = fp
                        title = first_heading(fp)
                        break
                fl = []
                for d in ("exploit", "poc"):
                    dp = os.path.join(root, d)
                    if os.path.isdir(dp):
                        for f in sorted(os.listdir(dp))[:12]:
                            fp = os.path.join(dp, f)
                            if os.path.isfile(fp):
                                fl.append(os.path.relpath(fp, root))
                for fn in ("README.md", "analysis.md", "summary.md"):
                    if os.path.isfile(os.path.join(root, fn)):
                        fl.append(fn)
                add(rows, "poc-dir", m.group(0), parent, title, readme or root, root, ",".join(fl), read(readme) if readme else "")
            elif root != ZERO and base not in ("poc-catalog", "exploit", "poc"):
                # abraxas/no-CVE package dirs: README + script at directory root
                rp = os.path.join(root, "README.md")
                if not os.path.isfile(rp):
                    continue
                scripts = [f for f in sorted(files) if f.lower().endswith((".py", ".sh", ".go", ".rs", ".js", ".pl", ".rb"))]
                if not scripts and not os.path.isdir(os.path.join(root, "exploit")):
                    continue
                fl = scripts[:12] + ["README.md"]
                add(rows, "product-poc", "", base, first_heading(rp), rp, root, ",".join(fl), read(rp)[:900])
    # 2) poc-catalog from-poc-db CVE cards
    bycve = os.path.join(ZERO, "poc-catalog", "from-poc-db", "by-cve")
    if os.path.isdir(bycve):
        for root, dirs, files in os.walk(bycve):
            for fn in files:
                if not fn.lower().endswith((".md", ".txt")):
                    continue
                m = CVE_RE.search(fn)
                if not m:
                    continue
                p = os.path.join(root, fn)
                add(rows, "poc-card", m.group(0), "poc-db", first_heading(p), p, os.path.dirname(p), fn, read(p))
    # 3) poc-catalog other md/yml with CVE in name
    pc = os.path.join(ZERO, "poc-catalog")
    if os.path.isdir(pc):
        for root, dirs, files in os.walk(pc):
            if "/from-poc-db/" in root + "/":
                continue
            for fn in files:
                if not fn.lower().endswith((".md", ".yml", ".yaml")):
                    continue
                m = CVE_RE.search(fn)
                if not m:
                    continue
                p = os.path.join(root, fn)
                add(rows, "poc-file", m.group(0), os.path.basename(os.path.dirname(p)), first_heading(p), p, os.path.dirname(p), fn, read(p))
    # 4) TGSEC CVE-named domain docs outside 0day
    for root, dirs, files in os.walk(os.path.join(TGSEC, "domains")):
        if "/0day-exploits/" in root + "/":
            continue
        for fn in files:
            m = CVE_RE.search(fn)
            if not m or not fn.lower().endswith((".md", ".yml", ".yaml")):
                continue
            p = os.path.join(root, fn)
            add(rows, "domain-cve", m.group(0), os.path.basename(os.path.dirname(p)), first_heading(p), p, os.path.dirname(p), fn, read(p))
    # 5) 1day / 0day skill reference indexes
    for base in (os.path.join(SK, "1day-nuclei-kit", "references"), os.path.join(SK, "0day-exploit-library", "references")):
        if not os.path.isdir(base):
            continue
        for fn in sorted(os.listdir(base)):
            p = os.path.join(base, fn)
            if not os.path.isfile(p) or not fn.endswith((".md", ".txt")):
                continue
            txt = read(p, 4000)
            cves = sorted(set(x.upper() for x in CVE_RE.findall(txt + " " + fn)))
            if cves:
                for cve in cves[:30]:
                    add(rows, "cve-index", cve, "skill-index", first_heading(p), p, base, fn, txt[:800])
            else:
                add(rows, "cve-index", "", "skill-index", first_heading(p), p, base, fn, txt[:800])
    # 5b) CVE cards anywhere in the skill library (enabled SKILL.md + archived legacy)
    skill_files = glob.glob(os.path.join(SK, "*", "SKILL.md")) + glob.glob(os.path.join(SK, "*", "references", "legacy", "*.md"))
    for p in skill_files:
        fn = os.path.basename(p)
        txt = read(p, 2500)
        cves = sorted(set(x.upper() for x in CVE_RE.findall(fn + " " + txt)))
        if not cves:
            continue
        product = os.path.basename(os.path.dirname(p))
        if product == "legacy":
            product = os.path.basename(os.path.dirname(os.path.dirname(p)))
        for cve in cves[:10]:
            add(rows, "skill-card", cve, product, first_heading(p), p, os.path.dirname(p), fn, txt[:700])
    # 5c) CVE intel dumps (77169 / reports / abraxas)
    if os.path.isdir(INTEL):
        for root, dirs, files in os.walk(INTEL):
            dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
            for fn in files:
                if not fn.lower().endswith(CODE_EXT):
                    continue
                p = os.path.join(root, fn)
                try:
                    if os.path.getsize(p) > 8_000_000:
                        continue
                except OSError:
                    continue
                txt = read(p, 3000)
                cves = sorted(set(x.upper() for x in CVE_RE.findall(fn + " " + txt)))
                if not cves:
                    continue
                for cve in cves[:10]:
                    add(rows, "intel", cve, "intel", first_heading(p), p, root, fn, txt[:700])
    # 6) Local PoC repos
    for base in LOCAL:
        if not os.path.isdir(base):
            continue
        for root, dirs, files in os.walk(base):
            dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
            for fn in files:
                if not fn.lower().endswith(CODE_EXT):
                    continue
                m = CVE_RE.search(fn) or CVE_RE.search(root)
                if not m:
                    continue
                p = os.path.join(root, fn)
                add(rows, "local-poc", m.group(0), os.path.basename(base), first_heading(p), p, root, fn, read(p))
    # dedupe by (cve,path)
    seen = set(); out = []
    for r in rows:
        k = (r[1], r[4])
        if k in seen:
            continue
        seen.add(k); out.append(r)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    db = sqlite3.connect(OUT)
    db.execute("DROP TABLE IF EXISTS entries")
    db.execute("""CREATE TABLE entries(
        id INTEGER PRIMARY KEY, kind TEXT, cve TEXT, product TEXT, title TEXT,
        path TEXT, dirpath TEXT, files TEXT, excerpt TEXT)""")
    db.executemany("INSERT INTO entries(kind,cve,product,title,path,dirpath,files,excerpt) VALUES (?,?,?,?,?,?,?,?)", out)
    db.execute("CREATE INDEX idx_cve ON entries(cve)")
    db.execute("CREATE INDEX idx_product ON entries(product)")
    db.commit(); db.close()
    print(json.dumps({"db": OUT, "entries": len(out), "zero": os.path.isdir(ZERO), "bytes": os.path.getsize(OUT)}, ensure_ascii=False))

if __name__ == "__main__":
    build()

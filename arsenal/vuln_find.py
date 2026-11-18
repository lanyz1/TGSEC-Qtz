#!/usr/bin/env python3
"""Search the TGSEC 0day/PoC library, CVE indexes, and local PoC repos.

Usage:
  vuln_find "CVE-2026-87902"
  vuln_find "WordPress 87902"
  vuln_find "nginx ignition" --top 8
  vuln_find "CVE-2026-31431" --json
"""
import os, re, sys, json, sqlite3, argparse

DB = os.environ.get("ARSENAL_VULN_DB", "/root/.hermes/arsenal/vuln.db")
CVE_RE = re.compile(r"CVE-\d{4}-\d{4,}", re.I)

def terms_of(q):
    ql = q.lower()
    toks = [x for x in re.split(r"[\s,，;；/|]+", ql) if x]
    out = []
    for t in toks:
        out.append((t, 1.0))
        if re.fullmatch(r"\d{4,}", t):
            out.append(("cve-", 0.2))
    return out

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("query")
    ap.add_argument("--top", type=int, default=8)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--all", action="store_true", help="show duplicate sources for the same CVE")
    args = ap.parse_args()
    q = args.query.strip()
    if not os.path.exists(DB):
        print("vuln.db missing; run vuln_build.py", file=sys.stderr); sys.exit(2)
    db = sqlite3.connect(DB); db.row_factory = sqlite3.Row
    rows = [dict(r) for r in db.execute("SELECT * FROM entries")]
    cve_q = CVE_RE.search(q)
    cve_q = cve_q.group(0).upper() if cve_q else ""
    if cve_q:
        exact_rows = [r for r in rows if (r.get("cve") or "").upper() == cve_q]
        if exact_rows:
            rows = exact_rows  # exact CVE hit: never mix in unrelated CVEs
    toks = terms_of(q)
    scored = []
    for r in rows:
        cve = (r["cve"] or "").upper()
        product = (r["product"] or "").lower()
        title = (r["title"] or "").lower()
        path = (r["path"] or "").lower()
        ex = (r["excerpt"] or "").lower()
        s = 0.0; hit = []
        if cve_q:
            if cve == cve_q:
                s += 1000; hit.append("cve-exact")
            elif cve_q in cve:
                s += 500; hit.append("cve-prefix")
        for t, w in toks:
            if t in ("cve-",):
                continue
            if t in cve.lower():
                s += 160 * w; hit.append("cve")
            if t == product or (len(t) >= 4 and t in product):
                s += 120 * w; hit.append("product")
            if t in title:
                s += 80 * w; hit.append("title")
            if t in path:
                s += 40 * w; hit.append("path")
            if t in ex:
                s += 8 * w
        if s > 0:
            if r["kind"] == "poc-dir":
                s += 25
            ym = re.search(r"CVE-(\d{4})-", cve)
            if ym:
                yr = int(ym.group(1))
                s += max(0, (yr - 2024) * 15)
            scored.append((s, r, sorted(set(hit))))
    scored.sort(key=lambda x: (
        0 if (cve_q and x[1]["kind"] == "poc-dir" and (x[1]["cve"] or "").upper() == cve_q) else 1,
        -x[0],
        0 if x[1]["kind"] == "poc-dir" else 1,
        x[1]["cve"], x[1]["path"]))
    out = []
    seen = set()
    for s, r, hit in scored:
        if len(out) >= args.top:
            break
        if not args.all and r["cve"]:
            if r["cve"].upper() in seen:
                continue
            seen.add(r["cve"].upper())
        kind = r["kind"]
        label = {"poc-dir": "POC", "poc-card": "CARD", "poc-file": "POC",
                 "domain-cve": "DOC", "cve-index": "IDX", "local-poc": "LOCAL",
                 "skill-card": "CARD", "intel": "INTEL", "product-poc": "POC"}.get(kind, "HIT")
        files = [x for x in (r["files"] or "").split(",") if x and not os.path.basename(x).startswith(".")
                 and os.path.basename(x) not in ("CITATION.cff", "LICENSE", "LICENSE.md")]
        scripts = [f for f in files if re.search(r"\.(py|sh|go|rs|js|pl|rb|exe)$", f, re.I)]
        rec = {
            "score": round(s, 1), "label": label, "kind": kind, "cve": r["cve"],
            "product": r["product"], "title": r["title"], "path": r["path"],
            "dir": r["dirpath"], "files": files, "scripts": scripts,
            "read": r["path"], "hits": hit,
        }
        out.append(rec)
    if args.json:
        print(json.dumps(out, ensure_ascii=False, indent=2))
        return
    if not out:
        print("no hit; try product name / CVE id / shorter keyword")
        return
    for i, r in enumerate(out, 1):
        print(f"{i}. [{r['label']}] {r['cve'] or '-'}  {r['title'] or r['product'] or r['path']}  score={r['score']}")
        if r["dir"]:
            print(f"   dir: {r['dir']}")
        if r["files"]:
            print(f"   files: {', '.join(r['files'][:10])}")
        if r["scripts"]:
            sp = os.path.join(r["dir"], r["scripts"][0]) if r["dir"] else r["scripts"][0]
            ext = os.path.splitext(sp)[1].lower()
            runner = {"py": "python3", "sh": "bash", "js": "node", "go": "go run", "rs": "cargo run --"}.get(ext.lstrip("."), "python3")
            print(f"   run:  cd {shquote(r['dir'])} && {runner} {shquote(sp)}   # 先读 README 确认参数")
        print(f"   read: read_file('{r['read']}')")

def shquote(s):
    return "'" + s.replace("'", "'\\''") + "'"

if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Search the whole TGSEC repo: ROUTING signals, 25 domain docs, case/playbook docs."""
import os, re, json, sqlite3, argparse, sys

DB = os.environ.get("REPO_DB", "/root/.hermes/arsenal/repo.db")
ROOT = os.environ.get("TGSEC_REPO", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("query", nargs="+")
    ap.add_argument("--top", type=int, default=8)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    q = " ".join(args.query).strip()
    if not os.path.isfile(DB):
        print("repo.db 不存在，先跑 python3 /root/.hermes/arsenal/repo_build.py")
        return 1
    db = sqlite3.connect(DB)
    db.row_factory = sqlite3.Row
    rows = [dict(r) for r in db.execute("select * from entries")]
    ql = q.lower()
    terms = [t for t in re.split(r"[\s,，、/|]+", ql) if len(t) >= 2]
    if not terms:
        terms = [ql]
    scored = []
    for x in rows:
        title = (x["title"] or "").lower()
        signal = (x["signal"] or "").lower()
        path = (x["path"] or "").lower()
        exc = (x["excerpt"] or "").lower()
        s = 0.0
        hit = []
        if ql and ql in title:
            s += 220
            hit.append("title")
        if ql and ql in signal:
            s += 180
            hit.append("signal")
        for t in terms:
            if t in title:
                s += 55
                hit.append("title:" + t)
            if t in signal:
                s += 70
                hit.append("signal:" + t)
            if t in path:
                s += 35
                hit.append("path:" + t)
            if t in exc:
                s += 8
                hit.append("body:" + t)
        if s <= 0:
            continue
        kind = x["kind"]
        s += {"route": 120, "domain": 60, "doc": 0}.get(kind, 0)
        scored.append((s, x, sorted(set(hit))))
    scored.sort(key=lambda z: (-z[0], 0 if z[1]["kind"] == "route" else 1, z[1]["path"]))
    out = []
    seen = set()
    for s, x, hit in scored:
        if len(out) >= args.top:
            break
        key = x["path"]
        if key in seen:
            continue
        seen.add(key)
        paths = []
        try:
            paths = json.loads(x["paths"] or "[]")
        except Exception:
            paths = [x["path"]]
        rec = {
            "kind": x["kind"], "title": x["title"], "signal": x["signal"],
            "path": x["path"], "paths": paths, "score": round(s, 1),
            "exists": [p for p in paths if os.path.exists(os.path.join(ROOT, p))],
            "hits": hit,
        }
        out.append(rec)
        if not args.json:
            label = {"route": "ROUTE", "domain": "DOMAIN", "doc": "DOC"}.get(x["kind"], "HIT")
            print(f"{len(out)}. [{label}] {x['title']}  score={s:.0f}")
            if x["kind"] == "route":
                print(f"   signal: {x['signal']}")
            for p in paths[:6]:
                full = p if p.startswith("/") else os.path.join(ROOT, p)
                mark = "" if os.path.exists(full) else "  [MISSING]"
                print(f"   read: read_file({full!r}){mark}")
    if args.json:
        print(json.dumps(out, ensure_ascii=False, indent=1))
    if not out:
        print("no hit; read /root/TGSEC-Qtzuu/MASTER.md + ROUTING.md + domains/CASE-INDEX.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())

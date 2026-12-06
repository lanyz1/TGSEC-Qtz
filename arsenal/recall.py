#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Recall harness for skill_find pipeline (Set A / Set B).

Reuses terms_of / detect_phase / card_text from skill_find.py in this same directory
and replays main()'s pipeline verbatim:
  narrow-field coarse ranking -> body_fts rare-term channel -> headings/excerpt
  refinement -> deep(25.0) body bonus.
Difference from main(): fixed DB in memory + caches, returns top-N (N=10) so that
rank information past top3 is available for the fix round.

Reads qset-a.jsonl / qset-b.jsonl from OUT (override with RECALL_OUT), writes
  recall-setA.json, recall-setB.json, full-test-failures.json, qset-b-top10.json
  back into OUT (default: this script's directory).
"""
import os, re, sys, json, math, time, sqlite3, collections

os.environ["SKILL_FIND_NOLOG"] = "1"
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import skill_find as SF

DB_PATH = SF.DB
OUT = os.environ.get("RECALL_OUT") or os.path.dirname(os.path.abspath(__file__))
TOPN = int(os.environ.get("RECALL_TOPN", "10"))
CACHE_MB = int(os.environ.get("RECALL_BODY_CACHE_MB", "1200"))
# 与 skill_find.ALIAS_W 同源：别名命中权重（name 110 / desc 45 之间，取 0.8 * 110）
ALIAS_W = float(os.environ.get("SKILLFIND_ALIAS_W", "88"))
ALIAS_MODE = os.environ.get("SKILLFIND_ALIAS_MODE", "phrase")
ALIAS_PW = float(os.environ.get("SKILLFIND_ALIAS_PW", "2000")) or ALIAS_W
ALIAS_STRIP = os.environ.get("SKILLFIND_ALIAS_STRIP_BODY", "1") == "1"
ALIAS_LINE_RE = re.compile(r"(?m)^aliases:[^\n]*\n?")
# 与 skill_find.ALIAS_IDF_MIN 同源：别名 token 通道的稀有度门槛（0 = 不过滤）
ALIAS_IDF_MIN = float(os.environ.get("SKILLFIND_ALIAS_IDF_MIN", "0"))
ALIAS_TOKEN_CAP = float(os.environ.get("SKILLFIND_ALIAS_TOKEN_CAP", "0"))   # 0 = 不封顶

# ---------------- load rows once ----------------
_db = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
_db.row_factory = sqlite3.Row
_SEL = ("SELECT id,name,description,tags,category,catalog,status,legacy,path,body_path,"
        "use_count,headings,excerpt,aliases FROM skills")
try:
    ROWS = [dict(r) for r in _db.execute(_SEL)]
except sqlite3.OperationalError:
    ROWS = [dict(r) for r in _db.execute(_SEL.replace(",aliases", ""))]
    for r in ROWS:
        r["aliases"] = ""
N_ROWS = len(ROWS)
BYID = {r["id"]: r for r in ROWS}
BLOB_MAP = {r["name"]: ((r["name"] or "") + " " + (r["description"] or "") + " "
                        + (r["tags"] or "")).lower() for r in ROWS}
N_DOCS = max(1, N_ROWS)
try:
    HAVE_DF = _db.execute("SELECT 1 FROM term_df LIMIT 1").fetchone() is not None
except Exception:
    HAVE_DF = False
print(f"[init] rows={N_ROWS} have_term_df={HAVE_DF}", flush=True)

_IDF = {}
_FTS = {}
_BODY = {}
_BODY_BYTES = 0


def idf_of(t):
    v = _IDF.get(t)
    if v is not None:
        return v
    dfn = None
    if HAVE_DF:
        row = _db.execute("SELECT df FROM term_df WHERE term=?", (t,)).fetchone()
        if row:
            dfn = row[0]
        elif re.search(r"[\u4e00-\u9fff]", t) and len(t) >= 3:
            bgs = [t[i:i + 2] for i in range(len(t) - 1)]
            dfs = []
            for bg in bgs:
                r2 = _db.execute("SELECT df FROM term_df WHERE term=?", (bg,)).fetchone()
                if r2:
                    dfs.append(r2[0])
            if len(dfs) == len(bgs):
                dfn = min(dfs)
    if dfn is None:
        dfn = sum(1 for b in BLOB_MAP.values() if t in b)
    v = max(0.35, math.log((N_DOCS + 1) / (dfn + 1)) + 0.45)
    _IDF[t] = v
    return v


def fts_ids(expr):
    ids = _FTS.get(expr)
    if ids is None:
        ids = [row[0] for row in _db.execute(
            "SELECT rowid FROM body_fts WHERE body_fts MATCH ? LIMIT 400", (expr,))]
        _FTS[expr] = ids
    return ids


def body_of(r):
    global _BODY_BYTES
    i = r["id"]
    b = _BODY.get(i)
    if b is not None:
        return b
    try:
        b = SF.card_text(r).lower()
    except Exception:
        b = ""
    if ALIAS_STRIP and "aliases:" in b:
        b = ALIAS_LINE_RE.sub("", b)
    if _BODY_BYTES + len(b) <= CACHE_MB * 1024 * 1024:
        _BODY[i] = b
        _BODY_BYTES += len(b)
    return b


def run_query(q, top=TOPN):
    """Replay of skill_find.main() ranking, returns [(name, score), ...]."""
    terms = SF.terms_of(q)
    phase = SF.detect_phase(q)
    idf = {t: idf_of(t) for t, _ in terms if t}
    ql = q.lower()
    phase_terms = SF.PHASES.get(phase, [])
    ALIAS_PHRASES = {}
    if ALIAS_MODE != "off":
        for r in ROWS:
            a = (r.get("aliases") or "").lower()
            if a:
                ALIAS_PHRASES[r["id"]] = [x for x in a.split() if x]

    def score_row(r, heads="", exc=""):
        name = (r["name"] or "").lower()
        desc = (r["description"] or "").lower()
        alias = (r.get("aliases") or "").lower()
        tags = (r["tags"] or "").lower()
        heads = (heads or "").lower()
        exc = (exc or "").lower()
        s = 0.0
        hit = []
        if ql and ql in name:
            s += 300
            hit.append("name")
        if ALIAS_MODE in ("phrase", "both") and len(ql) >= 4:
            n_al = 0
            for a in ALIAS_PHRASES.get(r["id"], ()):
                if len(a) >= 4 and (a in ql or ql in a):
                    n_al += 1
                    if n_al >= 2:
                        break
            if n_al:
                s += ALIAS_PW * n_al
                hit.append("alias")
        for t, w in terms:
            if not t:
                continue
            wt = w * idf.get(t, 1.0)
            g = SF._hitw(t, name)
            if g:
                s += 110 * wt * g
                hit.append("name")
            if ALIAS_MODE in ("bigram", "both") and SF._hitw(t, alias) and idf.get(t, 1.0) >= ALIAS_IDF_MIN:
                s += ALIAS_W * (min(wt, ALIAS_TOKEN_CAP) if ALIAS_TOKEN_CAP > 0 else wt)
                hit.append("alias")
            g = SF._hitw(t, desc)
            if g:
                s += 45 * wt * g
                hit.append("desc")
            g = SF._hitw(t, tags)
            if g:
                s += 40 * wt * g
                hit.append("tags")
            g = SF._hitw(t, heads)
            if g:
                s += 25 * wt * g
                hit.append("head")
            g = SF._hitw(t, exc)
            if g:
                s += 8 * wt * g
                hit.append("body")
        if len(hit) >= 2:
            s += len(set(hit)) * 12
        if phase_terms:
            blob = name + " " + desc + " " + tags + " " + heads
            if any(p in blob for p in phase_terms):
                s += 20
                hit.append("phase")
            if any(p in (r["category"] or "").lower() or p in (r["catalog"] or "").lower()
                   for p in phase_terms):
                s += 10
        if s <= 0:
            return 0.0, set()
        s += min(10.0, math.log1p(max(0, r["use_count"] or 0)) * 2)
        if r["status"] == "enabled":
            s *= float(os.environ.get("SKILLFIND_BOOST", "1.15"))
        return s, set(hit)

    rough = []
    for r in ROWS:
        s, hit = score_row(r, r["headings"] or "")
        if s > 0:
            rough.append((s, r, hit))
    rough.sort(key=lambda x: (-x[0], -(x[1]["use_count"] or 0), x[1]["name"]))

    rare = [t for t, w in terms if len(t) >= 4 and idf.get(t, 0) >= 3.0][:3]
    if rare:
        expr = " OR ".join('"%s"' % t.replace('"', "") for t in rare)
        try:
            ids = fts_ids(expr)
        except Exception:
            ids = []
        if ids:
            present = {r["id"] for _, r, _ in rough}
            for cid in ids:
                if cid in present or cid not in BYID:
                    continue
                rough.append((38.0 + 8.0 * len(rare), BYID[cid], {"recall"}))
    rough.sort(key=lambda x: (-x[0], -(x[1]["use_count"] or 0), x[1]["name"]))

    cand = rough[: max(top * 15, 240)]
    scored = []
    for s, r, hit in cand:
        s2, hit2 = score_row(r, r["headings"] or "", r["excerpt"] or "")
        scored.append((s2 if s2 > 0 else s, r, hit2 or hit))
    scored.sort(key=lambda x: (-x[0], -(x[1]["use_count"] or 0), x[1]["name"]))

    tp = scored[: max(top * 6, 80)]
    for i, (s, r, hit) in enumerate(tp):
        body = body_of(r)
        cnt = 0
        for t, w in terms:
            c = SF._hit_n(t, body, 8)
            if c:
                cnt += c * w * idf.get(t, 1.0)
        if cnt:
            tp[i] = (s + min(25.0, cnt * 0.8), r, hit | {"deep"})
    tp.sort(key=lambda x: (-x[0], -(x[1]["use_count"] or 0), x[1]["name"]))
    return [(r["name"], round(s, 1)) for s, r, _ in tp[:top]]


def load_set(path):
    out = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                out.append(json.loads(line))
    return out


def evaluate(recs, tag):
    total = len(recs)
    top1 = top3 = 0
    fails = []
    ranks = collections.Counter()
    per_set = collections.defaultdict(lambda: {"total": 0, "top1": 0, "top3": 0})
    names_cache = {}
    t0 = time.time()
    for i, r in enumerate(recs, 1):
        q, exp = r["q"], r["expect_name"]
        names = [n for n, _ in run_query(q)]
        names_cache[q] = names
        try:
            rank = names.index(exp) + 1
        except ValueError:
            rank = None
        sub = r.get("set", tag)
        per_set[sub]["total"] += 1
        if rank == 1:
            top1 += 1
            per_set[sub]["top1"] += 1
        if rank and rank <= 3:
            top3 += 1
            per_set[sub]["top3"] += 1
        ranks[rank] += 1
        if not (rank and rank <= 3):
            cat = r.get("_category")
            st = r.get("_status")
            fails.append({"q": q, "expect_name": exp, "set": sub,
                          "category": cat, "status": st, "rank": rank,
                          "top1": names[0] if names else None,
                          "top10": names})
        if i % 200 == 0:
            print(f"[{tag}] {i}/{total} top1={top1} top3={top3} "
                  f"({time.time()-t0:.0f}s body_cache={_BODY_BYTES//1048576}MB)", flush=True)
    res = {
        "tag": tag, "total": total, "top1": top1, "top3": top3,
        "miss": total - top3,
        "top1_pct": round(100.0 * top1 / total, 2) if total else 0,
        "top3_pct": round(100.0 * top3 / total, 2) if total else 0,
        "miss_pct": round(100.0 * (total - top3) / total, 2) if total else 0,
        "rank_hist": {str(k): v for k, v in sorted(ranks.items(), key=lambda x: (x[0] is None, x[0]))},
        "per_set": {k: dict(v) for k, v in per_set.items()},
        "elapsed_sec": round(time.time() - t0, 1),
    }
    return res, fails, names_cache


def main():
    os.makedirs(OUT, exist_ok=True)
    which = sys.argv[1] if len(sys.argv) > 1 else "both"
    # annotate cards with category/status for bucketing
    meta = {r["name"]: (r["category"], r["status"]) for r in ROWS}

    def ann(rs):
        for r in rs:
            c, s = meta.get(r["expect_name"], (None, None))
            r["_category"] = c
            r["_status"] = s
        return rs

    all_res = {}
    all_fails = {}
    if which in ("both", "a"):
        a = ann(load_set(os.path.join(OUT, "qset-a.jsonl")))
        res, fails, _ = evaluate(a, "A")
        all_res["A"] = res
        all_fails["A"] = fails
        json.dump(res, open(os.path.join(OUT, "recall-setA.json"), "w", encoding="utf-8"),
                  ensure_ascii=False, indent=1)
        print(json.dumps({k: v for k, v in res.items() if k != "per_set"},
                         ensure_ascii=False), flush=True)
    if which in ("both", "b"):
        b = ann(load_set(os.path.join(OUT, "qset-b.jsonl")))
        res, fails, nc = evaluate(b, "B")
        all_res["B"] = res
        all_fails["B"] = fails
        json.dump(res, open(os.path.join(OUT, "recall-setB.json"), "w", encoding="utf-8"),
                  ensure_ascii=False, indent=1)
        json.dump(nc, open(os.path.join(OUT, "qset-b-top10.json"), "w", encoding="utf-8"),
                  ensure_ascii=False)
        print(json.dumps({k: v for k, v in res.items() if k != "per_set"},
                         ensure_ascii=False), flush=True)

    # failure detail + buckets
    detail = {}
    for tag, fails in all_fails.items():
        bk = collections.Counter(f"{f['category']}|{f['status']}" for f in fails)
        steal = collections.Counter(f["top1"] for f in fails if f["top1"])
        missed = collections.Counter(f["expect_name"] for f in fails)
        rk = collections.Counter(str(f["rank"]) for f in fails)
        detail[tag] = {
            "summary": all_res[tag],
            "buckets": [{"bucket": k, "n": v} for k, v in bk.most_common(30)],
            "steal_top": [{"card": k, "n": v} for k, v in steal.most_common(30)],
            "miss_top": [{"card": k, "n": v} for k, v in missed.most_common(30)],
            "rank_hist_fail": dict(rk),
            "failures": fails,
        }
        print(f"\n===== {tag} summary =====", flush=True)
        s = all_res[tag]
        print(f"total={s['total']} top1={s['top1']} ({s['top1_pct']}%) "
              f"top3={s['top3']} ({s['top3_pct']}%) miss={s['miss']} ({s['miss_pct']}%)", flush=True)
        print("buckets top10:", flush=True)
        for b_ in detail[tag]["buckets"][:10]:
            print(f"  {b_['bucket']}: {b_['n']}", flush=True)
        print("steal top10:", flush=True)
        for b_ in detail[tag]["steal_top"][:10]:
            print(f"  {b_['card']}: {b_['n']}", flush=True)
        print("miss top10:", flush=True)
        for b_ in detail[tag]["miss_top"][:10]:
            print(f"  {b_['card']}: {b_['n']}", flush=True)
        print("sample failures (30):", flush=True)
        for f in fails[:30]:
            print(f"  q={f['q'][:60]!r} expect={f['expect_name']} got={f['top1']} rank={f['rank']}", flush=True)

    json.dump(detail, open(os.path.join(OUT, "full-test-failures.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    print("\n[write] " + os.path.join(OUT, "full-test-failures.json"), flush=True)


if __name__ == "__main__":
    main()

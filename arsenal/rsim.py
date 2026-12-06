#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""rsim.py — exact copy of recall.py ranking (same directory), plus a description
override hook and an exposed scoring function, so a round can be *simulated*
before any card is touched.

Invariant: with PATCH empty, run_query() is byte-for-byte equivalent to
recall.run_query() (subrun.py --equiv checks this against recall.py).
Nothing in the arsenal DB or the live skill_find.py is modified.
"""
import os, re, sys, json, math, time, sqlite3, collections

os.environ["SKILL_FIND_NOLOG"] = "1"
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import skill_find as SF

DB_PATH = SF.DB
OUT = os.environ.get("RECALL_OUT") or os.path.dirname(os.path.abspath(__file__))
TOPN = int(os.environ.get("RECALL_TOPN", "10"))
CACHE_MB = int(os.environ.get("RECALL_BODY_CACHE_MB", "1200"))

PATCH = {}          # name -> new description (in-memory only)
PATCH_TAGS = {}     # name -> new tags string (in-memory only)
# 与 skill_find.ALIAS_W / recall.ALIAS_W 同源：别名命中权重（name 110 / desc 45 之间）
ALIAS_W = float(os.environ.get("SKILLFIND_ALIAS_W", "88"))
ALIAS_MODE = os.environ.get("SKILLFIND_ALIAS_MODE", "phrase")
ALIAS_PW = float(os.environ.get("SKILLFIND_ALIAS_PW", "2000")) or ALIAS_W
ALIAS_STRIP = os.environ.get("SKILLFIND_ALIAS_STRIP_BODY", "1") == "1"
ALIAS_LINE_RE = re.compile(r"(?m)^aliases:[^\n]*\n?")
# 与 skill_find.ALIAS_IDF_MIN / recall.ALIAS_IDF_MIN 同源：别名 token 通道稀有度门槛
ALIAS_IDF_MIN = float(os.environ.get("SKILLFIND_ALIAS_IDF_MIN", "0"))
ALIAS_TOKEN_CAP = float(os.environ.get("SKILLFIND_ALIAS_TOKEN_CAP", "0"))   # 0 = 不封顶

_db = sqlite3.connect("file:%s?mode=ro" % DB_PATH, uri=True)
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
BYNAME = {r["name"]: r for r in ROWS}
N_DOCS = max(1, N_ROWS)


def desc_of(r):
    d = PATCH.get(r["name"])
    return d if d is not None else (r["description"] or "")


def tags_of(r):
    t = PATCH_TAGS.get(r["name"])
    return t if t is not None else (r["tags"] or "")


def _blob(r):
    return ((r["name"] or "") + " " + desc_of(r) + " " + tags_of(r)).lower()


BLOB_MAP = {r["name"]: _blob(r) for r in ROWS}


def set_patch(d):
    PATCH.clear()
    PATCH.update(d)
    for k in list(PATCH) + list(PATCH_TAGS):
        r = BYNAME.get(k)
        if r:
            BLOB_MAP[k] = _blob(r)


def set_patch_tags(d):
    PATCH_TAGS.clear()
    PATCH_TAGS.update(d)
    for k in list(PATCH) + list(PATCH_TAGS):
        r = BYNAME.get(k)
        if r:
            BLOB_MAP[k] = _blob(r)


try:
    HAVE_DF = _db.execute("SELECT 1 FROM term_df LIMIT 1").fetchone() is not None
except Exception:
    HAVE_DF = False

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


def score_row(r, terms, idf, phase_terms, ql, heads="", exc=""):
    name = (r["name"] or "").lower()
    desc = desc_of(r).lower()
    alias = (r.get("aliases") or "").lower()
    tags = tags_of(r).lower()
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


def deep_bonus(r, terms, idf):
    """Same math as run_query's body pass for one already-selected candidate."""
    body = body_of(r)
    cnt = 0.0
    for t, w in terms:
        c = SF._hit_n(t, body, 8)
        if c:
            cnt += c * w * idf.get(t, 1.0)
    if not cnt:
        return 0.0
    return min(25.0, cnt * 0.8)


def query_ctx(q):
    terms = SF.terms_of(q)
    phase = SF.detect_phase(q)
    idf = {t: idf_of(t) for t, _ in terms if t}
    return terms, idf, SF.PHASES.get(phase, []), q.lower()


ALIAS_PHRASES = {}
if ALIAS_MODE != "off":
    for _r in ROWS:
        _a = (_r.get("aliases") or "").lower()
        if _a:
            ALIAS_PHRASES[_r["id"]] = [x for x in _a.split() if x]


def total_of(name, q):
    """Exact single-card total score for q (score_row + deep bonus), no ranking."""
    r = BYNAME.get(name)
    if not r:
        return None
    terms, idf, pt, ql = query_ctx(q)
    s, _ = score_row(r, terms, idf, pt, ql, r["headings"] or "", r["excerpt"] or "")
    return s + deep_bonus(r, terms, idf)


def run_query(q, top=TOPN):
    """Replay of skill_find.main() ranking (identical to recall.run_query)."""
    terms, idf, phase_terms, ql = query_ctx(q)

    rough = []
    for r in ROWS:
        s, hit = score_row(r, terms, idf, phase_terms, ql, r["headings"] or "")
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
        s2, hit2 = score_row(r, terms, idf, phase_terms, ql,
                             r["headings"] or "", r["excerpt"] or "")
        scored.append((s2 if s2 > 0 else s, r, hit2 or hit))
    scored.sort(key=lambda x: (-x[0], -(x[1]["use_count"] or 0), x[1]["name"]))

    tp = scored[: max(top * 6, 80)]
    for i, (s, r, hit) in enumerate(tp):
        cnt = 0.0
        body = body_of(r)
        for t, w in terms:
            c = SF._hit_n(t, body, 8)
            if c:
                cnt += c * w * idf.get(t, 1.0)
        if cnt:
            tp[i] = (s + min(25.0, cnt * 0.8), r, hit | {"deep"})
    tp.sort(key=lambda x: (-x[0], -(x[1]["use_count"] or 0), x[1]["name"]))
    return [(r["name"], round(s, 1)) for s, r, _ in tp[:top]]

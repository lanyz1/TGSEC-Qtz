#!/usr/bin/env python3
"""Build the searchable arsenal DB from every SKILL.md + archived legacy copy."""
import os, re, json, glob, sqlite3, sys
from datetime import datetime

ROOT = os.environ.get("ARSENAL_SKILLS", "/root/.hermes/skills")
DB = os.environ.get("ARSENAL_DB", "/root/.hermes/arsenal/arsenal.db")
USAGE = os.path.join(ROOT, ".usage.json")

sys.path.insert(0, "/usr/local/lib/hermes-agent")
try:
    from hermes_cli.config import load_config
    DISABLED = set(load_config().get("skills", {}).get("disabled") or [])
except Exception:
    DISABLED = set()

# 归档/启用分层随库走：导出包内含 skills/.disabled.json（由 export 脚本生成）。
# 新机器装全量库后，若不继承这份名单，2146 张会全部算 enabled，
# enabled 卡的 1.15 加权失去区分度，core 基线会从 94/96 掉到 88/96（实测）。
# 想在本机覆盖：设 ARSENAL_IGNORE_DISABLED_SEED=1，或直接删 .disabled.json。
SEED = os.path.join(ROOT, ".disabled.json")
if os.environ.get("ARSENAL_IGNORE_DISABLED_SEED") != "1" and os.path.exists(SEED):
    try:
        DISABLED |= set(json.load(open(SEED, encoding="utf-8")))
    except Exception:
        pass


def frontmatter(text):
    if not text.startswith("---"):
        return {}, text
    end = text.find("\n---", 3)
    if end < 0:
        return {}, text
    raw = text[3:end]
    body = text[end + 4:]
    meta = {}
    try:
        import yaml
        meta = yaml.safe_load(raw) or {}
    except Exception:
        for line in raw.splitlines():
            m = re.match(r"^([A-Za-z_][\w-]*):\s*(.*)$", line)
            if m:
                meta[m.group(1)] = m.group(2).strip().strip('"').strip("'")
    if not isinstance(meta, dict):
        meta = {}
    else:
        # 兼容 Hermes 原生写法：tags 常写在 metadata.hermes.tags 里，顶层没有就没法检索
        try:
            md = meta.get("metadata") if isinstance(meta.get("metadata"), dict) else {}
            hz = (md.get("hermes") or {}) if isinstance(md, dict) else {}
            nt = hz.get("tags") if isinstance(hz, dict) else None
            if nt:
                top = meta.get("tags")
                if isinstance(top, list):
                    merged = list(dict.fromkeys([str(x) for x in top] + [str(x) for x in (nt if isinstance(nt, list) else [nt])]))
                else:
                    merged = [str(x) for x in (nt if isinstance(nt, list) else [nt])]
                meta["tags"] = merged
        except Exception:
            pass
    return meta, body

def one_line(v):
    if v is None:
        return ""
    if isinstance(v, list):
        return ", ".join(str(x) for x in v)
    return re.sub(r"\s+", " ", str(v)).strip()

usage = {}
if os.path.exists(USAGE):
    try:
        usage = json.load(open(USAGE, encoding="utf-8"))
    except Exception:
        usage = {}

legacy = {}
for p in glob.glob(os.path.join(ROOT, "*", "*", "references", "legacy", "*.md")):
    legacy.setdefault(os.path.basename(p)[:-3], p)

records = {}
for p in glob.glob(os.path.join(ROOT, "**", "SKILL.md"), recursive=True):
    rel = os.path.relpath(p, ROOT)
    parts = rel.split(os.sep)
    if "references" in parts or ".curator_backups" in parts:
        continue
    try:
        text = open(p, encoding="utf-8", errors="replace").read()
    except Exception:
        continue
    meta, body = frontmatter(text)
    ref_dir = os.path.join(os.path.dirname(p), "references")
    ref_texts = []
    if os.path.isdir(ref_dir):
        for rp in sorted(glob.glob(os.path.join(ref_dir, "*.md"))):
            try:
                ref_texts.append(open(rp, encoding="utf-8", errors="replace").read())
            except Exception:
                pass
    search_body = body + "\n\n" + "\n\n".join(ref_texts)
    name = one_line(meta.get("name")) or os.path.basename(os.path.dirname(p))
    if not name:
        continue
    desc = one_line(meta.get("description"))
    tags = one_line(meta.get("tags") or meta.get("keywords") or "")
    cat = parts[0] if len(parts) > 1 else "root"
    status = "disabled" if name in DISABLED else "enabled"
    leg = legacy.get(name)
    body_path = p if status == "enabled" or not leg else leg
    headings = " | ".join(re.findall(r"^#{2,4}\s+(.+)$", search_body, re.M)[:200])
    excerpt = re.sub(r"\s+", " ", search_body[:12000])
    # 全文语料：正文 + references/*.md + references/legacy/*.md（归档卡原件）
    # 只存一份用于 body_fts 召回，不参与 excerpt 打分，避免主表膨胀
    leg_text = ""
    if leg and os.path.exists(leg):
        try:
            leg_text = open(leg, encoding="utf-8", errors="replace").read()
        except Exception:
            leg_text = ""
    full_text = search_body
    if leg_text and leg_text[:4000] not in search_body:
        full_text = search_body + "\n\n" + leg_text
    full_text = full_text[:600000]
    catalog = ""
    if leg:
        catalog = leg.split("/references/legacy/")[0].split("/")[-1]
    rec = {
        "name": name, "description": desc, "tags": tags, "category": cat,
        "status": status, "catalog": catalog, "legacy": leg or "",
        "path": p, "body_path": body_path, "headings": headings,
        "excerpt": excerpt, "full_text": full_text, "use_count": int(usage.get(name, {}).get("use_count", 0) if isinstance(usage.get(name), dict) else usage.get(name, 0) or 0),
    }
    old = records.get(name)
    if old is None or (old["status"] == "disabled" and status == "enabled") or len(rec["excerpt"]) > len(old["excerpt"]):
        records[name] = rec

os.makedirs(os.path.dirname(DB), exist_ok=True)
for suffix in ("-wal", "-shm"):
    try:
        os.remove(DB + suffix)
    except FileNotFoundError:
        pass
if os.path.exists(DB):
    os.remove(DB)
db = sqlite3.connect(DB)
db.executescript("""
PRAGMA journal_mode=WAL;
CREATE TABLE skills(
 id INTEGER PRIMARY KEY,
 name TEXT UNIQUE, description TEXT, tags TEXT, category TEXT,
 status TEXT, catalog TEXT, legacy TEXT, path TEXT, body_path TEXT,
 headings TEXT, excerpt TEXT, use_count INTEGER
);
CREATE VIRTUAL TABLE fts USING fts5(
 name, description, tags, headings, excerpt,
 content='skills', content_rowid='id', tokenize='trigram'
);
""")
rows = []
for i, r in enumerate(sorted(records.values(), key=lambda x: x["name"]), 1):
    rows.append((i, r["name"], r["description"], r["tags"], r["category"], r["status"],
                 r["catalog"], r["legacy"], r["path"], r["body_path"], r["headings"],
                 r["excerpt"], r["use_count"]))
db.executemany("INSERT INTO skills VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", rows)
# 全文召回表：trigram 子串匹配，专治“词只写在正文/legacy、粗排看不见”
db.execute("CREATE VIRTUAL TABLE body_fts USING fts5(text, tokenize='trigram')")
name2id = {r[1]: r[0] for r in rows}
db.executemany("INSERT INTO body_fts(rowid, text) VALUES (?,?)",
               [(name2id[r["name"]], r["full_text"]) for r in records.values()])
db.execute("INSERT INTO fts(rowid,name,description,tags,headings,excerpt) SELECT id,name,description,tags,headings,excerpt FROM skills")
db.commit()
print(json.dumps({
    "db": DB, "total": len(rows),
    "enabled": sum(1 for r in rows if r[5] == "enabled"),
    "disabled": sum(1 for r in rows if r[5] == "disabled"),
    "legacy": len(legacy), "bytes": os.path.getsize(DB),
}, ensure_ascii=False))

# skill_find 的 idf 依赖 term_df 表：重建主表后必须同步重建，否则会静默退回窄字段 DF（排序漂移）
try:
    import subprocess, sys as _sys
    subprocess.run([_sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "build_termdf.py")], check=True)
except Exception as e:
    print(json.dumps({"warn": "term_df not rebuilt: " + str(e)}, ensure_ascii=False))

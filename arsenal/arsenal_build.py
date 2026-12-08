#!/usr/bin/env python3
"""Build the searchable arsenal DB from every SKILL.md under ARSENAL_ROOTS + archived legacy copy.

双根索引：默认 <KB>/hermes-skills + <KB>/cards（KB = 本脚本上一级目录）。
  ARSENAL_ROOTS="rootA;rootB"   显式给多个根（; 分隔）
  ARSENAL_SKILLS=/some/root     老 cron 的单根写法：该根替换 hermes-skills，cards 根仍按默认补上
  ARSENAL_INCLUDE_STUBS=1       不跳过 stub（只用于验证去重/对比，正常构建必须跳过）
剔除 stub：frontmatter 前 8 行出现 `^superseded_by:` 的 9 行指针卡不进索引（KB 里现有 417 个，
进索引只会把「已合并」的空壳顶到检索前排）。
同名去重：同一个 name 出现在两个根时保留正文更长的那份，落选者的路径记进 alt_path。
"""
import os, re, json, glob, sqlite3, sys

HERE = os.path.dirname(os.path.abspath(__file__))
KB = os.path.abspath(os.environ.get("ARSENAL_KB") or os.path.dirname(HERE))
# 服务器兜底根（本机部署版）：只走 skills 根。
# 2026-12-08：cards/ 111 张已全部物理复制进 skills/（同名同长，原双根会让 dedupe 保留
# TGSEC 仓库路径，skill_view 读不到只能靠 [ARSENAL FALLBACK] 兜底）。去掉 cards 根即消除该单点。
_SRV_ALT = ["/root/.hermes/skills"]

def resolve_roots():
    env = os.environ.get("ARSENAL_ROOTS")
    if env:
        return [os.path.abspath(p.strip()) for p in env.split(";") if p.strip()]
    base = [os.path.join(KB, "hermes-skills"), os.path.join(KB, "cards")]
    legacy = os.environ.get("ARSENAL_SKILLS")
    if legacy:
        base[0] = os.path.abspath(legacy)
    # 2026-12-05 fix: 目录重组后 hermes-skills/cards 已不存在，旧默认会把索引建成 0 卡
    # （rebuild.log 自 2026-12-05T02:51 起 total=0，闸门 2733 张磁盘卡全部「索引无」）。
    # 未显式给 ARSENAL_ROOTS 时按现存目录兜底，顺序：现行 skills 根 + TGSEC cards 根。
    if not any(os.path.isdir(p) for p in base):
        if any(os.path.isdir(p) for p in _SRV_ALT):
            return [os.path.abspath(p) for p in _SRV_ALT]
    return base

ROOTS = resolve_roots()
DB = os.environ.get("ARSENAL_DB") or os.path.join(HERE, "arsenal.db")
INCLUDE_STUBS = os.environ.get("ARSENAL_INCLUDE_STUBS") == "1"
# 别名是否并进 headings（head 字段）。默认 1=并。
# 注意 term_df 是从 name/desc/tags/headings/excerpt 统计 DF 的：把 10853 条口语别名
# 并进 headings 会整体改变 idf 分布，实测 core96 TOP3 96/96 → 86/96（10 条中性说法召不回）。
# 置 0 时别名只落在 skills.aliases 列 + body_fts 尾巴（稀有词通道），不动 head 与 idf。
# 2026-12-06 侧库复测（ARSENAL_DB=…/head.db ARSENAL_ALIAS_IN_HEAD=1）：core96 TOP1 67/96
# TOP3 86/96（门禁要求 96/96 硬红）、别名 200 条也只是同分不涨 → 默认保持 0。
ALIAS_IN_HEAD = os.environ.get("ARSENAL_ALIAS_IN_HEAD", "0") == "1"
ALIAS_IN_BODY = os.environ.get("ARSENAL_ALIAS_IN_BODY", "1") == "1"
STUB_RE = re.compile(r"^superseded_by:", re.M)
MATERIAL_RE = re.compile(r"^layer:[ \t]*material[ \t]*$", re.M)

# 手工补的触发词（卡描述写得泛/被换行切断 → 检索排不进前列时，用别名把入口补上）
try:
    TRIGGERS = json.load(open(os.path.join(HERE, "triggers.json"), encoding="utf-8"))
except Exception:
    TRIGGERS = {}

DISABLED = set()
sys.path.insert(0, "/usr/local/lib/hermes-agent")
try:
    from hermes_cli.config import load_config
    DISABLED = set(load_config().get("skills", {}).get("disabled") or [])
except Exception:
    DISABLED = set()

# cards 卡用 frontmatter 的 chain_stage 首字符映射到作战阶段；拿不准就留空
CHAIN_STAGE_PHASE = {"⓪": "route", "①": "recon", "②": "web", "③": "boundary",
                     "④": "injection", "⑪": "post", "⑫": "deliver"}
# hermes-skills 侧沿用原有的词面推导（与 skill_find.PHASES / phase_cards.PHASES 同源），
# 只在证据够（命中 >=2 个词）时落 phase，否则留空，避免瞎猜
PHASE_HINTS = {
    "route":    ("编排", "链", "交接", "handover", "orchestrat", "router", "路由", "闸门", "gate",
                 "ledger", "假设", "hypothesis", "分工", "派活"),
    "recon":    ("recon", "侦察", "信息收集", "测绘", "子域", "subdomain", "osint", "指纹", "端口",
                 "资产", "目录扫描", "content discovery", "fofa", "shodan", "censys"),
    "injection": ("sqli", "sql注入", "xss", "ssrf", "ssti", "xxe", "注入", "injection", "deserial",
                  "反序列化", "lfi", "rfi", "包含", "命令执行", "rce", "jndi", "spel", "ognl",
                  "模板注入", "upload", "getshell", "上传", "文件读取", "jwt", "越权", "idor", "bola"),
    "boundary": ("vpn", "隧道", "tunnel", "frp", "chisel", "c2", "proxy", "代理", "wifi", "无线",
                 "wireless", "交换机", "防火墙", "firewall", "supply", "供应链", "ci/cd", "jenkins",
                 "gitlab", "虚拟化", "vmware", "hyperv", "kvm", "边界", "edge"),
    "post":     ("域控", "adcs", "kerberos", "ntlm", "dcsync", "bloodhound", "提权", "privesc",
                 "持久化", "persist", "横向", "lateral", "凭据", "credential", "lsass", "ntds",
                 "k8s", "kubernetes", "容器", "逃逸", "cloud", "阿里云", "oss", "s3", "minio",
                 "后渗透", "post-exploit", "dump", "取证", "forensic", "exfil"),
    "deliver":  ("报告", "交付", "report", "evidence", "证据", "清理", "cleanup", "复盘", "归档",
                 "定级", "writeup"),
}

def _scalar(v):
    v = v.strip()
    if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
        return v[1:-1]
    return v

def parse_yaml_subset(lines, i, indent, n):
    """YAML 子集解析：标量 / 折叠块(> >- | |-) / 单层以上嵌套 map / 列表(- item)。

    只为 SKILL.md frontmatter 服务：本机 python 没有 pyyaml，而 111/111 张 cards 卡
    与 752 张 hermes 卡用的是折叠块 description（`>-`）——原逐行正则会把它读成字面量
    ">-"，卡描述全丢，检索只能靠正文兜。这里按缩进递归还原。
    """
    if i >= n:
        return {}, i
    if lines[i].strip().startswith("- "):
        out = []
        while i < n and lines[i].strip() and lines[i].strip().startswith("- "):
            out.append(_scalar(lines[i].strip()[2:]))
            i += 1
            while i < n and lines[i].strip() and (len(lines[i]) - len(lines[i].lstrip())) > indent:
                i += 1
        return out, i
    out = {}
    while i < n:
        line = lines[i]
        if not line.strip():
            i += 1
            continue
        cur = len(line) - len(line.lstrip())
        if cur < indent:
            break
        m = re.match(r"^([A-Za-z_][\w.\-]*):[ \t]*(.*)$", line.strip())
        if not m:
            i += 1
            continue
        key, rest = m.group(1), m.group(2).strip()
        if rest in (">", ">-", ">+", "|", "|-", "|+"):
            i += 1
            blk = []
            while i < n and (not lines[i].strip() or (len(lines[i]) - len(lines[i].lstrip())) > cur):
                blk.append(lines[i])
                i += 1
            while blk and not blk[0].strip():
                blk.pop(0)
            while blk and not blk[-1].strip():
                blk.pop()
            ind = min((len(b) - len(b.lstrip()) for b in blk if b.strip()), default=0)
            body = [b[ind:] for b in blk]
            out[key] = "\n".join(body).rstrip() if rest[0] == "|" else " ".join(x.strip() for x in body if x.strip())
        elif rest == "":
            j = i + 1
            while j < n and not lines[j].strip():
                j += 1
            nxt = (len(lines[j]) - len(lines[j].lstrip())) if j < n else -1
            if j < n and nxt > cur:
                sub, i = parse_yaml_subset(lines, j, nxt, n)
                out[key] = sub
            else:
                out[key] = ""
                i += 1
        else:
            val = _scalar(rest)
            if len(val) >= 2 and val.startswith("[") and val.endswith("]"):
                out[key] = [x.strip().strip('"').strip("'") for x in val[1:-1].split(",") if x.strip()]
            else:
                out[key] = val
            i += 1
    return out, i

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
        meta = {}
        try:
            _lines = raw.splitlines()
            meta, _ = parse_yaml_subset(_lines, 0, 0, len(_lines))
        except Exception:
            meta = {}
        if not isinstance(meta, dict) or not meta:
            meta = {}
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
    if isinstance(v, (list, tuple)):
        return ", ".join(str(x) for x in v)
    if isinstance(v, dict):
        return ", ".join(f"{k}: {one_line(x)}" for k, x in v.items())
    return re.sub(r"\s+", " ", str(v)).strip()

def alias_text(meta):
    """frontmatter 的 aliases 列表 → 空格连接串（落 skills.aliases，并入 headings 与 body_fts）。

    口语别名（"面板验证码过不去"）本来只写在人脑子里，卡面 name/desc/tags 命不中；
    拼进 head 让 fts 粗排吃字面命中（权重由 skill_find 的 ALIAS_W 控），拼进
    body_fts 尾巴让稀有词通道也能召回。
    """
    v = meta.get("aliases")
    if v is None:
        v = meta.get("alias")
    if v is None:
        return ""
    if isinstance(v, (list, tuple)):
        return " ".join(str(x).strip() for x in v if str(x).strip())
    if isinstance(v, dict):
        return ""
    s = re.sub(r"\s+", " ", str(v)).strip()
    # 防御：yaml 里写 aliases: null / 空值时 str(None)="None" 会污染全库（2026-12-08 实测
    # 每张卡 alias 都成 "none"，查询含 none 时全库 +ALIAS_PW 2000 分，排序完全失效）
    return "" if s.lower() in ("none", "null", "nil", "~") else s

def is_stub(text):
    return bool(STUB_RE.search("\n".join(text.splitlines()[:8])))

def is_material(meta, text):
    """material 层 = 非渗透通用卡（办公/创作/消费 App/ML 工具链）。

    与 stub 同一个跳闸点：整根跳过、不进索引（skills / fts / body_fts / term_df 都不进）。
    以 frontmatter 的 layer: material 为准；yaml 没解析出来时退回首 12 行的文本判定。
    """
    if str((meta or {}).get("layer") or "").strip().lower() == "material":
        return True
    return bool(MATERIAL_RE.search("\n".join(text.splitlines()[:12])))

def phase_for(meta, role, name, tags, desc, cat):
    if role == "cards":
        cs = one_line(meta.get("chain_stage"))
        return CHAIN_STAGE_PHASE.get(cs[:1], "") if cs else ""
    blob = " ".join([name, cat, tags, desc]).lower()
    best, score = "", 0
    for ph, words in PHASE_HINTS.items():
        s = sum(2 if w in name.lower() else 1 for w in words if w in blob)
        if s > score:
            best, score = ph, s
    return best if score >= 2 else ""

# ---- 使用次数：把所有根下的 .usage.json 合并 ----
usage = {}
for R in ROOTS:
    up = os.path.join(R, ".usage.json")
    if not os.path.exists(up):
        continue
    try:
        for k, v in json.load(open(up, encoding="utf-8")).items():
            prev = usage.get(k)
            if prev is None:
                usage[k] = v
            elif isinstance(v, dict) and isinstance(prev, dict):
                if int(v.get("use_count", 0) or 0) > int(prev.get("use_count", 0) or 0):
                    usage[k] = v
    except Exception:
        pass

# ---- 归档原件索引：每个根各自 <cat>/<card>/references/legacy/*.md ----
legacy = {}
for R in ROOTS:
    for p in glob.glob(os.path.join(R, "*", "*", "references", "legacy", "*.md")):
        legacy.setdefault(os.path.basename(p)[:-3], p)

records = {}      # name -> 选中的记录
collisions = []   # 双根同名（含 stub 侧）的原始撞名，仅用于报告
deduped = []      # 真正按“正文更长”淘汰掉一份的
stubs_skipped = 0
materials_skipped = 0
scanned = 0
roots_seen = {}

# 点目录（.archive 等）不被 glob 的 `**` 命中：glob 的递归遍历跳过点开头目录，
# 导致 <根>/.archive/<card>/SKILL.md 永远进不了索引（2026-12-06 实测漏 2 张：
# .archive/github + .archive/hermes-agent-skill-authoring）。
# 改 os.walk：点目录照进，但跳过元数据/工具点目录（.git / .curator_backups / .hub / .curator_ledger*）。
# 非点目录下的遍历结果与原 glob('**/SKILL.md') 逐文件比对完全一致（2581/2581、111/111）。
DOT_SKIP_RE = re.compile(r"^\.(git|curator_backups|hub)$|^\.curator_ledger")
# .archive 是归档区（服务器实测 102 张、本地 2 张差异极大）：归档卡自带 aliases，
# ALIAS_W=88 命中口语别名后直接压过现役卡——实测 selftest「jwt alg none」TOP3 被
# crypto-web-campaign-patterns / manim-video / smart-contract-onchain-audit 三张归档卡占满，
# jwt-abuse / jwt-attack 掉出榜外（selftest 29/30）；同名去重里还有 8 例归档卡赢现役卡
# （airport-panel-pentest / staff-review-xss-arming / sdlc-review / github / docx …）。
# 默认排除 .archive；ARSENAL_INCLUDE_ARCHIVE=1 可恢复纳入（保留点目录遍历能力）。
ARCHIVE_SKIP_RE = re.compile(r"^\.archive$")
INCLUDE_ARCHIVE = os.environ.get("ARSENAL_INCLUDE_ARCHIVE") == "1"

def iter_skill_md(root):
    for dp, dns, fns in os.walk(root):
        dns[:] = [d for d in dns
                  if not DOT_SKIP_RE.match(d)
                  and (INCLUDE_ARCHIVE or not ARCHIVE_SKIP_RE.match(d))]
        f = os.path.join(dp, "SKILL.md")
        if "SKILL.md" in fns and os.path.isfile(f):
            yield f

for R in ROOTS:
    if not os.path.isdir(R):
        roots_seen[os.path.basename(R)] = "MISSING"
        continue
    role = "cards" if os.path.basename(R.rstrip("/\\")).lower() == "cards" else "skills"
    n_this = 0
    for p in iter_skill_md(R):
        rel = os.path.relpath(p, R)
        parts = rel.split(os.sep)
        if "references" in parts or ".curator_backups" in parts:
            continue
        try:
            text = open(p, encoding="utf-8", errors="replace").read()
        except Exception:
            continue
        # 148 个 SKILL.md 以 UTF-8 BOM 开头（6 张 cards + 142 张 hermes 卡）：
        # 不剥掉 BOM 则 frontmatter() 首字符不是 '-'，整块 frontmatter 被丢，
        # name 退化成目录名、description/tags/chain_stage 全空。
        if text[:1] == "\ufeff":
            text = text[1:]
        meta, body = frontmatter(text)
        name = one_line(meta.get("name")) or os.path.basename(os.path.dirname(p))
        if not name:
            continue
        stub = is_stub(text)
        if stub and not INCLUDE_STUBS:
            stubs_skipped += 1
            continue
        if is_material(meta, text) and not INCLUDE_STUBS:
            materials_skipped += 1
            continue
        scanned += 1
        n_this += 1
        ref_dir = os.path.join(os.path.dirname(p), "references")
        ref_texts = []
        if os.path.isdir(ref_dir):
            for rp in sorted(glob.glob(os.path.join(ref_dir, "*.md"))):
                try:
                    ref_texts.append(open(rp, encoding="utf-8", errors="replace").read())
                except Exception:
                    pass
        search_body = body + "\n\n" + "\n\n".join(ref_texts)
        desc = one_line(meta.get("description"))
        tags = one_line(meta.get("tags") or meta.get("keywords") or "")
        al = alias_text(meta)
        extra = TRIGGERS.get(name)
        if extra:
            tags = (tags + " " + extra).strip()
        # category：cards 根下的卡固定 'cards'，其余根沿用 <根内一级目录>
        cat = "cards" if role == "cards" else (parts[0] if len(parts) > 1 else "root")
        status = "disabled" if name in DISABLED else "enabled"
        leg = legacy.get(name)
        body_path = p if status == "enabled" or not leg else leg
        headings = " | ".join(re.findall(r"^#{2,4}\s+(.+)$", search_body, re.M)[:200])
        if al and ALIAS_IN_HEAD:                   # 别名附加成 alias_text 挂到 head 尾部
            headings = (headings + " | " + al).strip(" |")
        excerpt = re.sub(r"\s+", " ", search_body[:12000])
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
        if al and ALIAS_IN_BODY:                   # 别名也拼进正文尾巴：稀有词通道（body_fts）能召回
            full_text = (full_text + "\n\n" + al)[:620000]
        catalog = ""
        if leg:
            catalog = leg.split("/references/legacy/")[0].split("/")[-1]
        u = usage.get(name)
        rec = {
            "name": name, "description": desc, "tags": tags, "category": cat,
            "status": status, "catalog": catalog, "legacy": leg or "",
            "path": p, "body_path": body_path, "headings": headings,
            "excerpt": excerpt, "full_text": full_text, "aliases": al,
            "use_count": int(u.get("use_count", 0) if isinstance(u, dict) else (u or 0) or 0),
            "phase": phase_for(meta, role, name, tags, desc, cat),
            "alt_path": "", "stub": stub, "_body_len": len(search_body), "_root": role,
        }
        old = records.get(name)
        if old is not None:
            collisions.append(name)
            # 保留：现役优先，其次正文更长；长度相同则 cards 根优先（新库是权威面）
            new_rank = (0 if rec["status"] == "enabled" else 1, -rec["_body_len"], 0 if role == "cards" else 1)
            old_rank = (0 if old["status"] == "enabled" else 1, -old["_body_len"], 0 if old["_root"] == "cards" else 1)
            win, lose = (rec, old) if new_rank < old_rank else (old, rec)
            win["alt_path"] = lose["path"]
            if not win["aliases"] and lose["aliases"]:      # 落选那份带了别名，保住它
                win["aliases"] = lose["aliases"]
                win["headings"] = (win["headings"] + " | " + lose["aliases"]).strip(" |")
                win["full_text"] = (win["full_text"] + "\n\n" + lose["aliases"])[:620000]
            if not win["legacy"] and lose["legacy"]:
                win["legacy"] = lose["legacy"]
                win["catalog"] = win["catalog"] or lose["catalog"]
                try:
                    lt = open(lose["legacy"], encoding="utf-8", errors="replace").read()
                    if lt[:4000] not in win["full_text"]:
                        win["full_text"] = (win["full_text"] + "\n\n" + lt)[:600000]
                except Exception:
                    pass
            deduped.append({"name": name, "kept": win["path"], "dropped": lose["path"],
                            "kept_len": win["_body_len"], "dropped_len": lose["_body_len"]})
            records[name] = win
        else:
            records[name] = rec
    roots_seen[os.path.basename(R)] = f"{role}:{n_this}"

os.makedirs(os.path.dirname(DB), exist_ok=True)
# 原子构建：先写 .new，全部就绪后 os.replace —— 构建期间在线读者仍读旧库，
# 中途失败也不会把线上 arsenal.db 删成空表（2026-11-01 实际踩过：构建与读并发 → skills=0）
NEW = DB + ".new"
for suffix in ("", "-wal", "-shm"):
    try:
        os.remove(NEW + suffix)
    except FileNotFoundError:
        pass
db = sqlite3.connect(NEW)
db.executescript("""
PRAGMA journal_mode=WAL;
CREATE TABLE skills(
 id INTEGER PRIMARY KEY,
 name TEXT UNIQUE, description TEXT, tags TEXT, category TEXT,
 status TEXT, catalog TEXT, legacy TEXT, path TEXT, body_path TEXT,
 headings TEXT, excerpt TEXT, use_count INTEGER,
 phase TEXT, alt_path TEXT, aliases TEXT
);
CREATE VIRTUAL TABLE fts USING fts5(
 name, description, tags, headings, excerpt,
 content='skills', content_rowid='id', tokenize='trigram'
);
""")


def ensure_alias_column(conn):
    """老库兼容：skills 没有 aliases 列就补上（本次新增列；INSERT 列数跟着一起改）。"""
    cols = {r[1] for r in conn.execute("PRAGMA table_info(skills)")}
    if "aliases" not in cols:
        conn.execute("ALTER TABLE skills ADD COLUMN aliases TEXT")
        return "added"
    return "present"


ALIAS_COL = ensure_alias_column(db)
rows = []
for i, r in enumerate(sorted(records.values(), key=lambda x: x["name"]), 1):
    rows.append((i, r["name"], r["description"], r["tags"], r["category"], r["status"],
                 r["catalog"], r["legacy"], r["path"], r["body_path"], r["headings"],
                 r["excerpt"], r["use_count"], r["phase"], r["alt_path"], r["aliases"]))
db.executemany("INSERT INTO skills VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", rows)
# 全文召回表：trigram 子串匹配，专治“词只写在正文/legacy、粗排看不见”
db.execute("CREATE VIRTUAL TABLE body_fts USING fts5(text, tokenize='trigram')")
name2id = {r[1]: r[0] for r in rows}
db.executemany("INSERT INTO body_fts(rowid, text) VALUES (?,?)",
               [(name2id[r["name"]], r["full_text"]) for r in records.values()])
db.execute("INSERT INTO fts(rowid,name,description,tags,headings,excerpt) "
           "SELECT id,name,description,tags,headings,excerpt FROM skills")
db.commit()
db.close()
by_cat = {}
for r in rows:
    by_cat[r[4]] = by_cat.get(r[4], 0) + 1
by_phase = {}
for r in rows:
    by_phase[r[13] or "(empty)"] = by_phase.get(r[13] or "(empty)", 0) + 1
print(json.dumps({
    "db": DB, "roots": {os.path.basename(R): (roots_seen.get(os.path.basename(R)) or "?") for R in ROOTS},
    "total": len(rows),
    "enabled": sum(1 for r in rows if r[5] == "enabled"),
    "disabled": sum(1 for r in rows if r[5] == "disabled"),
    "cards": by_cat.get("cards", 0),
    "stubs_skipped": stubs_skipped,
    "materials_skipped": materials_skipped,
    "scanned": scanned + stubs_skipped,
    "name_collisions_raw": len(collisions),
    "dedupe_dropped": len(deduped),
    "alt_path_rows": sum(1 for r in rows if r[14]),
    "aliases_rows": sum(1 for r in rows if r[15]),
    "alias_col": ALIAS_COL,
    "legacy": len(legacy), "bytes": os.path.getsize(NEW),
    "by_category": dict(sorted(by_cat.items(), key=lambda x: -x[1])),
    "by_phase": dict(sorted(by_phase.items(), key=lambda x: -x[1])),
}, ensure_ascii=False))
if deduped:
    print(json.dumps({"dedupe": deduped}, ensure_ascii=False))

# skill_find 的 idf 依赖 term_df 表：重建主表后必须同步重建，否则会静默退回窄字段 DF（排序漂移）
try:
    import subprocess, sys as _sys
    subprocess.run([_sys.executable, os.path.join(HERE, "build_termdf.py")],
                   check=True, env={**os.environ, "ARSENAL_DB": NEW})
except Exception as e:
    print(json.dumps({"warn": "term_df not rebuilt: " + str(e)}, ensure_ascii=False))

# 全部就绪才上线：一次 rename 切换，读者要么全旧要么全新
try:
    _c = sqlite3.connect(NEW)
    _c.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    _c.execute("PRAGMA journal_mode=DELETE")   # 落成单文件，rename 不带 -wal
    _c.close()
except Exception:
    pass
os.replace(NEW, DB)
for suffix in ("-wal", "-shm"):
    try:
        os.remove(DB + suffix)
    except FileNotFoundError:
        pass
term_df_rows = 0
try:
    _r = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    term_df_rows = _r.execute("select count(*) from term_df").fetchone()[0]
    _r.close()
except Exception:
    pass
print(json.dumps({"published": DB, "bytes": os.path.getsize(DB),
                  "term_df": term_df_rows}, ensure_ascii=False))

#!/usr/bin/env python3
"""Arsenal finder: search every enabled + archived skill by stack, symptom, or phase.

Usage:
  python3 skill_find.py "若依 druid 未授权" --phase auth
  python3 skill_find.py "cloudflare origin" --deep --top 15
  python3 skill_find.py "telegram mini app wallet" --json
"""
import os, re, sys, json, sqlite3, math, argparse
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
DB = os.environ.get("ARSENAL_DB") or os.path.join(HERE, "arsenal.db")

# 卡片口语别名（frontmatter 的 aliases）命中权重：name 是 110、desc 是 45，
# 别名取 name 的 0.8 倍 = 88 —— 介于两者之间：口语整句命中别名时压得住泛卡，
# 但不会盖过卡名本身。回滚只改这一个常量（或环境变量 SKILLFIND_ALIAS_W=0 直接关掉）。
ALIAS_W = float(os.environ.get("SKILLFIND_ALIAS_W", "88"))
# 别名命中口径：
#   phrase（默认）整句别名被查询包含（或查询是别名前缀）才算命中 —— 口语整句才有用；
#   bigram        任何一个查询词是别名的子串就算（实测把 A/core96 拖垮：别名里的
#                 "怎么/去哪/有没有" 这类二字词命中 2733 张卡，泛卡全被顶上来）；
#   off           完全不看别名列。
ALIAS_MODE = os.environ.get("SKILLFIND_ALIAS_MODE", "phrase")
# 整句命中权重：整句别名对上了就是"这张卡本来就是为这句话写的"，必须压得住泛卡用
# 共享二字词堆出来的分。实测（别名 200 条抽样 / core96）：
#   PW=88 → 别名 top1 28.5%（打不过泛卡）    PW=400 → 74.5%   PW=700 → 80.5%
#   PW=1000 → 86.5% top1 / 93.0% top3；core96 全程 96/96 不动。
# 2026-12-06 复核（同一 200 条抽样；A pass700 抽样、B 240 条全程零退化）：
#   PW=1500 → 97.5/98.5   PW=2000 → 98.5/100.0   PW=3000 → 99.0/100.0 → 默认取 2000。
# 风险面已实测：Set A 5466 条里只有 42 条(0.77%)查询含某张卡的整段别名，
# 其中 41 条正是本卡（加分对），1 条是错卡。0 = 沿用 ALIAS_W。
ALIAS_PW = float(os.environ.get("SKILLFIND_ALIAS_PW", "2000")) or ALIAS_W
# deep 正文加分要不要把 frontmatter 里的 aliases 行算进去。默认 1=剔掉：
# 别名走独立通道（skills.aliases + body_fts 尾巴），不再重复进正文字面计数
# （实测不剔时 core96 TOP3 96/96 → 86/96）。
ALIAS_STRIP = os.environ.get("SKILLFIND_ALIAS_STRIP_BODY", "1") == "1"
ALIAS_LINE_RE = re.compile(r"(?m)^aliases:[^\n]*\n?")
# 别名 token 通道两道闸（默认全关=老行为）：idf 门槛（口语高频词不许加息）
# 与单项加分上限（设 1.0 即"命中一个词记一份 ALIAS_W"，别名里的稀有词涨不到 88×idf 顶掉正确卡）。
ALIAS_IDF_MIN = float(os.environ.get("SKILLFIND_ALIAS_IDF_MIN", "0"))
ALIAS_TOKEN_CAP = float(os.environ.get("SKILLFIND_ALIAS_TOKEN_CAP", "0"))

PHASES = {
    "recon":   ["recon", "enum", "discovery", "osint", "subdomain", "cdn", "origin", "fingerprint", "port", "dir", "fuzz", "asset", "space", "fofa", "shodan", "censys", "证书", "测绘", "侦察", "指纹", "子域", "源站", "目录"],
    "auth":    ["auth", "login", "jwt", "oauth", "saml", "captcha", "session", "password", "brute", "spray", "mfa", "otp", "sso", "登录", "认证", "鉴权", "验证码", "弱口令", "爆破", "越权"],
    "injection": ["sqli", "sql", "xss", "ssrf", "ssti", "xxe", "cmdi", "command", "nosql", "ldap", "xpath", "crlf", "hpp", "deserial", "注入", "反序列化", "命令执行", "模板"],
    "file":    ["upload", "lfi", "rfi", "traversal", "path", "file", "zip", "phar", "include", "上传", "包含", "穿越", "文件"],
    "ad":      ["active directory", "ad ", "kerberos", "ntlm", "ldap", "adcs", "esc", "gpo", "acl", "dcsync", "bloodhound", "域", "域控", "票据", "委派"],
    "cloud":   ["cloud", "aws", "azure", "gcp", "aliyun", "alibaba", "s3", "oss", "minio", "k8s", "kubernetes", "docker", "metadata", "iam", "云", "桶", "容器", "元数据"],
    "mobile":  ["apk", "ipa", "android", "ios", "flutter", "dart", "uniapp", "uni-app", "小程序", "移动", "逆向"],
    "cms":     ["wordpress", "wp", "thinkphp", "laravel", "ruoyi", "spring", "fastadmin", "shopxo", "magento", "drupal", "joomla", "discuz", "dedecms", "cms", "框架", "商城"],
    "java":    ["java", "spring", "shiro", "weblogic", "fastjson", "struts", "jndi", "deserial", "反序列化"],
    "php":     ["php", "laravel", "thinkphp", "wordpress", "php-fpm", "composer", "phpmyadmin"],
    "api":     ["api", "graphql", "swagger", "openapi", "rest", "grpc", "bola", "idor", "mass assignment", "接口", "参数", "未授权"],
    "gambling": ["gambling", "casino", "bet", "lottery", "white label", "whitelabel", "igaming", "博彩", "赌", "盘口", "白标", "彩票", "棋牌"],
    "ai":      ["llm", "prompt", "mcp", "rag", "agent", "openai", "chatgpt", "ollama", "vllm", "大模型", "提示词", "智能体", "知识库"],
    "reverse": ["reverse", "frida", "jadx", "ghidra", "wasm", "jsvmp", "deobfusc", "unpack", "逆向", "反混淆", "脱壳", "签名"],
    "cve":     ["cve-", "1day", "nday", "nuclei", "exploit", "poc", "漏洞", "利用"],
    "tools":   ["nuclei", "sqlmap", "ffuf", "burp", "nmap", "masscan", "hydra", "jenkins", "ci/cd", "cicd", "gitlab", "confluence", "docker", "工具", "扫描"],
    "report":  ["report", "evidence", "finding", "writeup", "报告", "证据", "复现", "定级"],
}

# Query expansion for stack aliases; weight is deliberately lower than an exact hit.
SYN = {
    "s3": ["oss", "bucket", "对象存储"], "oss": ["s3", "bucket", "对象存储"],
    "k8s": ["kubernetes", "容器"], "kubernetes": ["k8s", "容器"],
    "adcs": ["esc1", "esc8", "证书", "certificate"], "esc1": ["adcs", "证书"],
    "jenkins": ["ci/cd", "cicd", "ci"], "gitlab": ["ci/cd", "cicd"],
    "phpmyadmin": ["mysql", "数据库"], "mysql": ["phpmyadmin", "数据库"],
    "confluence": ["atlassian", "cve"], "exchange": ["owa", "proxyshell", "邮件"],
    "tg": ["telegram", "mini app"], "telegram": ["tg", "mini app"],
    "wp": ["wordpress"], "wordpress": ["wp"],
    "tp": ["thinkphp"], "thinkphp": ["tp"],
    "cf": ["cloudflare"], "cloudflare": ["cf"],
    "ruoyi": ["若依"], "若依": ["ruoyi"],
    "spring": ["springboot", "actuator"], "springboot": ["spring", "actuator"],
    "mssql": ["sqlserver"], "sqlserver": ["mssql"],
    "shiro": ["反序列化", "deserial"], "weblogic": ["反序列化", "deserial"],
    "minio": ["s3", "oss", "对象存储"], "bucket": ["桶", "对象存储"],
}

def terms_of(q):
    q = q.strip().lower()
    raw = [t for t in re.split(r"[\s,，;；/|+]+", q) if t]
    out = []
    for t in raw:
        # 单字符不当强关键词：ASCII 单字撞 CVE 编号，中文单字撞"回调/调试/域名"半边
        w0 = 0.2 if len(t) == 1 else 1.0
        out.append((t, w0))
        for syn in SYN.get(t, []):
            if syn not in [x[0] for x in out]:
                out.append((syn, 0.35))
        if re.search(r"[\u4e00-\u9fff]", t) and len(t) >= 3:
            for i in range(len(t) - 1):
                bg = t[i:i+2]
                if bg not in [x[0] for x in out]:
                    out.append((bg, 0.45))
    return out or [(q, 1.0)]

def detect_phase(q):
    ql = q.lower()
    best, score = "", 0
    for ph, words in PHASES.items():
        n = sum(len(w) for w in words if w in ql)
        if n > score:
            best, score = ph, n
    return best

def card_text(r):
    """Full searchable text: selected body plus direct references/ files."""
    paths = [r["body_path"]]
    ref_dir = Path(r["path"]).parent / "references"
    if ref_dir.is_dir():
        paths.extend(sorted(ref_dir.glob("*.md")))
    chunks = []
    total = 0
    for p in paths:
        try:
            txt = open(p, encoding="utf-8", errors="replace").read(400000)
        except Exception:
            continue
        chunks.append(txt)
        total += len(txt)
        if total >= 600000:
            break
    text = "\n".join(chunks)
    if ALIAS_STRIP and "aliases:" in text:
        text = ALIAS_LINE_RE.sub("", text)
    return text

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("query", nargs="+")
    ap.add_argument("--phase", default="")
    ap.add_argument("--top", type=int, default=12)
    ap.add_argument("--fast", action="store_true", help="skip full-body scan")
    ap.add_argument("--deep", action="store_true", help="(default) scan full bodies of top candidates")
    ap.add_argument("--enabled-only", action="store_true")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    q = " ".join(args.query).strip()
    terms = terms_of(q)
    phase = args.phase.lower() or detect_phase(q)
    db = sqlite3.connect(DB)
    db.row_factory = sqlite3.Row
    NARROW = ("id,name,description,tags,category,catalog,status,legacy,path,body_path,"
              "use_count,headings,aliases")
    try:
        rows = [dict(r) for r in db.execute(f"SELECT {NARROW} FROM skills")]
    except sqlite3.OperationalError:
        # 老库还没有 aliases 列：退回不含别名的查询，别名通道自动关闭
        NARROW = NARROW.replace(",aliases", "")
        rows = [dict(r) for r in db.execute(f"SELECT {NARROW} FROM skills")]
    if args.enabled_only:
        rows = [r for r in rows if r["status"] == "enabled"]
    phase_terms = PHASES.get(phase, [])
    # Document frequency: generic words like 未授权 must not outrank a product name.
    # 只统计 name/desc/tags —— headings/excerpt 会把 df 抬虚，让专有名词看着像通用词。
    blob_map = {r["name"]: " ".join([
        (r["name"] or ""), (r["description"] or ""), (r["tags"] or ""),
    ]).lower() for r in rows}
    n_docs = max(1, len(rows))
    have_df = False
    try:
        have_df = db.execute("SELECT 1 FROM term_df LIMIT 1").fetchone() is not None
    except Exception:
        have_df = False
    idf = {}
    for t, w in terms:
        if not t:
            continue
        dfn = None
        if have_df:
            row = db.execute("SELECT df FROM term_df WHERE term=?", (t,)).fetchone()
            if row:
                dfn = row[0]
            elif re.search(r"[\u4e00-\u9fff]", t) and len(t) >= 3:
                bgs = [t[i:i + 2] for i in range(len(t) - 1)]
                dfs = []
                for bg in bgs:
                    r2 = db.execute("SELECT df FROM term_df WHERE term=?", (bg,)).fetchone()
                    if r2:
                        dfs.append(r2[0])
                if len(dfs) == len(bgs):
                    dfn = min(dfs)  # 子串 df 的上界估计
        if dfn is None:
            dfn = sum(1 for b in blob_map.values() if t in b)
        idf[t] = max(0.35, math.log((n_docs + 1) / (dfn + 1)) + 0.45)
    ql = q.lower()
    ALIAS_PHRASES = {}
    if ALIAS_MODE != "off":
        for r in rows:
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
            s += 300; hit.append("name")
        if ALIAS_MODE in ("phrase", "both") and len(ql) >= 4:
            n_al = 0
            for a in ALIAS_PHRASES.get(r["id"], ()):
                if len(a) >= 4 and (a in ql or ql in a):
                    n_al += 1
                    if n_al >= 2:
                        break
            if n_al:
                s += ALIAS_PW * n_al; hit.append("alias")
        for t, w in terms:
            if not t:
                continue
            wt = w * idf.get(t, 1.0)
            if t in name:
                s += 110 * wt; hit.append("name")
            if ALIAS_MODE in ("bigram", "both") and t in alias and idf.get(t, 1.0) >= ALIAS_IDF_MIN:
                s += ALIAS_W * (min(wt, ALIAS_TOKEN_CAP) if ALIAS_TOKEN_CAP > 0 else wt); hit.append("alias")
            if t in desc:
                s += 45 * wt; hit.append("desc")
            if t in tags:
                s += 40 * wt; hit.append("tags")
            if t in heads:
                s += 25 * wt; hit.append("head")
            if t in exc:
                s += 8 * wt; hit.append("body")
        if len(hit) >= 2:
            s += len(set(hit)) * 12
        if phase_terms:
            blob = name + " " + desc + " " + tags + " " + heads
            if any(p in blob for p in phase_terms):
                s += 20; hit.append("phase")
            if any(p in (r["category"] or "").lower() or p in (r["catalog"] or "").lower() for p in phase_terms):
                s += 10
        if s <= 0:
            return 0.0, set()
        s += min(10.0, math.log1p(max(0, r["use_count"] or 0)) * 2)
        # 状态先验：现役卡（可直接 skill_view）在同分附近优先于归档卡（要 load:）
        # 实测 1.15：top5 里现役卡占比 40%→56%，36 条现场口语评测不退化；1.25 起开始抢位。
        if r["status"] == "enabled":
            s *= float(os.environ.get("SKILLFIND_BOOST", "1.15"))
        return s, set(hit)

    # 两段式：先窄字段粗排（快），再对候选补 headings/excerpt 精排（准）。
    rough = []
    for r in rows:
        s, hit = score_row(r, r["headings"] or "")
        if s > 0:
            rough.append((s, r, hit))
    rough.sort(key=lambda x: (-x[0], -(x[1]["use_count"] or 0), x[1]["name"]))
    # 全文召回通道：词只写在正文/legacy 里时粗排分数=0，永远进不了候选。
    # body_fts(trigram) 按稀有词反查，给低分保底，让它们进精排而不是被丢掉。
    try:
        rare = [t for t, w in terms if len(t) >= 4 and idf.get(t, 0) >= 3.0][:3]
        if rare:
            expr = " OR ".join('"%s"' % t.replace('"', "") for t in rare)
            ids = [row[0] for row in db.execute(
                "SELECT rowid FROM body_fts WHERE body_fts MATCH ? LIMIT 400", (expr,))]
            if ids:
                byid = {r["id"]: r for r in rows}
                present = {r["id"] for _, r, _ in rough}
                for cid in ids:
                    if cid in present or cid not in byid:
                        continue
                    rough.append((38.0 + 8.0 * len(rare), byid[cid], {"recall"}))
    except Exception:
        pass
    rough.sort(key=lambda x: (-x[0], -(x[1]["use_count"] or 0), x[1]["name"]))
    cand = rough[: max(args.top * 15, 240)]
    extra = {}
    ids = [c[1]["id"] for c in cand]
    for i in range(0, len(ids), 400):
        chunk = ids[i:i + 400]
        qmark = ",".join("?" * len(chunk))
        for row in db.execute(f"SELECT id,headings,excerpt FROM skills WHERE id IN ({qmark})", chunk):
            extra[row["id"]] = (row["headings"] or "", row["excerpt"] or "")
    scored = []
    for s, r, hit in cand:
        h, e = extra.get(r["id"], ("", ""))
        s2, hit2 = score_row(r, h, e)
        scored.append((s2 if s2 > 0 else s, r, hit2 or hit))
    scored.sort(key=lambda x: (-x[0], -(x[1]["use_count"] or 0), x[1]["name"]))
    top = scored[: max(args.top * 6, 80)]
    if not args.fast:
        for i, (s, r, hit) in enumerate(top):
            try:
                body = card_text(r)
            except Exception:
                continue
            cnt = 0
            for t, w in terms:
                c = body.lower().count(t)
                if c:
                    cnt += min(c, 8) * w * idf.get(t, 1.0)
            if cnt:
                top[i] = (s + min(25.0, cnt * 0.8), r, hit | {"deep"})
        top.sort(key=lambda x: (-x[0], -(x[1]["use_count"] or 0), x[1]["name"]))
    top = top[: args.top]
    out = []
    for s, r, hit in top:
        if r["status"] == "enabled" or not r["catalog"]:
            load = f"skill_view(name='{r['name']}')"
            status = "E"
        else:
            load = f"skill_view(name='{r['catalog']}', file_path='references/legacy/{r['name']}.md')"
            status = "D"
        out.append({
            "score": round(s, 1), "status": status, "name": r["name"],
            "category": r["category"], "catalog": r["catalog"], "description": r["description"],
            "load": load, "hits": sorted(hit), "use_count": r["use_count"],
            "body_path": r["body_path"], "legacy": r["legacy"],
        })
    # 真实检索留痕：归档卡加载记在目录卡上，只能靠这里量“实战有没有被检索出来”
    # 评测/门禁会设 SKILL_FIND_NOLOG=1，避免测试污染统计
    if q and os.environ.get("SKILL_FIND_NOLOG") != "1":
        try:
            import time as _t
            with open(os.environ.get("ARSENAL_LOG") or os.path.join(HERE, "query.log"), "a", encoding="utf-8") as f:
                f.write(json.dumps({"ts": _t.strftime("%Y-%m-%d %H:%M:%S"), "q": q,
                                    "phase": phase, "top": [x["name"] for x in out]},
                                   ensure_ascii=False) + "\n")
        except Exception:
            pass
    if args.json:
        print(json.dumps(out, ensure_ascii=False, indent=1))
        return
    print(f"# {len(out)} hits for: {q}" + (f"  [phase={phase}]" if phase else ""))
    for i, x in enumerate(out, 1):
        print(f"\n{i}. [{x['status']}] {x['name']}  score={x['score']}  cat={x['category']}" + (f"  catalog={x['catalog']}" if x['catalog'] else ""))
        d = re.sub(r"\s+", " ", x["description"])[:220]
        print(f"   {d}")
        print(f"   hits={','.join(x['hits'])}  load: {x['load']}")

if __name__ == "__main__":
    main()

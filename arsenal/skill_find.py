#!/usr/bin/env python3
"""Arsenal finder: search every enabled + archived skill by stack, symptom, or phase.

Usage:
  python3 skill_find.py "若依 druid 未授权" --phase auth
  python3 skill_find.py "cloudflare origin" --deep --top 15
  python3 skill_find.py "telegram mini app wallet" --json
"""
import os, re, sys, json, sqlite3, math, argparse
from pathlib import Path

import functools

# ── 子串误命中闸（ASCII 词边界）─────────────────────────────────────
# 老口径是裸 `tok in text`，ASCII 短词于是吃进更长的词：
#   word ⊂ password / wordpress、orm ⊂ ObjectStateFormatter、us/se ⊂ reuse，
#   结果「word 报告」被 password-spray 抢走、「ORM 注入」被 ObjectStateFormatter 抢走。
# 现在：纯 ASCII 且长度 >=3 的 token 按词边界匹配；含中文（二字组靠子串才有用）
# 或含 -/_ 等符号的 token（cve-2024-xxx / ci/cd / ad ）保持原子串语义。
# 开关（默认关 = 老口径）：SKILLFIND_TOKEN_BOUNDARY=1 打开 ASCII 词边界闸。
TOKEN_BOUNDARY = os.environ.get("SKILLFIND_TOKEN_BOUNDARY", "0") == "1"
# 正文深度计数要不要也走词边界。正文只在前 80 名里重排（造不出假候选），而英文正文里
# 屈折形（Kerberoasting / scanners）是正常写法，卡死边界会白丢召回 —— 默认关闭，
# 要连正文计数一起卡边界时设 SKILLFIND_BODY_BOUNDARY=1。
BODY_BOUNDARY = os.environ.get("SKILLFIND_BODY_BOUNDARY", "0") == "1"
# 边界口径：
#   strict  只用 (?<![a-z0-9])tok(?![a-z0-9]) —— 字面口径。
#           实测代价：英文屈折形全丢（kerberoasting 不再命中 kerberoast、scanners 不再
#           命中 scanner），Set A/同口径 top3 掉 ~0.9pp，而 word⊂password、orm⊂ObjectStateFormatter
#           这类 infix 假命中跟屈折是两回事。
#   inflect 词边界 + 右侧英文屈折后缀白名单（s/es/ed/ing/ings/er/ers/ion/ions/ly/al）。
#           屈折照旧命中，而 password/wordpress/ObjectStateFormatter 仍然被挡住
#           （press 不在白名单、orm 在 ObjectStateFormatter 里是 infix，左侧边界就否了）。
#   graded  词边界命中给满分、只被更长单词撞上的子串命中按 SUB_W 折算（默认 0.25）。
#           既不丢「creds→credentials」「exist→existing」这种词形模糊召回，也不让
#           password/wordpress/ObjectStateFormatter 这种撞进别人单词的命中把分吃满。
BOUNDARY_MODE = os.environ.get("SKILLFIND_BOUNDARY_MODE", "graded")
SUB_W = float(os.environ.get("SKILLFIND_SUB_W", "0.25"))
_INFLECTS = ("ings", "ing", "ion", "ions", "ers", "er", "es", "ed", "ly", "al", "s", "")
_ASCII_TOK_RE = re.compile(r"^[a-z0-9]+$", re.I)
# 词边界判定用的「词内字符」集合（等价于正则里的 [a-z0-9] + IGNORECASE）
_ALNUM = frozenset("abcdefghijklmnopqrstuvwxyz0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ")


@functools.lru_cache(maxsize=4096)
def _tok_pattern(tok):
    """按 token 缓存编译好的边界正则（2657 张卡 x 多 token 不重复编译）。"""
    core = r"(?<![a-z0-9])" + re.escape(tok)
    if BOUNDARY_MODE == "inflect":
        core += r"(?:ings|ing|ion|ions|ers|er|es|ed|ly|al|s)?"
    return re.compile(core + r"(?![a-z0-9])", re.I)


def _needs_boundary(tok):
    return TOKEN_BOUNDARY and len(tok) >= 3 and _ASCII_TOK_RE.match(tok) is not None


def _right_ok(text, j):
    """右侧边界：strict 要求立刻断词；inflect 允许后面跟一个英文屈折后缀。"""
    if BOUNDARY_MODE == "strict":
        return j >= len(text) or text[j] not in _ALNUM
    for sfx in _INFLECTS:
        k = j + len(sfx)
        if text.startswith(sfx, j) and (k >= len(text) or text[k] not in _ALNUM):
            return True
    return False


def _needs_boundary_n(tok):
    """正文计数口：多一道 BODY_BOUNDARY 开关（正文只重排已有候选，召回风险更大）。"""
    return BODY_BOUNDARY and _needs_boundary(tok)


def _hit(tok, text):
    """查询词是否命中字段文本：ASCII 短词走词边界，其余保持子串。

    text 需已 lower()（现有调用点都在 lower 过的字段上判断）。
    """
    if not tok or not text:
        return False
    if not _needs_boundary(tok):
        return tok in text
    if tok not in text:      # 便宜的子串预判：绝大多数 token 在这张卡的字段里根本不出现
        return False
    return _tok_pattern(tok).search(text) is not None


def _hitw(tok, text):
    """命中强度：1.0=词边界命中，SUB_W=只被更长单词撞上，0=没命中。

    graded 模式下用它替代布尔 _hit —— 假命中的分被压低而不是清零，
    这样「creds 撞上 credentials」这类词形模糊召回还在，但压不过真正写对词的卡。
    """
    if BOUNDARY_MODE != "graded":
        return 1.0 if _hit(tok, text) else 0.0
    if not tok or not text:
        return 0.0
    if not _needs_boundary(tok):
        return 1.0 if tok in text else 0.0
    if tok not in text:          # 便宜的子串预判先走：绝大多数 token 根本不出现
        return 0.0
    if _tok_pattern(tok).search(text):
        return 1.0
    return SUB_W


def _hit_n(tok, text, cap=8):
    """命中次数，封顶 cap（正文深度加分沿用 min(c,8) 的口径）。

    口径与 _hit 相同，但用 find() 逐次定位再看两侧字符，代价 O(命中数)，
    不用整段正文过一遍正则 —— 2657 张卡 x 5466 条评测查询才扛得住。
    """
    if not tok or not text:
        return 0
    if not _needs_boundary_n(tok):
        return min(text.count(tok), cap)
    raw = text.count(tok)
    if not raw:
        return 0
    # graded 下结果 = min(n + (raw-n)*SUB_W, cap)，随 n 单调增；撞满 cap 的两种情形直接返回，
    # 不必把正文里每一次出现都走一遍（否则 the/use 这类高频词的正文计数会把整轮评测拖慢十倍）。
    graded = BOUNDARY_MODE == "graded"
    if graded and raw * SUB_W >= cap:
        return float(cap)
    n = 0
    L = len(tok)
    i = text.find(tok)
    while i >= 0:
        j = i + L
        if (i == 0 or text[i - 1] not in _ALNUM) and _right_ok(text, j):
            n += 1
            if n >= cap:
                return float(cap)
        i = text.find(tok, i + 1)
    if graded:
        return min(n + (raw - n) * SUB_W, float(cap))
    return float(min(n, cap))

HERE = os.path.dirname(os.path.abspath(__file__))
DB = os.environ.get("ARSENAL_DB") or "/root/.hermes/arsenal/arsenal.db"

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
            a = (r.get("aliases") or "").lower().strip()
            # 防御：builder 旧版把 yaml null 写成字符串 "None"，全库每张卡 alias 都成 "none"，
            # 查询里只要出现 none → 全库 +ALIAS_PW → 排序退化成按其它分排（2026-12-08 实测）
            if a and a not in ("none", "null", "nil", "~"):
                ALIAS_PHRASES[r["id"]] = [x for x in a.split() if x]

    def score_row(r, heads="", exc=""):
        name = (r["name"] or "").lower()
        desc = (r["description"] or "").lower()
        alias = (r.get("aliases") or "").lower()
        tags = (r["tags"] or "").lower()
        # tags 的人工 token 集：查询词命中整 token（不是子串）是最强信号。
        # 泛词如「未授权」在几百张 desc 里都出现，score_row 的 desc 通道会把它拉平；
        # 整 token 命中能把它和「只是正文提过」区分开。
        tag_toks = set(t for t in re.split(r"[\s,;，；|/]+", tags) if t) if tags else set()
        heads = (heads or "").lower()
        exc = (exc or "").lower()
        s = 0.0
        hit = []
        if ql and ql in name:
            s += 300; hit.append("name")
        if ALIAS_MODE in ("phrase", "both") and len(ql) >= 4:
            best = 0.0
            for a in ALIAS_PHRASES.get(r["id"], ()):
                # 强命中：整条口语短语出现在查询里。≥6 字符下限把 none/null 这类
                # 通用词挡在外面 —— 否则「查询里恰好有这个词」就变成全库加分。
                if len(a) >= 6 and a in ql:
                    best = 1.0
                    break
                # 弱命中：查询是短语的子串，≥10 字符才给，防短词互撞。
                if len(a) >= 10 and ql in a:
                    best = max(best, 0.35)
            if best:
                s += ALIAS_PW * best; hit.append("alias")
        for t, w in terms:
            if not t:
                continue
            wt = w * idf.get(t, 1.0)
            g = _hitw(t, name)
            if g:
                s += 150 * wt * g; hit.append("name")
            if ALIAS_MODE in ("bigram", "both") and _hitw(t, alias) and idf.get(t, 1.0) >= ALIAS_IDF_MIN:
                s += ALIAS_W * (min(wt, ALIAS_TOKEN_CAP) if ALIAS_TOKEN_CAP > 0 else wt); hit.append("alias")
            g = _hitw(t, desc)
            if g:
                s += 45 * wt * g; hit.append("desc")
            g = _hitw(t, tags)
            if g:
                s += 62 * wt * g; hit.append("tags")
            # 整 token 命中 tags：比子串命中强得多，给固定加成
            if t in tag_toks:
                s += 80; hit.append("tagtok")
            g = _hitw(t, heads)
            if g:
                s += 25 * wt * g; hit.append("head")
            g = _hitw(t, exc)
            if g:
                s += 8 * wt * g; hit.append("body")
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
                body = card_text(r).lower()
            except Exception:
                continue
            cnt = 0
            for t, w in terms:
                c = _hit_n(t, body, 8)
                if c:
                    cnt += c * w * idf.get(t, 1.0)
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
            with open(os.environ.get("ARSENAL_LOG") or "/root/.hermes/arsenal/query.log", "a", encoding="utf-8") as f:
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

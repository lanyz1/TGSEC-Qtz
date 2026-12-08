#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Index the real TGSEC 0day/PoC library plus CVE indexes and local PoC repos.

合并版（merge-domains-0day）：
  原 build() 的 6 段收录规则一字未动 -> source='vuln_build'（22,240 条那部分行为一致）。
  在第 6 段之后、写库之前新增【第 7 段】：把 domains/0day-exploits 下原规则漏收的
  可跑 PoC 目录 / README-only 包 / 单篇 md 全部补进来 -> source='domains-0day'。
  这样 DROP TABLE 重建后不会再丢掉那批补齐数据（对齐 /root/_poc_fill.py 的逻辑）。
  再加【第 8 段】搬运行：本次扫不出来但旧库已有的行原样带回（source 保持原值），
  重建因此永不缩水。

DDL 增加三列溯源字段：
  source   TEXT    'vuln_build' = 原 6 段；'domains-0day' = 第 7 段补入
  poc_type TEXT    python|shell|go|java|c|php|js|nuclei|http|html|md|mixed
  nbytes   INTEGER 该条目相关文件/目录字节

用法：
  python3 -X utf8 vuln_build.py --dry-run     # 只统计，不碰库
  VULN_DRY=1 python3 -X utf8 vuln_build.py    # 同上（环境变量写法）
  python3 -X utf8 vuln_build.py               # 真跑：备份 + DROP 重建
  python3 -X utf8 vuln_build.py --force       # 允许总条数少于重建前（人工确认时用）
  python3 -X utf8 vuln_build.py --no-carry    # 不搬运旧库行（不推荐）

幂等口径：
  同一 path 在【同一 source 内】只插一条；重复跑条数完全一致，不会膨胀。
  第 8 段「搬运行」把本次扫不出来、旧库已有的行原样带回 —— 重建只会变大不会变小。
"""
import os, re, json, sqlite3, sys, glob, shutil, datetime

OUT = "/root/.hermes/arsenal/vuln.db"
TGSEC = "/root/TGSEC-Qtzuu"
INTEL = "/root/intel"
ZERO = os.path.join(TGSEC, "domains", "0day-exploits")
SK = "/root/.hermes/skills/security"
LOCAL = ["/root/p2s", "/root/php2shell", "/root/cve-2026-87902-poc", "/root/hunt_php2shell"]
CVE_RE = re.compile(r"CVE-\d{4}-\d{4,}", re.I)
SKIP_DIRS = {".git", "__pycache__", "node_modules", ".venv", "venv", "dist", "build"}
CODE_EXT = (".md", ".txt", ".py", ".sh", ".go", ".rs", ".js", ".ts", ".pl", ".rb", ".yml", ".yaml", ".json")
SCRIPT_EXT = (".py", ".sh", ".go", ".rs", ".js", ".ts", ".pl", ".rb", ".ps1",
              ".java", ".php", ".c", ".cpp", ".exe", ".txt")

BAK_DIR = "/root/_deploy"
DRY = os.environ.get("VULN_DRY") == "1" or any(a in ("--dry-run", "--dry") for a in sys.argv[1:])
FORCE = "--force" in sys.argv[1:]
NOCARRY = "--no-carry" in sys.argv[1:]


def load_existing():
    """读旧库现有行（DROP 之前）。用于把本次扫不出来、但库里已有的行原样带回。"""
    if not os.path.exists(OUT):
        return []
    try:
        ro = sqlite3.connect("file:%s?mode=ro" % OUT, uri=True)
        cols = [r[1] for r in ro.execute("PRAGMA table_info(entries)")]
        if not cols:
            ro.close()
            return []
        sel = "kind,cve,product,title,path,dirpath,files,excerpt"
        if "source" in cols:
            sel += ",source,poc_type,nbytes"
        rows = ro.execute("SELECT %s FROM entries ORDER BY id" % sel).fetchall()
        ro.close()
    except Exception:
        return []
    out = []
    for r in rows:
        r = tuple(r)
        if len(r) == 8:
            r = r + ("vuln_build", None, None)
        out.append(r)
    return out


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


# ============================================================================
# 第 7 段用的辅助函数（保持 /root/_poc_fill.py 的原语义，不改名不改行为）
# ============================================================================
O0_JUNK = {'.git', '__pycache__', 'node_modules', '.venv', 'venv', 'dist', 'build',
           '.gradle', 'target', '.idea', '.mvn', 'src', 'main', 'com', 'org', 'res',
           'resources', 'assets', 'static', 'webapp', 'WEB-INF', 'gradle', 'checksums',
           'wrapper', 'logs', 'objects', 'refs', 'hooks', 'branches', 'obj', 'pkg'}

O0_GENERIC_DOC = {'readme.md', 'readme.txt', 'readme', 'analysis.md', 'setup.md',
                  'summary.md', 'index.md', 'changelog.md', 'security.md',
                  'contributing.md', 'license.md', 'todo.md', 'notes.md', 'install.md',
                  'usage.md', 'makefile', 'dockerfile'}

O0_CODE_EXT = {'.py', '.sh', '.go', '.java', '.c', '.cpp', '.cc', '.php', '.js', '.ts',
               '.mjs', '.cjs', '.mts', '.rb', '.pl', '.rs', '.ps1', '.bat', '.cs', '.kt', '.swift'}
O0_TMPL_EXT = {'.yml', '.yaml', '.http', '.nuclei'}
O0_DOC_EXT = {'.md', '.txt'}
O0_ENTRY_ORDER = ['run.sh', 'poc.py', 'exploit.py', 'exploit.sh', 'poc.sh', 'main.go',
                  'poc.php', 'poc.java', 'main.java', 'poc.rb', 'poc.js', 'poc.c']
O0_NOISE_DIR = {'docs', 'doc', 'artifacts', 'artifact', 'tools', 'tool', 'scripts', 'script',
                'examples', 'example', 'lab', 'poc', 'pocs', 'exploit', 'src', 'tests',
                'test', 'output', 'out', 'result', 'results', 'screenshots', 'screenshot',
                'data', 'tmp', 'build', 'bin', 'fixtures', 'demo', 'demos', 'payloads',
                'gadget', 'gadgets', 'helper', 'utils', 'prod'}


def one_line(text, limit=200):
    s = re.sub(r'\s+', ' ', text or '').strip()
    return s[:limit]


def heading0(path, limit=180):
    """_poc_fill 语义的 H1：先剥 YAML front matter，没有 H1 返回空串。"""
    lines = read(path, 12000).splitlines()
    i = 0
    if lines and lines[0].strip() == '---':
        for j in range(1, min(len(lines), 60)):
            if lines[j].strip() in ('---', '...'):
                i = j + 1
                break
    for line in lines[i:]:
        s = line.strip()
        if s.startswith('#'):
            t = s.lstrip('#').strip()
            if len(t) >= 3:
                return t[:limit]
    return ''


def find_cve0(*texts):
    for t in texts:
        if not t:
            continue
        m = CVE_RE.search(t)
        if m:
            return m.group(0).upper()
    return ''


def detect_type0(dirpath, files):
    exts = {os.path.splitext(f)[1].lower() for f in files}
    for f in files:
        if os.path.splitext(f)[1].lower() in ('.yml', '.yaml', '.nuclei'):
            body = read(os.path.join(dirpath, f), 1200)
            if re.search(r'^\s*id\s*:', body, re.M) and re.search(r'^\s*info\s*:', body, re.M):
                return 'nuclei'
    if '.java' in exts:
        return 'java'
    if '.py' in exts:
        return 'python'
    if '.sh' in exts:
        return 'shell'
    if '.go' in exts:
        return 'go'
    if '.php' in exts:
        return 'php'
    if exts & {'.c', '.cpp', '.cc'}:
        return 'c'
    if exts & {'.js', '.ts'}:
        return 'js'
    if exts & O0_TMPL_EXT:
        return 'nuclei' if '.nuclei' in exts else 'http'
    if exts & O0_DOC_EXT:
        return 'md'
    return 'mixed'


def nearest_readme(dirpath):
    p = dirpath
    for _ in range(4):
        if not p.startswith(ZERO) or p == ZERO:
            break
        for fn in ('README.md', 'readme.md', 'ANALYSIS.md', 'analysis.md', 'poc.md', 'POC.md'):
            fp = os.path.join(p, fn)
            if os.path.isfile(fp):
                return fp
        p = os.path.dirname(p)
    return ''


def relparts(dirpath):
    return dirpath[len(ZERO) + 1:].split('/') if dirpath != ZERO else []


def product_of(dirpath):
    parts = relparts(dirpath)
    if not parts:
        return ''
    generic = {'poc-catalog', '_auto-poc', 'gh-2026-batch', 'gh-2026-batch2', 'cve',
               'case-studies', 'autocve-tooling', 'pocs-collection', '_indexes',
               'vfs-for-git', 'cybermeowfia'}
    if parts[0] in generic and len(parts) > 1:
        return parts[0] + '/' + parts[1]
    return parts[0]


def dir_product(dirpath):
    """文章类条目的产品名：父目录名；父目录是 docs/lab 这类通用名时上溯到产品桶。"""
    name = os.path.basename(dirpath)
    if name.lower() in O0_NOISE_DIR:
        return product_of(os.path.dirname(dirpath)) or name
    return name


def collect_0day(base_rows):
    """第 7 段：domains/0day-exploits 里原 6 段漏收的 PoC，补成 11 元组。

    收录单位（互不重复）：
      A. 可跑的 PoC 目录        -> kind='poc-dir'
      B. README-only 包         -> kind='poc-dir'
      C. 目录里的单篇漏洞文章   -> kind='poc-file'
    覆盖判定：原 6 段已收的 path/dirpath 及其所有上级目录全部跳过（同一路径不重复插）。
    """
    known = set()
    for r in base_rows:
        if r[4]:
            known.add(r[4].rstrip('/'))
        if r[5]:
            known.add(r[5].rstrip('/'))
    prefix_known = set()
    for k in known:
        p = os.path.dirname(k)
        while p and p.startswith(ZERO):
            prefix_known.add(p)
            p = os.path.dirname(p)

    rows = []
    seen_paths = set()

    for root, dirs, files in os.walk(ZERO):
        dirs[:] = sorted(d for d in dirs if d not in O0_JUNK and not d.startswith('.'))
        parts = relparts(root)
        if parts and any(x in O0_JUNK for x in parts):
            continue
        real = [f for f in files if not f.startswith('.')]
        if not real:
            continue
        if (root in known) or (root in prefix_known):
            continue

        byext = {}
        for f in real:
            fp = os.path.join(root, f)
            try:
                if os.path.getsize(fp) == 0:
                    continue
            except OSError:
                continue
            byext.setdefault(os.path.splitext(f)[1].lower(), []).append(f)

        code_files = [f for e in O0_CODE_EXT for f in byext.get(e, [])]
        tmpl_files = [f for e in O0_TMPL_EXT for f in byext.get(e, [])]

        # --- A. 可跑的 PoC 目录 ---
        if code_files or tmpl_files:
            ordered = []
            for want in O0_ENTRY_ORDER:
                if want in real:
                    ordered.append(want)
            ordered += [f for f in code_files if f not in ordered]
            ordered += [f for f in tmpl_files if f not in ordered]
            ordered += [f for f in real if os.path.splitext(f)[1].lower() in O0_DOC_EXT and f not in ordered]
            ordered = [f for f in ordered if f.lower() not in ('license', 'citations.cff')][:12]
            rp = nearest_readme(root)
            head = heading0(rp) if rp else ''
            base = os.path.basename(root)
            cve = find_cve0(base, '/'.join(parts), os.path.basename(rp) if rp else '',
                            read(rp, 2500) if rp else '', ' '.join(ordered))
            title = head or base
            excerpt = one_line(read(rp, 1200), 900) if rp else one_line(
                read(os.path.join(root, ordered[0]), 600), 400)
            nbytes = 0
            for f in real:
                try:
                    nbytes += os.path.getsize(os.path.join(root, f))
                except OSError:
                    pass
            path = rp or root
            if path in seen_paths:
                path = root
            rows.append(('poc-dir', cve, product_of(root), title, path, root,
                         ','.join(ordered), excerpt, 'domains-0day',
                         detect_type0(root, ordered), nbytes))
            seen_paths.add(path)

        # --- B. 只有 README 的 PoC 包 ---
        if not code_files and not tmpl_files:
            rmc = ''
            for n in ('README.md', 'readme.md', 'ANALYSIS.md', 'analysis.md', 'poc.md', 'POC.md'):
                fp = os.path.join(root, n)
                if os.path.isfile(fp):
                    rmc = fp
                    break
            if rmc:
                try:
                    rsz = os.path.getsize(rmc)
                except OSError:
                    rsz = 0
                if rsz >= 800 and rmc not in seen_paths:
                    fl = [os.path.basename(rmc)] + [f for f in real
                                                    if os.path.splitext(f)[1].lower() in ('.html', '.patch', '.txt', '.http')
                                                    and f != os.path.basename(rmc)][:5]
                    cve = find_cve0(os.path.basename(root), '/'.join(parts),
                                    os.path.basename(rmc), read(rmc, 2500))
                    ptype = 'html' if any(x.lower().endswith('.html') for x in fl) else 'md'
                    nb = 0
                    for f in fl:
                        try:
                            nb += os.path.getsize(os.path.join(root, f))
                        except OSError:
                            pass
                    rows.append(('poc-dir', cve, product_of(root),
                                 heading0(rmc) or os.path.basename(root),
                                 rmc, root, ','.join(fl), one_line(read(rmc, 1200), 900),
                                 'domains-0day', ptype, nb))
                    seen_paths.add(rmc)

        # --- C. 目录里的单篇漏洞文章（文件名带 CVE 的已由原 6 段收录）---
        for f in byext.get('.md', []):
            stem = os.path.splitext(f)[0]
            if f.lower() in O0_GENERIC_DOC or stem.lower() in ('license', 'changelog'):
                continue
            fp = os.path.join(root, f)
            try:
                size = os.path.getsize(fp)
            except OSError:
                continue
            if size < 120:
                continue
            if CVE_RE.search(f):
                continue
            if fp in seen_paths:
                continue
            head_txt = read(fp, 3000)
            heading = heading0(fp) or stem
            ttl = heading.strip()
            if not re.search(r'[一-鿿]', ttl) and not CVE_RE.search(ttl) and len(ttl) < 14:
                continue
            cve = find_cve0(stem, head_txt)
            rows.append(('poc-file', cve, dir_product(root), heading[:180],
                         fp, root, f, one_line(head_txt, 900), 'domains-0day', 'md', size))
            seen_paths.add(fp)

    return rows


# ============================================================================
# 原 build()：6 段收录规则保持原样
# ============================================================================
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
                for f in sorted(files):
                    if f.lower().endswith(SCRIPT_EXT) and f not in fl:
                        fl.append(f)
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

    # 7) 【合并新增】domains/0day-exploits 漏收 PoC 补齐段（写库之前）
    extra = collect_0day(out)
    # 幂等：同一 path 在 domains-0day 这一段里只留一条（重复跑不会膨胀）
    dedup, seen7 = [], set()
    for r in extra:
        if r[4] in seen7:
            continue
        seen7.add(r[4]); dedup.append(r)
    extra = dedup

    fresh = [tuple(r) + ("vuln_build", None, None) for r in out] + extra

    # 8) 【合并新增】旧库搬运行：本次扫不出来、但库里已有的行原样带回，保证重建永不缩水
    #    （磁盘漂移 / skill 库改动会改变收录结果，靠这一步兜住）
    carry = []
    if not NOCARRY:
        fresh_keys = {(r[1], r[4], r[0], r[8]) for r in fresh}
        for r in load_existing():
            key = (r[1], r[4], r[0], r[8])
            if key in fresh_keys:
                continue
            fresh_keys.add(key)
            carry.append(r)
    final = fresh + carry

    stat = {
        "db": OUT, "dry": bool(DRY),
        "entries_total": len(final),
        "legacy_rows": len(out),
        "domains_0day_rows": len(extra),
        "carried_rows": len(carry),
        "zero": os.path.isdir(ZERO),
        "bytes_sum_0day": sum((r[10] or 0) for r in extra),
    }
    stat["by_source"] = {}
    for r in final:
        stat["by_source"][r[8] or "vuln_build"] = stat["by_source"].get(r[8] or "vuln_build", 0) + 1
    stat["no_carry"] = bool(NOCARRY)
    stat["by_kind"] = {}
    for r in final:
        stat["by_kind"][r[0]] = stat["by_kind"].get(r[0], 0) + 1
    stat["kind_0day"] = {}
    for r in extra:
        stat["kind_0day"][r[0]] = stat["kind_0day"].get(r[0], 0) + 1
    stat["type_0day"] = {}
    for r in extra:
        stat["type_0day"][r[9]] = stat["type_0day"].get(r[9], 0) + 1
    stat["cve_rows"] = sum(1 for r in final if r[1])
    stat["distinct_cve"] = len({r[1] for r in final if r[1]})

    db_before = None
    if os.path.exists(OUT):
        try:
            ro = sqlite3.connect("file:%s?mode=ro" % OUT, uri=True)
            db_before = ro.execute("SELECT count(*) FROM entries").fetchone()[0]
            ro.close()
        except Exception:
            db_before = None
    stat["db_rows_before"] = db_before

    dump = os.environ.get("VULN_DUMP")
    if dump:
        with open(dump, "w", encoding="utf-8") as f:
            for r in final:
                f.write("%s\t%s\t%s\t%s\n" % (r[8] or "vuln_build", r[0], r[1] or "", r[4] or ""))
        stat["dump"] = dump

    if DRY:
        print(json.dumps(stat, ensure_ascii=False, indent=1))
        print("--- sample domains-0day poc-dir ---")
        for r in [x for x in extra if x[0] == 'poc-dir'][:8]:
            print("  %-8s %-12s %-26s %s" % (r[9], r[1] or '-', r[2][:26], r[5][len(ZERO) + 1:]))
        print("--- sample domains-0day poc-file ---")
        for r in [x for x in extra if x[0] == 'poc-file'][:6]:
            print("  %-26s %-10s %s" % (r[2][:26], r[1] or '-', r[3][:86]))
        return stat

    # 真跑前的护栏：总条数不得少于重建前（数据持久性红线）
    if db_before is not None and len(final) < db_before and not FORCE:
        print(json.dumps({"aborted": True, "reason": "would_shrink",
                          "db_rows_before": db_before, "entries_total": len(final),
                          "hint": "确认无误后加 --force"}, ensure_ascii=False), file=sys.stderr)
        sys.exit(3)

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    # 自动备份（DROP 之前）
    os.makedirs(BAK_DIR, exist_ok=True)
    if os.path.exists(OUT):
        bak = os.path.join(BAK_DIR, "vuln.db.auto-%s" % datetime.datetime.now().strftime('%Y%m%d-%H%M%S'))
        shutil.copy2(OUT, bak)
        stat["backup"] = bak

    db = sqlite3.connect(OUT)
    db.execute("DROP TABLE IF EXISTS entries")
    db.execute("""CREATE TABLE entries(
        id INTEGER PRIMARY KEY, kind TEXT, cve TEXT, product TEXT, title TEXT,
        path TEXT, dirpath TEXT, files TEXT, excerpt TEXT,
        source TEXT, poc_type TEXT, nbytes INTEGER)""")
    db.executemany("INSERT INTO entries(kind,cve,product,title,path,dirpath,files,excerpt,"
                   "source,poc_type,nbytes) VALUES (?,?,?,?,?,?,?,?,?,?,?)", final)
    db.execute("CREATE INDEX idx_cve ON entries(cve)")
    db.execute("CREATE INDEX idx_product ON entries(product)")
    db.execute("CREATE INDEX idx_source ON entries(source)")
    db.execute("CREATE INDEX idx_path ON entries(path)")
    db.commit()
    try:
        db.execute("VACUUM")
        db.commit()
    except Exception as e:
        print("vacuum skipped: %s" % e, file=sys.stderr)

    stat["db_rows_after"] = db.execute("SELECT count(*) FROM entries").fetchone()[0]
    stat["integrity"] = db.execute("PRAGMA integrity_check").fetchone()[0]
    stat["source_dist"] = dict(db.execute(
        "SELECT source, count(*) FROM entries GROUP BY source").fetchall())
    db.close()
    stat["bytes"] = os.path.getsize(OUT)
    print(json.dumps(stat, ensure_ascii=False, indent=1))
    return stat


if __name__ == "__main__":
    build()

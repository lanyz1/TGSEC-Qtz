#!/usr/bin/env python3
"""索引重建后的门禁：结构完整性 + 路由回归 + 新卡吸收有效性。

背景：cron 每 30 分钟重建索引，但重建只保证「建得出来」，不保证「调得到」。
本门禁把三件事钉死：
  1) 索引里的卡名集合 == 磁盘 SKILL.md 的卡名集合（递归 glob，兼容一级/二级目录）
  2) body_path / 归档 legacy 文件全部存在；route-hit 30/30；
     现场口语评测三 phase TOP3 必须满分，TOP1 允许 1 条同族互抢
  3) **新吸收/改动过的卡**（按 SKILL.md 内容 md5 与上次门禁比对，不看 mtime）：
     用「卡名 + 描述里最稀有的词」检索必须进 top10；调不到 = 吸收无效，FAIL 点名

用法：
  python3 post_rebuild_gate.py            # 全量门禁（首次运行只建基线，不测新卡）
  python3 post_rebuild_gate.py --quiet    # 通过时只打一行
  GATE_FORCE_FAIL=1 ...                   # 自检告警通道

退出码 0=通过，1=有硬伤。状态文件 gate_state.json 保存每张卡的内容指纹。
"""
import os, sys, json, glob, time, sqlite3, subprocess, io, contextlib, re, hashlib

ARS = os.environ.get("ARSENAL_DIR", "/root/.hermes/arsenal")
DB = os.path.join(ARS, "arsenal.db")
# 卡根与 arsenal_build.py 同口径（双根）：ARSENAL_ROOTS="a;b" 显式给多个根；
# 未设时默认 <KB>/hermes-skills + <KB>/cards（KB = ARS 的上一级）；老的单根写法
# ARSENAL_SKILLS 仍然生效——它替换 hermes-skills，cards 根照旧补上。
# 不能 `from arsenal_build import resolve_roots`：那边是脚本，import 会当场重建整库。
KB = os.path.abspath(os.environ.get("ARSENAL_KB") or os.path.dirname(ARS))


def resolve_roots():
    env = os.environ.get("ARSENAL_ROOTS")
    if env:
        return [os.path.abspath(p.strip()) for p in env.split(";") if p.strip()]
    base = [os.path.join(KB, "hermes-skills"), os.path.join(KB, "cards")]
    legacy = os.environ.get("ARSENAL_SKILLS")
    if legacy:
        base[0] = os.path.abspath(legacy)
    return base


ROOTS = resolve_roots()
SK = ROOTS[0] if ROOTS else os.path.dirname(ARS)  # 老变量：ROUTE_EVAL 默认路径仍按技能根推
STUB_RE = re.compile(r"^superseded_by:[ \t]*(\S*)", re.M)
MATERIAL_RE = re.compile(r"^layer:[ \t]*material[ \t]*$", re.M)
EVAL = os.path.join(ARS, "eval_baseline.json")
GATE_JSON = os.path.join(ARS, "gate_last.json")
STATE = os.path.join(ARS, "gate_state.json")
ROUTE_EVAL = os.environ.get(
    "ARSENAL_ROUTE_EVAL",
    os.path.join(SK, "software-development/skill-library-invocation-audit/scripts/route_eval.py"),
)
if not os.path.exists(ROUTE_EVAL) and os.path.exists(os.path.join(ARS, "route_eval.py")):
    ROUTE_EVAL = os.path.join(ARS, "route_eval.py")  # 仓库自带副本，技能卡没同步过来时兜底
QUIET = "--quiet" in sys.argv

probs, warns, facts = [], [], []
sys.path.insert(0, ARS)
import skill_find as SF  # noqa: E402

db = sqlite3.connect(DB)
db.row_factory = sqlite3.Row


def card_name(path):
    try:
        head = open(path, encoding="utf-8", errors="replace").read(1200)
    except OSError:
        return os.path.basename(os.path.dirname(path))
    if head[:1] == "\ufeff":  # 148 张 SKILL.md 带 BOM；不剥掉首行就不是 '-'，frontmatter 整块失效
        head = head[1:]
    m = re.search(r"^name:\s*['\"]?([\w.\-]+)", head, re.M)
    return m.group(1) if m else os.path.basename(os.path.dirname(path))


def stub_target(path):
    """stub 卡的 superseded_by 目标；空串=不是 stub。目标可能写成 `cards/inject/sqli` 这种路径。"""
    try:
        head = open(path, encoding="utf-8", errors="replace").read(4000)
    except OSError:
        return ""
    m = STUB_RE.search("\n".join(head.splitlines()[:8]))
    return m.group(1).strip().strip("\"'") if m else ""


def is_stub(path):
    """stub = frontmatter 前 8 行出现 ^superseded_by: 的指针卡；构建时整根跳过、不进索引。"""
    return bool(stub_target(path))


def is_material(path):
    """material 层（非渗透通用卡）：与 arsenal_build.py 同口径不进索引。

    磁盘扫描也必须跳过它，否则会报「磁盘有、索引无 76 张」——那是策略性剔除，
    不是丢卡。不新增/不放宽任何阈值，只把扫描口径对齐构建口径。
    """
    try:
        head = open(path, encoding="utf-8", errors="replace").read(4000)
    except OSError:
        return False
    return bool(MATERIAL_RE.search("\n".join(head.splitlines()[:12])))


def body_len(path):
    """与构建 _body_len 同口径：frontmatter 之后的正文 + references/*.md。
    同名去重靠它比长短，口径不一致就会算出跟索引不一样的保留者，凭空报 mismatch。"""
    try:
        text = open(path, encoding="utf-8", errors="replace").read()
    except OSError:
        return 0
    if text[:1] == "\ufeff":
        text = text[1:]
    end = text.find("\n---", 3)
    body = text[end + 4:] if (text.startswith("---") and end >= 0) else text
    refs = []
    rd = os.path.join(os.path.dirname(path), "references")
    if os.path.isdir(rd):
        for rp in sorted(glob.glob(os.path.join(rd, "*.md"))):
            try:
                refs.append(open(rp, encoding="utf-8", errors="replace").read())
            except OSError:
                pass
    return len(body + "\n\n" + "\n\n".join(refs))


def norm(p):
    return os.path.normcase(os.path.abspath(p)) if p else ""


def disp(p):
    try:
        return os.path.relpath(p, KB).replace("\\", "/")
    except ValueError:
        return p


# ---------- 1. 结构完整性（双根口径，与 arsenal_build.py 对齐）----------
# 只认真正的文件：仓里曾混进一个名为 SKILL.md 的符号链接（指向案卷机私有目录），
# glob 会把目录/悬空链接也算成一张卡，凭空造出「磁盘有、索引无」。
# 扫描规则逐条照抄构建：跳过 references/ 与 .curator_backups/ 下的 SKILL.md → 剔除 stub →
# 按 name 去重（正文更长者胜、等长则 cards 根胜）。落选者构建写进 alt_path，所以它也算
# 「索引里有」；只有整条路径在磁盘上不存在了才算 dangling。
stubs_skipped = 0
material_skipped = 0
stub_map = {}       # stub 卡名 -> superseded_by 目标名（基线里的旧卡名顺着它落到现役卡）
paths, role_of = [], {}

# 点目录（.archive 等）glob 的 `**` 进不去：门禁的「磁盘口径」会漏掉这些卡，
# 反而把索引里正常的 .archive 卡误判成「索引有、磁盘无」的 dangling。
# 与 arsenal_build.iter_skill_md 口径一致：点目录照进，跳过元数据/工具点目录。
DOT_SKIP_RE = re.compile(r"^\.(git|curator_backups|hub)$|^\.curator_ledger")
# 与 arsenal_build.py 同口径：归档区 .archive 默认排除（归档卡 aliases 会顶掉现役卡排位），
# ARSENAL_INCLUDE_ARCHIVE=1 时恢复纳入。两处必须同时改，否则门禁把 .archive 卡算成
# 「磁盘有、索引无」→ 结构完整性 FAIL（这正是 5.4 节记的那个坑的反向版本）。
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
        probs.append(f"卡根不存在：{R}（ARSENAL_ROOTS / ARSENAL_SKILLS 配错，索引建得再对也调不到）")
        continue
    role = "cards" if os.path.basename(R.rstrip("/\\")).lower() == "cards" else "skills"
    n_this = 0
    for p in iter_skill_md(R):
        parts = os.path.relpath(p, R).split(os.sep)
        if "references" in parts or ".curator_backups" in parts:
            continue
        tgt = stub_target(p)
        if tgt:
            stubs_skipped += 1
            stub_map[card_name(p)] = tgt.replace("\\", "/").rstrip("/").split("/")[-1] or tgt
            continue
        if is_material(p):
            material_skipped += 1
            continue
        paths.append(p)
        role_of[norm(p)] = role
        n_this += 1
    facts.append(f"卡根 {os.path.basename(R)}：{role} {n_this} 张")


def rank_of(q):
    return (-body_len(q), 0 if role_of.get(norm(q)) == "cards" else 1)


disk = {}           # name -> 去重后的保留路径（= 构建应该写进 skills.path 的那份）
alt_paths = set()   # 同名撞名里被「正文更短」淘汰掉的路径（构建写进 alt_path）
for p in paths:
    n = card_name(p)
    if n not in disk:
        disk[n] = p
        continue
    if rank_of(p) < rank_of(disk[n]):
        alt_paths.add(norm(disk[n]))
        disk[n] = p
    else:
        alt_paths.add(norm(p))
disk_all = {norm(p) for p in paths}
disk_win = {norm(p) for p in disk.values()}
try:
    rows = [dict(r) for r in db.execute(
        "select name,status,description,tags,path,body_path,catalog,legacy,headings,alt_path from skills")]
except sqlite3.OperationalError as e:
    probs.append(f"skills 表取不到 path/alt_path（{e}）：索引还是旧的单根结构，重跑 arsenal_build.py")
    rows = [dict(r) for r in db.execute(
        "select name,status,description,tags,body_path,catalog,legacy,headings from skills")]
dbn = {r["name"] for r in rows}
index_paths = {norm(r["path"]) for r in rows if r.get("path")}
index_paths |= {norm(r["alt_path"]) for r in rows if r.get("alt_path")}
facts.append(f"索引 {len(dbn)} 卡 / 磁盘 {len(disk)} 张 SKILL.md（{len(ROOTS)} 根，"
             f"剔 stub {stubs_skipped}、material {material_skipped}、同名去重落选 {len(alt_paths)}）")
if disk_win - index_paths:
    miss = [disp(p) for p in sorted(disk_win - index_paths)]
    probs.append(f"磁盘有、索引无 {len(miss)} 张（重建没把新卡吸进索引）：{miss[:6]}")
if index_paths - disk_all:
    dang = [disp(p) for p in sorted(index_paths - disk_all)]
    probs.append(f"索引有、磁盘无 {len(dang)} 张（dangling：卡已移走/变成 stub，索引没跟着重建）：{dang[:6]}")

missing_body = [r["name"] for r in rows if not (r["body_path"] and os.path.exists(r["body_path"]))]
if missing_body:
    probs.append(f"body_path 不存在 {len(missing_body)} 张：{missing_body[:6]}")
missing_legacy = [r["name"] for r in rows
                  if r["status"] == "disabled" and r["legacy"] and not os.path.exists(r["legacy"])]
# 注：disabled 但从来没有 legacy（原地停用的 bundled 卡）不算丢失，
# 这类卡 body_path 回落为自己的 SKILL.md，检索照常。只有“有指针却读不到”才是真丢。
if missing_legacy:
    probs.append(f"归档卡 legacy 丢失 {len(missing_legacy)} 张：{missing_legacy[:6]}")

# YAML frontmatter 可解析性：一次 patch 把 description 切成两半，索引照样建、检索照样跑，
# 只有 frontmatter 解析器能当场抓到（本闸就是被这个坑逼出来的）。
try:
    import yaml
    bad_yaml = []
    for n, p in disk.items():
        try:
            txt = open(p, encoding="utf-8", errors="ignore").read(20000)
            m = re.match(r"^---\s*\r?\n(.*?)\r?\n---", txt, re.S)
            if not m:
                bad_yaml.append(f"{n}:无 frontmatter")
                continue
            fm = yaml.safe_load(m.group(1)) or {}
            if not isinstance(fm, dict):
                bad_yaml.append(f"{n}:frontmatter 不是 mapping")
            elif not fm.get("description"):
                bad_yaml.append(f"{n}:缺 description")
        except Exception as e:
            bad_yaml.append(f"{n}:{type(e).__name__}")
    if bad_yaml:
        probs.append(f"YAML 损坏 {len(bad_yaml)} 张：{bad_yaml[:8]}")
    else:
        facts.append(f"YAML frontmatter 全部可解析（{len(disk)} 张）")
except ImportError:
    warns.append("PyYAML 缺失，跳过 frontmatter 校验")

# ---------- 2. 路由回归 ----------
# 基线（selftest 30 例 / 3 phase 16 条 / core96）都是按「全量库」写的。
# 在精简库、新克隆机上，期望卡压根不在本机磁盘上——那是「缺卡」，不是「检索退化」。
# 所以每条基线先判适用性：expect 的卡名在磁盘上才计分，不在就显式跳过并记账。
# 这样 portable 机器既不会被假红挡住，也不可能假装满分（不适用项会写进 facts/告警）。
SKIP = {"selftest": [], "phase": 0, "core": 0, "total": 0}


def resolve_expect(ex):
    """stub 不入索引以后，基线里指向旧卡名的 expect 必须顺着 superseded_by 落到现役卡，
    否则门禁会把「已合并」报成「路由退化」（实测 heapdump/oauth/idor/waf 四条全是这种假红）。
    目标可能写成 `cards/inject/sqli` 这种路径，扫描时已归一成卡名；链式跟，最多 6 跳。"""
    out = []
    for n in ex:
        cur, hops = n, 0
        while cur in stub_map and hops < 6:
            cur = stub_map[cur]
            hops += 1
        if cur not in out:
            out.append(cur)
    return out


def _partition(items):
    keep, skip = [], []
    for it in items:
        ex = sorted(set(list(it.get("expect") or []) + resolve_expect(it.get("expect") or [])))
        (keep if any(e in dbn for e in ex) else skip).append(dict(it, expect=ex))
    return keep, skip


def _hard_enough(n, total, floor=0.8):
    """样本不足时把基线降为「仅记录」：拿 7 条基线套 95% 阈值是统计学表演，
    只会制造「缺卡」假红。全量库上 n/total=100%，行为与旧门禁完全一致。"""
    return total > 0 and n >= total * floor


def _verdict(msg, hard=True):
    """硬判 / 只记录。样本不足（缺卡）本来就不判死；portable 层级同理——基线是在案卷机
    全量库上标定的，本机一旦缺卡，IDF/词表分布就不同，硬判只会制造假红（词召回那段
    已经因为同一个原因改成只记录）。full 层级（一条基线都不缺）行为与旧门禁完全一致。"""
    if not hard:
        warns.append("（参考，样本不足不判死）" + msg)
    elif SKIP.get("total", 0):
        warns.append("（参考，portable 缺 %d 条基线，只记录不判死）%s" % (SKIP["total"], msg))
    else:
        probs.append(msg)


st = subprocess.run([sys.executable, os.path.join(ARS, "selftest.py"), "--json"],
                    capture_output=True, text=True, timeout=180,
                    env={**os.environ, "SKILL_FIND_NOLOG": "1"})
st_hit = st_total = None
try:
    sj = json.loads((st.stdout or "").strip().splitlines()[-1])
    st_hit, st_total, st_cases = sj["hit"], sj["total"], sj.get("cases", [])
except Exception:
    st_cases = None
if st_cases is None:  # 旧版 selftest 没有 --json：退回整串判定（缺卡机器上会红，属已知）
    last = (st.stdout or "").strip().splitlines()[-1] if st.stdout else ""
    facts.append(f"selftest {last or 'no output'}")
    if "30/30" not in last:
        probs.append(f"selftest 未满分：{last or st.stderr.strip()[:200]}")
else:
    # 适用性只看卡名：卡名里没有这个词，说明本机压根没这套打法。
    # 用描述/tags 判会被「别的卡顺嘴提一句」骗到（实测小库里 25/30 假适用），name 判法在全量库仍是 30/30。
    names_blob = " ".join((r["name"] or "") for r in rows).lower()
    applicable, skipped_cases = [], []
    for c in st_cases:
        ex = [k.lower() for k in (c.get("expected") or [])]
        (applicable if any(k in names_blob for k in ex) else skipped_cases).append(c)
    real_miss = [c for c in applicable if not c.get("ok")]
    hard = _hard_enough(len(applicable), len(st_cases))
    app_hit = sum(1 for c in applicable if c.get("ok"))
    SKIP["selftest"] = [c["q"] for c in skipped_cases]
    SKIP["total"] += len(skipped_cases)
    facts.append(f"selftest {st_hit}/{st_total}"
                 + (f"（缺卡不适用 {len(skipped_cases)} 条，实考 {len(applicable)} 命中 {app_hit}"
                    f"{'，硬判' if hard else '，样本不足仅记录'}）" if skipped_cases else ""))
    if real_miss:
        msg = (f"selftest 有卡却调不到 {len(real_miss)} 条："
               f"{[(c['q'], c.get('names', [])[:3]) for c in real_miss][:4]}")
        (probs if hard else warns).append(msg if hard else "（参考，样本不足不判死）" + msg)

eval_rows = {}
BASE_ITEMS = json.load(open(EVAL, encoding="utf-8")) if os.path.exists(EVAL) else []
for phase in ("recon", "auth", "injection"):
    keep, skip = _partition(BASE_ITEMS)
    SKIP["phase"] += len(skip)
    SKIP["total"] += len(skip)
    if not keep:
        eval_rows[phase] = f"phase={phase}  0/{len(BASE_ITEMS)} 项适用（缺卡，跳过）"
        facts.append(f"{phase} 基线 {len(skip)}/{len(BASE_ITEMS)} 条不适用（期望卡不在本机）→ 跳过")
        continue
    tmp = os.path.join(ARS, f".gate_eval_{phase}.json")
    json.dump(keep, open(tmp, "w", encoding="utf-8"), ensure_ascii=False)
    r = subprocess.run([sys.executable, ROUTE_EVAL, tmp, os.path.join(ARS, "skill_find.py"),
                        "--phase", phase],
                       capture_output=True, text=True, timeout=300,
                       env={**os.environ, "SKILL_FIND_NOLOG": "1"})
    metrics = ([l for l in (r.stdout or "").strip().splitlines() if l.startswith("phase=")] or ["(无输出)"])[-1]
    eval_rows[phase] = metrics
    m = re.search(r"TOP1 (\d+)/(\d+)\s+TOP3 (\d+)/(\d+)\s+MISS (\d+)/(\d+)", metrics)
    if not m:
        probs.append(f"{phase} 评测无有效输出：{(r.stderr or '')[:160]}")
        continue
    t1, n1, t3, n3 = (int(m.group(i)) for i in (1, 2, 3, 4))
    hard = _hard_enough(n3, len(BASE_ITEMS))
    if skip:
        facts.append(f"{phase} 基线 {len(skip)}/{len(BASE_ITEMS)} 条不适用（期望卡不在本机），"
                     f"实考 {len(keep)} 条{'，硬判' if hard else '，样本不足仅记录'}")
    if t3 < n3:
        msg = f"{phase} TOP3 {t3}/{n3} 未满分（卡在本机却掉出前三，路由退化）"
        _verdict(msg, hard)
    if t1 < n3 - 1:
        msg = f"{phase} TOP1 {t1}/{n1} 低于 {n3-1}/{n3}（同族互抢过多）"
        _verdict(msg, hard)

# 96 条全 phase 覆盖集（neutral，不带阶段先验）：扩了基线 5 倍，专查“换了说法就调不到”。
CORE = os.path.join(ARS, "eval_core.json")
core_metrics = ""
if os.path.exists(CORE):
    core_items = json.load(open(CORE, encoding="utf-8"))
    keep, skip = _partition(core_items)
    SKIP["core"] += len(skip)
    SKIP["total"] += len(skip)
    if not keep:
        facts.append(f"core{len(core_items)} 基线 {len(skip)}/{len(core_items)} 条不适用（期望卡不在本机）→ 跳过")
    else:
        tmp = os.path.join(ARS, ".gate_eval_core.json")
        json.dump(keep, open(tmp, "w", encoding="utf-8"), ensure_ascii=False)
        r = subprocess.run([sys.executable, ROUTE_EVAL, tmp, os.path.join(ARS, "skill_find.py"),
                            "--phase", "none"],
                           capture_output=True, text=True, timeout=420,
                           env={**os.environ, "SKILL_FIND_NOLOG": "1"})
        core_metrics = ([l for l in (r.stdout or "").strip().splitlines() if l.startswith("phase=")] or [""])[-1]
        m = re.search(r"TOP3 (\d+)/(\d+)", core_metrics)
        if not m:
            probs.append(f"core 评测无有效输出：{(r.stderr or '')[:160]}")
        else:
            t3, n3 = int(m.group(1)), int(m.group(2))
            hard = _hard_enough(n3, len(core_items))
            facts.append(f"core{len(core_items)} 实考 {n3} 条 {core_metrics.replace('phase=none  ', '')}"
                         + (f"（{len(skip)} 条缺卡不适用{'，硬判' if hard else '，样本不足仅记录'}）" if skip else ""))
            if t3 < n3 * 0.95:
                msg = f"core TOP3 {t3}/{n3} 低于 95%（卡在本机却召不回，真实说法召回退化）"
                _verdict(msg, hard)
        # 只看 TOP3 不看 TOP1：泛卡/总路由卡排第一常常是正确的（captcha、container-security-testing）

# ---------- 3. 新卡吸收有效性（内容指纹比对） ----------
def sha(path):
    try:
        return hashlib.md5(open(path, "rb").read()).hexdigest()
    except OSError:
        return ""


cur = {n: sha(p) for n, p in disk.items()}
old = json.load(open(STATE)).get("cards", {}) if os.path.exists(STATE) else None
first_run = old is None

try:
    df = {t: d for t, d in db.execute("select term, df from term_df")}
except sqlite3.OperationalError:
    # term_df 由 arsenal_build.py 调 build_termdf.py 生成；缺表时别抛栈，按硬伤报
    df = {}
    probs.append("term_df 缺失（全文 DF 表没建）：重跑 arsenal_build.py；它必须能调到同目录 build_termdf.py")
STOP = set("""use when the and for with from that this are was you your our can will not
skill card trigger scenario 触发 场景 用于 使用 需要 目标 渗透 测试 打法 覆盖 包含 方法 步骤
实战 现场 描述 卡片 技能 时候 怎么 如何 什么 一张 全部 以及 包括 新增 更新 通用 常见""".split())


def toks(s):
    s = re.sub(r"[`*_\[\](){}<>|\\/\"'=:,;.!?~@#$%^&+]+", " ", s or "")
    return [t.strip().lower() for t in re.split(r"\s+", s)
            if t.strip() and t.strip().lower() not in STOP and len(t.strip()) >= 3
            and re.search(r"[a-z0-9\u4e00-\u9fff]", t)]


def qdf(t):
    if t in df:
        return df[t]
    if re.search(r"[\u4e00-\u9fff]", t) and len(t) >= 3:
        bg = [t[i:i + 2] for i in range(len(t) - 1)]
        vals = [df[b] for b in bg if b in df]
        if len(vals) == len(bg) and vals:
            return min(vals)
    return 10 ** 6


def fetch(q, top=10):
    sys.argv = ["skill_find.py", q, "--fast", "--top", str(top), "--json"]
    buf = io.StringIO()
    old = os.environ.get("SKILL_FIND_NOLOG")
    os.environ["SKILL_FIND_NOLOG"] = "1"  # 门禁自测不写真实检索日志
    try:
        with contextlib.redirect_stdout(buf):
            SF.main()
        return [h["name"] for h in json.loads(buf.getvalue())]
    except Exception:
        return []
    finally:
        if old is None:
            os.environ.pop("SKILL_FIND_NOLOG", None)
        else:
            os.environ["SKILL_FIND_NOLOG"] = old


by_name = {r["name"]: r for r in rows}

# ---------- 3.5 召回通道抽检（标题词 / 正文词）----------
# 打分只靠 name/desc/tags 时，词写在标题或正文里的卡等于不存在（实测 0/16、2/12）。
# 这里固定种子抽检，防止有人改打分把这俩通道改没了还自以为没退化。
import random as _random
_rng = _random.Random(20261022)


def _rare_from(text, r, cap=40):
    cands = [t for t in toks(text)
             if t.lower() not in (r["description"] or "").lower()
             and t.lower() not in (r["tags"] or "").lower()
             and qdf(t) <= cap and len(t) >= 3]
    return max(cands, key=len) if cands else ""


for label, field in (("标题", "headings"), ("正文", "body_path")):
    pool = [r for r in rows if r.get(field)]
    sample = _rng.sample(pool, min(8, len(pool)))
    tried = ok = 0
    misses = []
    for r in sample:
        if field == "headings":
            raw = r["headings"] or ""
        else:
            try:
                raw = open(r["body_path"], encoding="utf-8", errors="replace").read(200000)
            except OSError:
                continue
        term = _rare_from(raw, r)
        if not term:
            continue
        tried += 1
        names = fetch(term)
        if r["name"] in names:
            ok += 1
        else:
            misses.append(f"{r['name']}<= {term[:24]}")
    if tried >= 4:
        facts.append(f"{label}词召回 {ok}/{tried}")
        if ok < tried * 0.75:
            # 基线词取自全量库语料；精简库上 IDF/词表分布完全不同，硬判会制造假红
            # （2026-10-22 实测：全新机器只装 15 张伞形卡时正文词 3/8，但同一套代码在全量库 7/8）。
            if SKIP.get("total", 0) == 0:
                probs.append(f"{label}词召回率 {ok}/{tried} 低于 75%（{field} 没进粗排/召回通道坏了）：{misses[:4]}")
            else:
                warns.append(f"{label}词召回 {ok}/{tried} 低于 75%，但本机是 portable 库（缺 {SKIP['total']} 条基线），只记录不判死")
if first_run:
    fresh = []
    facts.append("首次运行：已建内容基线，新卡检测从下一次开始")
else:
    changed = [n for n in cur if n in old and old.get(n) != cur[n]]
    added = [n for n in cur if n not in old]
    fresh = [by_name[n] for n in (added + changed) if n in by_name][:40]
    facts.append(f"新增 {len(added)} / 改动 {len(changed)} 张" + (f"：{[r['name'] for r in fresh][:6]}" if fresh else ""))

for r in fresh:
    desc, tags = (r["description"] or "").strip(), (r["tags"] or "").strip()
    if len(desc) < 12:
        probs.append(f"新卡 {r['name']} description 过短（{len(desc)} 字符）→ 实战无词可命中")
        continue
    name_words = r["name"].replace("-", " ")
    cand = toks(desc) + toks(tags)
    rare = sorted(set(cand), key=lambda t: (qdf(t), -len(t)))[:2]
    tried = [" ".join([name_words] + rare)]
    names = fetch(tried[0])
    rank = names.index(r["name"]) + 1 if r["name"] in names else 0
    if not rank:
        tried.append(" ".join(toks(desc)[:6]))
        names = fetch(tried[-1])
        rank = names.index(r["name"]) + 1 if r["name"] in names else 0
    if not rank or rank > 10:
        probs.append(f"新卡 {r['name']} 调不到（试过 {' / '.join(tried)}）→ 吸收无效，补 description/tags")

# 描述断词告警（换行把英文单词切断，如 'vulnera bilities'）
broken = [r["name"] for r in rows
          if re.search(r"(vulnera | bilities|javascr | ript\b|passw ord|configur ation)", (r["description"] or ""), re.I)]
if broken:
    warns.append(f"描述疑似断词 {len(broken)} 张（不影响检索但要修）：{broken[:5]}")

if os.environ.get("GATE_FORCE_FAIL") == "1":
    probs.append("GATE_FORCE_FAIL=1 自检注入")

TIER = "full" if SKIP["total"] == 0 else "portable"
if TIER == "portable":
    warns.append(
        "门禁层级 portable：本机库缺卡，%d 条基线不适用（selftest %d / 3phase %d / core %d）；"
        "只代表「本机有的卡调得到」，不等于全量库基线，别把 portable 当 full 交付"
        % (SKIP["total"], len(SKIP["selftest"]), SKIP["phase"], SKIP["core"]))
LIB_BASELINE = 2146  # 案卷机全量库卡数；仅用于提醒，不作为失败条件
if len(disk) < LIB_BASELINE * 0.5:
    warns.append(f"本机磁盘 {len(disk)} 张 << 全量库 {LIB_BASELINE} 张：路由基线不可比，"
                 f"需要 full 基线请从案卷机搬库（scripts/export-arsenal-library.sh）")

json.dump({"ts": time.strftime("%Y-%m-%d %H:%M:%S"), "total": len(dbn), "disk": len(disk),
           "tier": TIER, "skipped": SKIP["total"],
           "skipped_detail": {"selftest": SKIP["selftest"], "phase": SKIP["phase"], "core": SKIP["core"]},
           "fresh": [r["name"] for r in fresh], "eval": eval_rows, "problems": probs,
           "warnings": warns, "facts": facts, "ok": not probs},
          open(GATE_JSON, "w"), ensure_ascii=False, indent=1)
json.dump({"ts": time.strftime("%Y-%m-%d %H:%M:%S"), "cards": cur},
          open(STATE, "w"), ensure_ascii=False)
for _t in (".gate_eval_recon.json", ".gate_eval_auth.json",
           ".gate_eval_injection.json", ".gate_eval_core.json"):
    try:
        os.remove(os.path.join(ARS, _t))
    except OSError:
        pass

if probs:
    print("GATE FAIL · 索引重建后体检不合格（tier=%s）" % TIER)
    for f in facts:
        print(f"  · {f}")
    for p in probs:
        print(f"  ✗ {p}")
    for w in warns:
        print(f"  ! {w}")
    sys.exit(1)
print("GATE OK（%s%s）· " % (TIER, "，%d 条基线不适用" % SKIP["total"] if TIER == "portable" else "")
      + " | ".join(facts))
# 通过时也把告警打出来：portable 层级下评测差值只记录不判死，如果不显式打一行，
# 绿了就等于把「召回在掉」这件事藏起来了（数字仍全在 facts 与 gate_last.json 里）。
if not QUIET:
    for w in warns:
        print(f"  ! {w}")
sys.exit(0)

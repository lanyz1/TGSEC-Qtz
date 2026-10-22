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
SK = os.environ.get("ARSENAL_SKILLS", "/root/.hermes/skills")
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
    m = re.search(r"^name:\s*['\"]?([\w.\-]+)", head, re.M)
    return m.group(1) if m else os.path.basename(os.path.dirname(path))


# ---------- 1. 结构完整性 ----------
paths = glob.glob(os.path.join(SK, "**", "SKILL.md"), recursive=True)
disk = {card_name(p): p for p in paths}
rows = [dict(r) for r in db.execute(
    "select name,status,description,tags,body_path,catalog,legacy,headings from skills")]
dbn = {r["name"] for r in rows}
facts.append(f"索引 {len(dbn)} 卡 / 磁盘 {len(disk)} 张 SKILL.md（递归）")
if dbn - set(disk):
    probs.append(f"索引有、磁盘无 {len(dbn - set(disk))} 张：{sorted(dbn - set(disk))[:6]}")
if set(disk) - dbn:
    probs.append(f"磁盘有、索引无 {len(set(disk) - dbn)} 张：{sorted(set(disk) - dbn)[:6]}")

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
st = subprocess.run([sys.executable, os.path.join(ARS, "selftest.py")],
                    capture_output=True, text=True, timeout=120,
                    env={**os.environ, "SKILL_FIND_NOLOG": "1"})
last = (st.stdout or "").strip().splitlines()[-1] if st.stdout else ""
facts.append(f"selftest {last or 'no output'}")
if "30/30" not in last:
    probs.append(f"selftest 未满分：{last or st.stderr.strip()[:200]}")

eval_rows = {}
for phase in ("recon", "auth", "injection"):
    r = subprocess.run([sys.executable, ROUTE_EVAL, EVAL, "--phase", phase],
                       capture_output=True, text=True, timeout=300,
                       env={**os.environ, "SKILL_FIND_NOLOG": "1"})
    metrics = ([l for l in (r.stdout or "").strip().splitlines() if l.startswith("phase=")] or ["(无输出)"])[-1]
    eval_rows[phase] = metrics
    m = re.search(r"TOP1 (\d+)/(\d+)\s+TOP3 (\d+)/(\d+)\s+MISS (\d+)/(\d+)", metrics)
    if not m:
        probs.append(f"{phase} 评测无有效输出：{(r.stderr or '')[:160]}")
        continue
    t1, n1, t3, n3 = (int(m.group(i)) for i in (1, 2, 3, 4))
    if t3 < n3:
        probs.append(f"{phase} TOP3 {t3}/{n3} 未满分（有卡掉出前三，路由退化）")
    if t1 < n3 - 1:
        probs.append(f"{phase} TOP1 {t1}/{n1} 低于 {n3-1}/{n3}（同族互抢过多）")

# 84 条全 phase 覆盖集（neutral，不带阶段先验）：扩了基线 5 倍，专查“换了说法就调不到”。
CORE = os.path.join(ARS, "eval_core.json")
core_metrics = ""
if os.path.exists(CORE):
    r = subprocess.run([sys.executable, ROUTE_EVAL, CORE, "--phase", "none"],
                       capture_output=True, text=True, timeout=420,
                       env={**os.environ, "SKILL_FIND_NOLOG": "1"})
    core_metrics = ([l for l in (r.stdout or "").strip().splitlines() if l.startswith("phase=")] or [""])[-1]
    m = re.search(r"TOP3 (\d+)/(\d+)", core_metrics)
    if not m:
        probs.append(f"core 评测无有效输出：{(r.stderr or '')[:160]}")
    else:
        t3, n3 = int(m.group(1)), int(m.group(2))
        facts.append(f"core{len(json.load(open(CORE)))} {core_metrics.replace('phase=none  ', '')}")
        if t3 < n3 * 0.95:
            probs.append(f"core TOP3 {t3}/{n3} 低于 95%（真实说法召回退化）")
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
            probs.append(f"{label}词召回率 {ok}/{tried} 低于 75%（{field} 没进粗排/召回通道坏了）：{misses[:4]}")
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

json.dump({"ts": time.strftime("%Y-%m-%d %H:%M:%S"), "total": len(dbn), "disk": len(disk),
           "fresh": [r["name"] for r in fresh], "eval": eval_rows, "problems": probs,
           "warnings": warns, "facts": facts, "ok": not probs},
          open(GATE_JSON, "w"), ensure_ascii=False, indent=1)
json.dump({"ts": time.strftime("%Y-%m-%d %H:%M:%S"), "cards": cur},
          open(STATE, "w"), ensure_ascii=False)

if probs:
    print("GATE FAIL · 索引重建后体检不合格")
    for f in facts:
        print(f"  · {f}")
    for p in probs:
        print(f"  ✗ {p}")
    for w in warns:
        print(f"  ! {w}")
    sys.exit(1)
print("GATE OK · " + " | ".join(facts) + " | 三 phase TOP3 满分")
sys.exit(0)

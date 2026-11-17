"""auto-skill-recall — 每条用户消息进模型前自动检索本地技能卡库。

pre_llm_call 钩子：拿本轮 user_message 去跑 arsenal/skill_find.py，
命中的卡名 + load 行以 <skill-recall> 块注入到本轮 user 消息的 API 副本里
（只影响发出去的请求，不改会话存储）。同一句话只注入一次，避免多轮重复刷屏。

失败一律静默：检索超时/异常 → 不注入，不阻塞对话。
"""
from __future__ import annotations

import json
import os
import re
import sqlite3
import subprocess
import sys
import threading
import time

FINDER = "/root/.hermes/arsenal/skill_find.py"
DB_PATH = "/root/.hermes/arsenal/arsenal.db"
PYTHON = "/usr/bin/python3"
MIN_QUERY_LEN = 3
TOP_N = 5
MIN_SCORE = 350.0
TIMEOUT = 8
CACHE_MAX = 128
AUTO_BODY_SCORE = 700.0   # top1 分数过线 → 正文直接进上下文
BODY_MAX = 6000           # 单卡正文注入上限（字符）
BODY_COOLDOWN = 1800      # 同一张卡 30 分钟内只自动灌一次

# 纯续跑/应答词，不触发检索
SKIP_EXACT = {
    "继续", "继续啊", "接着", "接着干", "？", "?", "??", "？？", "1", "好的", "嗯", "收到",
}

_cache: dict[str, int] = {}
_lock = threading.Lock()

# 现场口语里的填充词：不删会把检索带偏（实测「这个 App 登录接口有验证码 想批量跑一下」
# 命中 tg-miniapp-wallet-pentest，删词后才是 captcha-ocr）
_FILLERS = (
    "这个", "那个", "一下", "帮我", "帮忙", "看看", "能不能", "可不可以", "是不是",
    "怎么", "什么", "我们", "你们", "他们", "就是", "然后", "现在", "还是", "已经",
)
_PARTICLES = "的了吗呢啊吧呀嘛哦"
_PUNCT = "，。？！、；：“”‘’（）《》【】,.?!;:\"'()[]{}<>~`@#$%^&*+=|\\/"


def _normalize(q: str) -> str:
    s = q.strip()
    # 剥 URL：否则 https:// 里的 http 会把召回全带偏到 HTTP 协议族（实测踩过）
    s = re.sub(r"https?://[^\s，。、；）)]+", " ", s)
    for f in _FILLERS:
        s = s.replace(f, " ")
    for p in _PUNCT:
        s = s.replace(p, " ")
    s = "".join(ch for ch in s if ch not in _PARTICLES)
    s = " ".join(s.split())
    if len(s) < 4:
        return q.strip()
    return s[:120]


def _expand(q: str) -> str:
    """原词（ASCII 产品名/域名/CVE 保持完整）+ 中文二元组。

    只喂整句时，中文长串（「登录接口有验证码」）在词表里没有对应词条，检索会跑偏；
    二元组是 arsenal 词表的原生粒度（term_df = ASCII 词 + 中文二元组）。
    """
    base = _normalize(q)
    terms = [w for w in base.split() if w]
    for run in re.findall(r"[\u4e00-\u9fff]+", base):
        if len(run) == 1:
            terms.append(run)
        for i in range(len(run) - 1):
            terms.append(run[i : i + 2])
    seen, out = set(), []
    for t in terms:
        if t not in seen:
            seen.add(t)
            out.append(t)
    return " ".join(out)[:600]




ROUTER = "/root/.hermes/arsenal/route.py"


def _route(q: str) -> dict:
    """规则路由（抄 reverse-skill 的 master-route）：命中就是确定性的族，不用 FTS 猜。"""
    try:
        r = subprocess.run(
            [PYTHON, ROUTER, "--hint", q, "--json"],
            capture_output=True, text=True, timeout=4,
        )
        if not (r.stdout or "").strip():
            return {}
        d = json.loads(r.stdout)
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def _render_route(d: dict) -> str:
    cards = d.get("cards") or []
    lines = [
        f'<skill-route source="arsenal" primary="{d.get("primary")}" label="{d.get("label")}" '
        f'score="{d.get("score")}" confidence="{d.get("confidence")}">',
        f"规则路由命中：**{d.get('label')}**（{d.get('primary')}，score={d.get('score')}）"
        f"｜依据：{', '.join(d.get('matches') or [])}",
        "强制动作：先按序 skill_view 读下面这些卡，再动手（不要凭记忆重写）：",
    ]
    lines += [f"  {i}. skill_view(name='{c}')" for i, c in enumerate(cards, 1)]
    sec = d.get("secondary") or []
    if sec:
        lines.append("次要路由（若 PRIMARY 不符现场，改走这里）：")
        for s in sec:
            lines.append(f"  - {s.get('label')}({s.get('id')}, score={s.get('score')}) → {', '.join(s.get('cards') or [])}")
    lines.append("</skill-route>")
    return "\n".join(lines)


def _search(query: str) -> list[dict]:
    try:
        r = subprocess.run(
            [PYTHON, FINDER, query, "--fast", "--top", str(TOP_N), "--json"],
            capture_output=True,
            text=True,
            timeout=TIMEOUT,
        )
    except Exception:
        return []
    if r.returncode != 0 or not (r.stdout or "").strip():
        return []
    try:
        data = json.loads(r.stdout)
    except Exception:
        return []
    return data if isinstance(data, list) else []


def _render(hits: list[dict]) -> str:
    lines = []
    for i, h in enumerate(hits, 1):
        desc = (h.get("description") or "").replace("\n", " ").strip()
        if len(desc) > 110:
            desc = desc[:107] + "..."
        tag = h.get("status") or ""
        lines.append(f"{i}. [{tag}] {h['name']}  score={h.get('score')}  {desc}")
        lines.append(f"   {h['load']}")
    return "\n".join(lines)


_body_seen: dict[str, float] = {}
_phase_seen: dict[str, float] = {}

# 阶段全量清单：把该阶段所有启用卡摊开（不是 top-N），避免"只看见前几张"
_PHASE_TTL = 1800
try:
    sys.path.insert(0, "/root/.hermes/arsenal")
    import phase_cards as _PC
except Exception:
    _PC = None


def _phase_block(q: str) -> str:
    if _PC is None:
        return ""
    try:
        ph = _PC.detect(q)
    except Exception:
        return ""
    if not ph:
        return ""
    now = time.time()
    with _lock:
        if now - _phase_seen.get(ph, 0) < _PHASE_TTL:
            return ""
        _phase_seen[ph] = now
    try:
        rows = _PC.cards(ph, top=0, enabled_only=True)
    except Exception:
        return ""
    if not rows:
        return ""
    names = [r[1] for r in rows[:60]]
    more = "" if len(rows) <= 60 else f"（共 {len(rows)} 张，此处列前 60）"
    return (
        f"\n===== 本阶段全量卡表：{ph}  {len(rows)} 张启用卡{more} =====\n"
        + ", ".join(names)
        + f"\n逐张展开：python3 /root/.hermes/arsenal/phase_cards.py {ph} --enabled-only\n"
    )


def _read_body(h: dict) -> str:
    """直读命中卡的 SKILL.md 正文（去掉 YAML frontmatter），供自动注入。"""
    path = h.get("body_path") or ""
    if not path or not os.path.isfile(path):
        return ""
    try:
        txt = open(path, encoding="utf-8", errors="replace").read()
    except Exception:
        return ""
    if txt.startswith("---"):
        i = txt.find("\n---", 3)
        if i > 0:
            txt = txt[i + 4 :]
    txt = txt.strip()
    if len(txt) > BODY_MAX:
        txt = txt[:BODY_MAX] + "\n…（正文超长，已截断；完整版用 skill_view 读）"
    return txt


def _body_fresh(name: str) -> bool:
    now = time.time()
    with _lock:
        last = _body_seen.get(name, 0)
        if now - last < BODY_COOLDOWN:
            return False
        _body_seen[name] = now
        if len(_body_seen) > 64:
            for k, v in list(_body_seen.items()):
                if now - v > BODY_COOLDOWN:
                    _body_seen.pop(k, None)
    return True


def _name_hits(q: str, have: set) -> list[dict]:
    """名字直配兜底：卡片名本身就是最强信号（hunt-idor / web-sec / pbootcms-*），
    这类卡描述写得泛，纯词频检索会漏。ASCII token 长度>=4 且出现在卡名里就捞。"""
    toks = [t.lower() for t in re.split(r"[^A-Za-z0-9_\-]+", q) if len(t) >= 4]
    if not toks:
        return []
    try:
        db = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True, timeout=2)
        rows = db.execute(
            "SELECT name,status,description,body_path,catalog FROM skills"
        ).fetchall()
        db.close()
    except Exception:
        return []
    out = []
    for name, status, desc, body_path, catalog in rows:
        if name in have:
            continue
        n = (name or "").lower()
        if any(t in n for t in toks):
            out.append({
                "name": name, "status": status, "description": desc or "",
                "body_path": body_path or "", "catalog": catalog or "",
                "score": "name", "load": f"skill_view(name='{name}')",
            })
    out.sort(key=lambda x: 0 if x["status"] == "enabled" else 1)
    return out[:2]


def on_pre_llm_call(*, user_message: str = "", **kwargs):
    q = (user_message or "").strip()
    if len(q) < MIN_QUERY_LEN:
        return None
    if q in SKIP_EXACT:
        return None
    if "<skill-recall" in q or "<skill-route" in q:
        return None

    key = q[:300]
    with _lock:
        if key in _cache:
            return None

    # ── 1) 规则路由（确定性族映射，抄 reverse-skill 的 master-route）──
    rd = _route(key)
    rs = float(rd.get("score") or 0) if rd.get("primary") else 0.0

    # 短句（现场常用：「域内横向」「上宝塔」「提现改0」）只认规则族；族没命中就别拿 FTS 噪声刷屏
    if len(q) < 8 and rs < 1:
        with _lock:
            _mark(key)
        return None

    # ── 2) FTS 召回：与路由**并存**。路由给族边界（防跑偏），FTS 给具体卡（补细节）──
    hits = [h for h in _search(_expand(key)) if float(h.get("score") or 0) >= MIN_SCORE]
    hits = hits + _name_hits(key, {h["name"] for h in hits})
    if rs >= 1 and hits:
        fam = set(rd.get("cards") or [])
        hits = [h for h in hits if h["name"] in fam] + [h for h in hits if h["name"] not in fam]

    if rs < 1 and not hits:
        with _lock:
            _mark(key)
        return None

    with _lock:
        _mark(key)

    parts = []
    if rs >= 1:
        parts.append(_render_route(rd))
    if hits:
        parts.append(
            '<skill-recall source="arsenal">\n'
            "本地技能卡库自动召回（FTS 通道，补充具体卡）：\n"
            f"{_render(hits[:4])}\n"
            "规则：命中即先 skill_view 读卡再动手；卡里的命令/判据优先于临场发挥。"
            "归档卡 [D] 用 load 行里的 file_path 读 legacy 原文。\n"
            "</skill-recall>"
        )
    block = "\n".join(parts)
    top = hits[0] if hits else None
    body = ""
    if top and float(top.get("score") or 0) >= AUTO_BODY_SCORE and _body_fresh(str(top.get("name"))):
        body = _read_body(top)
    if body:
        block += (
            f"\n===== 自动加载正文：{top['name']}（score={top.get('score')}）=====\n"
            f"{body}\n===== 正文结束 =====\n"
        )
    block += _phase_block(key)
    return {"context": block}


def _mark(key: str) -> None:
    _cache[key] = 1
    while len(_cache) > CACHE_MAX:
        _cache.pop(next(iter(_cache)))


def register(ctx) -> None:
    ctx.register_hook("pre_llm_call", on_pre_llm_call)

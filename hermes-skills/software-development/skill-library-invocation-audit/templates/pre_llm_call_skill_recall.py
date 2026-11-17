"""auto-skill-recall v0.2 — 每条用户消息进模型前，自动检索本地技能卡库，
并把 top1 的 SKILL.md 正文直接灌进本轮上下文（v0.1 只给卡名）。

部署：~/.hermes/plugins/auto-skill-recall/{plugin.yaml,__init__.py}
启用：hermes config set plugins.enabled '["auto-skill-recall"]' → 重启网关（进程内不热加载）
验证：hermes plugins doctor auto-skill-recall
      invoke_hook("pre_llm_call", user_message="…")  # 返回 [{"context": ...}]

skill_find --json 每条字段：score/status/name/category/catalog/description/
load/hits/use_count/body_path/legacy —— body_path 就是可直接读的 SKILL.md 绝对路径。
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import threading
import time

FINDER = "/root/.hermes/arsenal/skill_find.py"
PYTHON = "/usr/bin/python3"
TOP = 3
MIN_SCORE = 350.0
TIMEOUT = 8
MAX_QUERY_CHARS = 600
MIN_MSG_LEN = 8
AUTO_BODY_SCORE = 700.0    # top1 分数过线 → 正文直接进上下文
BODY_MAX = 6000            # 单卡正文注入上限（字符）
BODY_COOLDOWN = 1800       # 同一张卡 30 分钟内只灌一次

_SKIP = {"继续", "接着", "？", "?", "1"}
_FILLERS = ("这个", "那个", "一下", "帮我", "帮忙", "看看", "能不能",
            "可不可以", "怎么样", "然后", "现在")
_PUNCT = "，。？！、；：\"\"''（）【】《》,.?!;:\"'()[]"
_PARTICLES = "的了吗呢啊吧呀哦嘛"

_cache: dict[str, int] = {}
_lock = threading.Lock()
_body_seen: dict[str, float] = {}


def _normalize(q: str) -> str:
    s = q
    for f in _FILLERS:
        s = s.replace(f, " ")
    for p in _PUNCT:
        s = s.replace(p, " ")
    s = "".join(ch for ch in s if ch not in _PARTICLES)
    s = " ".join(s.split())
    return s[:120] if len(s) >= 4 else q.strip()


def _expand(q: str) -> str:
    """原词 + 中文二元组。term 表粒度就是二元组，整句长串匹配不上。"""
    base = _normalize(q)
    terms = [w for w in base.split() if w]
    for run in re.findall(r"[\u4e00-\u9fff]+", base):
        if len(run) == 1:
            terms.append(run)
        for i in range(len(run) - 1):
            terms.append(run[i:i + 2])
    seen, out = set(), []
    for t in terms:
        if t not in seen:
            seen.add(t)
            out.append(t)
    return " ".join(out)[:MAX_QUERY_CHARS]


def _search(query: str):
    try:
        r = subprocess.run(
            [PYTHON, FINDER, query, "--fast", "--top", str(TOP), "--json"],
            capture_output=True, text=True, timeout=TIMEOUT)
        data = json.loads(r.stdout or "[]")
        return data if isinstance(data, list) else []
    except Exception:
        return []


def _read_body(h: dict) -> str:
    """直读命中卡正文，去掉 YAML frontmatter。读不到就返回空（只给卡名）。"""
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
            txt = txt[i + 4:]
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


def _block(hits) -> str:
    lines = []
    for i, h in enumerate(hits, 1):
        desc = (h.get("description") or "").strip().replace("\n", " ")[:110]
        kind = h.get("status") or "E"
        lines.append(f"{i}. [{kind}] {h['name']}  score={h.get('score')}  {desc}")
        load = h.get("load") or f"skill_view(name='{h['name']}')"
        lines.append(f"   {load}")
    return "\n".join(lines)


def _on_pre_llm_call(*, user_message: str = "", **kw):
    q = (user_message or "").strip()
    if len(q) < MIN_MSG_LEN or q in _SKIP or "<skill-recall" in q:
        return None
    key = q[:200]
    with _lock:
        if key in _cache:
            return None          # 同一句话只注入一次
        _cache[key] = 1
        if len(_cache) > 64:
            _cache.pop(next(iter(_cache)))
    hits = [h for h in _search(_expand(key))
            if float(h.get("score") or 0) >= MIN_SCORE]
    if not hits:
        return None
    ctx = ("<skill-recall source=\"arsenal\">\n"
           "本地技能卡库自动召回（按本条消息检索，非猜测）。下面这些卡与当前任务相关：\n"
           + _block(hits) + "\n"
           "规则：命中即先 skill_view 读卡再动手；卡里的命令/判据优先于临场发挥。\n")
    top = hits[0]
    if float(top.get("score") or 0) >= AUTO_BODY_SCORE and _body_fresh(str(top.get("name"))):
        body = _read_body(top)
        if body:
            ctx += (f"\n===== 自动加载正文：{top['name']}（score={top.get('score')}）=====\n"
                    f"{body}\n===== 正文结束 =====\n")
    return {"context": ctx + "</skill-recall>"}


def register(ctx):
    ctx.register_hook("pre_llm_call", _on_pre_llm_call)

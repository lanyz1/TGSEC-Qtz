#!/usr/bin/env python3
"""TGSEC 规则路由器（抄 zhaoxuya520/reverse-skill 的 master-route 模型）。

用法:
  python3 route.py --hint "用户原话"
  python3 route.py --hint "..." --json
  python3 route.py --check            # 校验 routing.json 里的卡名都真实存在

算法:
  1. 剥掉 URL（https://…），但把 URL 里的 repo/路径段作为 ASCII token 保留；
  2. 每条 route 的 keywords[{must, mustAll, exclude}] 命中计数，rule.weight 加权；
  3. 按 priority 数组顺序取最高分为 PRIMARY；同分靠前胜出；
  4. 全部 0 分 → fallback = skill_find.py（FTS），标 confidence=low。
退出码: 0 命中 / 3 未命中(fallback) / 2 配置错
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
CFG = os.path.join(BASE, "routing.json")
FINDER = os.path.join(BASE, "skill_find.py")
DB = os.path.join(BASE, "arsenal.db")
PY = "/usr/bin/python3"


def _load():
    with open(CFG, encoding="utf-8") as f:
        return json.load(f)


def _strip_urls(text: str):
    """剥 URL 但保留其路径 token（repo 名往往是最强信号）。"""
    extra = []
    for m in re.findall(r"https?://[^\s，。、；）)]+", text):
        path = re.sub(r"^https?://[^/]+", "", m)
        for seg in re.split(r"[/?#&=]+", path):
            if seg and len(seg) >= 3:
                extra.append(seg)
        host = re.sub(r"^https?://([^/]+).*$", r"\1", m)
        extra.append(host)
    clean = re.sub(r"https?://[^\s，。、；）)]+", " ", text)
    return clean, " ".join(extra)


def _hit(pattern: str, text: str) -> bool:
    try:
        return bool(re.search(pattern, text, re.I))
    except re.error:
        return False


def route(hint: str):
    cfg = _load()
    routes = cfg["routes"]
    priority = cfg["priority"]
    clean, urltok = _strip_urls(hint or "")
    text = (clean + " " + urltok).lower()

    scores, hits_detail = {}, {}
    for rid, r in routes.items():
        w = int(r.get("weight", 1))
        sc, why = 0, []
        for kw in r.get("keywords", []):
            must = kw.get("must")
            if not (must and _hit(must, text)):
                continue
            must_all = kw.get("mustAll") or []
            if isinstance(must_all, str):
                must_all = [must_all]
            if any(not _hit(p, text) for p in must_all):
                continue
            ex = kw.get("exclude")
            if ex and _hit(ex, text):
                continue
            sc += 1
            why.append(must if len(must) < 50 else must[:47] + "...")
        if sc:
            scores[rid] = sc * w
            hits_detail[rid] = why

    primary, best = None, -1
    for rid in priority:
        s = scores.get(rid)
        if s is not None and s > best:
            primary, best = rid, s

    if primary is None:
        return {"primary": None, "confidence": "low", "fallback": "fts", "hint": hint}

    r = routes[primary]
    ranked = sorted(scores.items(), key=lambda kv: (-kv[1], priority.index(kv[0])))
    return {
        "primary": primary,
        "label": r["label"],
        "cards": r.get("cards", []),
        "score": best,
        "confidence": "high" if len(scores) == 1 else "medium",
        "matches": hits_detail.get(primary, []),
        "secondary": [
            {"id": rid, "label": routes[rid]["label"], "cards": routes[rid].get("cards", [])[:3], "score": s}
            for rid, s in ranked[1:4]
        ],
        "fallback": None,
        "hint": hint,
    }


def check() -> int:
    cfg = _load()
    bad = []
    try:
        import sqlite3
        db = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
        names = {r[0] for r in db.execute("SELECT name FROM skills")}
        db.close()
    except Exception as e:
        print(f"DB ERROR: {e}")
        return 2
    for rid, r in cfg["routes"].items():
        for c in r.get("cards", []):
            if c not in names:
                bad.append((rid, c))
    if bad:
        print(f"MISSING CARDS ({len(bad)}):")
        for rid, c in bad:
            print(f"  {rid}: {c}")
    else:
        print(f"OK: all cards exist ({sum(len(r.get('cards', [])) for r in cfg['routes'].values())} refs / {len(cfg['routes'])} routes)")
    # priority 与 routes 一致性
    miss = set(cfg["routes"]) - set(cfg["priority"])
    extra = set(cfg["priority"]) - set(cfg["routes"])
    if miss or extra:
        print(f"WARN priority mismatch: missing={sorted(miss)} extra={sorted(extra)}")
        return 2
    return 0 if not bad else 1


def render(res: dict) -> str:
    if res["primary"] is None:
        return "PRIMARY -> (none) | confidence=low → 走 FTS"
    lines = [
        f"PRIMARY -> {res['label']} ({res['primary']})  score={res['score']}  confidence={res['confidence']}",
        f"依据关键词: {', '.join(res['matches'])}",
        "必读卡（按序）:",
    ]
    lines += [f"  - {c}" for c in res["cards"]]
    if res["secondary"]:
        lines.append("次要路由:")
        for s in res["secondary"]:
            lines.append(f"  - {s['label']} ({s['id']}, score={s['score']}) → {', '.join(s['cards'])}")
    return "\n".join(lines)


def main() -> int:
    args = sys.argv[1:]
    if "--check" in args:
        return check()
    hint = ""
    as_json = "--json" in args
    for i, a in enumerate(args):
        if a in ("--hint", "-hint", "-h", "--h") and i + 1 < len(args):
            hint = args[i + 1]
    if not hint:
        hint = " ".join(x for x in args if not x.startswith("-"))
    if not hint:
        print(__doc__)
        return 2
    res = route(hint)
    if as_json:
        print(json.dumps(res, ensure_ascii=False, indent=1))
    else:
        print(render(res))
    return 0 if res["primary"] else 3


if __name__ == "__main__":
    sys.exit(main())

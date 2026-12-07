#!/usr/bin/env python3
"""报告包逐篇处置台账生成器。

walk 一个吸收目录 -> 按正则 RULES 分类 -> markdown 表 -> 打印未匹配数（必须为 0）。

用法:
    python3 ledger.py --root /root/absorb/<pkg> --out LEDGER.md
    python3 ledger.py --root <pkg> --rules rules.json --out LEDGER.md --exclude x/LEDGER.md

rules.json:
    [{"pat": "^x/1/1/2[0-9]_", "owner": "hotel-pms-unauth-surface §3", "act": "网关端点"}]

不传 --rules 时用内置启发式（流水/数据件/证据件/凭据件），任何包都能先出一版表。
退出码: 0 = 全部匹配；1 = 有未匹配（补规则后重跑，不要留「未匹配」行交差）。
"""
import argparse
import json
import os
import re
import sys
from collections import Counter
from pathlib import Path

HEUR = [
    (r"(?i)(round|status|state|summary|progress)", "流程流水", "只做时间线交叉核对"),
    (r"(?i)\.(csv|xlsx|xls)$", "数据件", "清单/导出，不落卡"),
    (r"(?i)\.(png|jpg|jpeg|gif|webp|mp4|svg)$", "证据件", "截图/录像，不落卡"),
    (r"(?i)(creds?|credentials?|passw|token)", "凭据件", "只登记不入卡"),
]


def load_rules(path):
    if not path:
        return []
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    return [(r["pat"], r["owner"], r["act"]) for r in raw]


def classify(rel, rules):
    for pat, owner, act in rules:
        if re.search(pat, rel):
            return owner, act
    for pat, owner, act in HEUR:
        if re.search(pat, rel):
            return owner, act
    return None, None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--out", default="LEDGER.md")
    ap.add_argument("--rules")
    ap.add_argument("--exclude", action="append", default=[])
    a = ap.parse_args()

    root = Path(a.root).resolve()
    rules = load_rules(a.rules)
    skip = {Path(x).resolve() for x in a.exclude} | {(root / a.out).resolve()}

    rows, unmatched = [], []
    for dirpath, dirnames, files in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in (".git", "__pycache__")]
        for f in files:
            p = Path(dirpath) / f
            if p.resolve() in skip:
                continue
            rel = str(p.relative_to(root))
            owner, act = classify(rel, rules)
            if owner is None:
                unmatched.append(rel)
                owner, act = "—", "未匹配"
            rows.append((rel, p.stat().st_size, owner, act))

    rows.sort()
    out = [
        "# 逐篇处置台账",
        "",
        f"共 {len(rows)} 个文件，未匹配 {len(unmatched)}。",
        "",
        "| # | 文件 | 大小 | 归属 | 处置 |",
        "|---|---|---|---|---|",
    ]
    for i, (rel, sz, owner, act) in enumerate(rows, 1):
        out.append(f"| {i} | `{rel}` | {max(1, sz // 1024)}K | {owner} | {act} |")
    if unmatched:
        out += ["", f"## 未匹配 {len(unmatched)}（补规则后重跑，不要留）", ""]
        out += [f"- `{x}`" for x in unmatched]
    (root / a.out).write_text("\n".join(out) + "\n", encoding="utf-8")

    print(f"rows {len(rows)}  unmatched {len(unmatched)}  -> {root / a.out}")
    for k, v in Counter(r[2] for r in rows).most_common():
        print(f"{v:4d}  {k}")
    return 1 if unmatched else 0


if __name__ == "__main__":
    sys.exit(main())

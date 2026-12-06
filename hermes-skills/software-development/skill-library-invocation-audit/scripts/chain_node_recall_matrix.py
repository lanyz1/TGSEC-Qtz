#!/usr/bin/env python3
"""chain_node_recall_matrix.py — 链路节点召回矩阵（只读，不改库）

把一场战役的端到端链路拆成 N 个节点，逐条用「现场会怎么抱怨」的说法去
skill_find，输出 TOP-k 与命中情况。用来回答两个问题：
  1) 这条链路下次能不能一条龙调出卡来？
  2) 哪个环节只有案例文件、没落到类级卡上（= 内容缺口，要补）？

输入三种形态都行（每行一个节点）：
    标签<TAB>现场说法<TAB>期望卡名子串(可省)
    标签|现场说法|期望卡名子串(可省)
    现场说法                      （标签自动 Q1..QN，无期望）

期望卡名子串给了才算「命中判定」；没给的条目只打印 TOP-k 供人判读，
不参与退出码。

用法：
    python3 chain_node_recall_matrix.py nodes.txt
    python3 chain_node_recall_matrix.py nodes.txt --top 5
    python3 chain_node_recall_matrix.py --queries "token 换IP 401;团队 根节点 层级"
    python3 chain_node_recall_matrix.py nodes.txt --finder /root/.hermes/arsenal/skill_find.py

退出码：有「带期望但未命中」的节点 → 1；否则 0（便于挂进门禁）。

纪律（来自 2026-11-07 实测）：
  - 查询用现场口语，不要用卡名；用卡名测会全绿，等于没测。
  - 单条查询 MISS 先换 ≥2 种说法再判「内容缺口」。
  - 补卡后必须 `arsenal_build.py` 再重跑本脚本，否则测的是旧快照。
"""

import argparse
import os
import subprocess
import sys

DEFAULT_FINDER = os.path.expanduser("~/.hermes/arsenal/skill_find.py")


def parse_rows(path):
    rows = []
    with open(path, encoding="utf-8") as f:
        for raw in f:
            line = raw.rstrip("\n")
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            if "\t" in line:
                parts = line.split("\t")
            elif "|" in line:
                parts = line.split("|")
            else:
                parts = [line]
            parts = [p.strip() for p in parts]
            if len(parts) == 1:
                rows.append((f"Q{len(rows) + 1}", parts[0], ""))
            elif len(parts) == 2:
                rows.append((parts[0], parts[1], ""))
            else:
                rows.append((parts[0], parts[1], parts[2]))
    return [r for r in rows if r[1]]


def run_finder(finder, query, top, fast=True):
    cmd = [sys.executable, finder, query, "--top", str(top)]
    if fast:
        cmd.append("--fast")
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
    lines = []
    for ln in p.stdout.splitlines():
        s = ln.strip()
        if s[:2] in ("1.", "2.", "3.", "4.", "5.", "6.", "7.", "8.", "9."):
            lines.append(s)
    return lines[:top], p.returncode


def main():
    ap = argparse.ArgumentParser(add_help=True)
    ap.add_argument("nodes", nargs="?", help="节点文件路径")
    ap.add_argument("--queries", help="分号分隔的查询串（无标签）")
    ap.add_argument("--finder", default=DEFAULT_FINDER)
    ap.add_argument("--top", type=int, default=3)
    ap.add_argument("--no-fast", action="store_true")
    args = ap.parse_args()

    if not os.path.exists(args.finder):
        sys.exit(f"finder 不存在: {args.finder}")

    if args.queries:
        rows = [(f"Q{i + 1}", q.strip(), "") for i, q in enumerate(args.queries.split(";")) if q.strip()]
    elif args.nodes:
        rows = parse_rows(args.nodes)
    else:
        sys.exit("用法: chain_node_recall_matrix.py nodes.txt | --queries 'a;b;c'")

    if not rows:
        sys.exit("没有可测节点")

    judged = 0
    hits = 0
    misses = []

    for label, query, expect in rows:
        top, rc = run_finder(args.finder, query, args.top, fast=not args.no_fast)
        if expect:
            judged += 1
            ok = any(expect in ln for ln in top)
            hits += 1 if ok else 0
            mark = "★" if ok else "✗"
            if not ok:
                misses.append((label, query, expect))
        else:
            mark = "?"
        print(f"{mark} [{label}] {query}")
        if not top:
            print("    !! 无命中（先确认 finder 本身可用，见 route_eval 假 MISS 坑）")
        for ln in top:
            print("    " + ln[:120])
        if rc != 0 and not top:
            print(f"    (finder rc={rc})")

    print()
    if judged:
        print(f"汇总: {hits}/{judged} 命中（带期望的节点） · 总节点 {len(rows)}")
        if misses:
            print("未命中（≥2 种说法都不中再判内容缺口）:")
            for label, query, expect in misses:
                print(f"  - [{label}] <{query}>  期望含: {expect}")
    else:
        print(f"汇总: 总节点 {len(rows)}，全部无期望卡名，需人工判读 TOP-k")

    return 1 if misses else 0


if __name__ == "__main__":
    sys.exit(main())

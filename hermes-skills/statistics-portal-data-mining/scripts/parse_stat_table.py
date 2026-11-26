#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从 pdftotext -layout 输出里抽「名称 + N 个数字」的统计表。

用法:
    python3 parse_stat_table.py report.txt --start 4605 --cols 4
    python3 parse_stat_table.py report.txt --marker "BIỂU 1" --cols 4 --json out.json

要点（都是踩过的坑）:
  * 不在第一个空行停 —— 表格跨页，空行遍地。边界是下一个 BIỂU/Bảng/Table 标记。
  * 越南/欧洲数字格式: 134.792=134792, 11,5=11.5, "-"=缺失。
  * 行尾列可能是 "-"，不能用「必须 N 个数字」这种死正则，否则整行漏掉。
"""
import argparse, json, re, sys

NUM = re.compile(r"-?\d[\d\.]*(?:,\d+)?|-")
END = re.compile(r"^\s*(BI\u1ec2U|B\u1ea2NG|B\u1ea2ng|Table|PH\u1ee4 L\u1ee4C|M\u1ee4C L\u1ee4C)\s+\d")

def to_num(s):
    if s == "-":
        return None
    if "," in s:
        return float(s.replace(".", "").replace(",", "."))
    return int(s.replace(".", ""))

def parse(path, start, cols, marker=None):
    lines = open(path, encoding="utf8", errors="replace").read().split("\n")
    idx = start - 1 if start else 0
    if marker:
        for i, ln in enumerate(lines):
            if marker in ln:
                idx = i
                break
        else:
            sys.exit(f"marker not found: {marker}")

    rows, started = [], False
    for ln in lines[idx:]:
        if started and END.match(ln):
            break
        nums = NUM.findall(ln)
        if len(nums) < cols:
            continue
        name = ln[: ln.find(nums[0])].strip()
        name = re.sub(r"^\d{1,2}\s+", "", name).strip()
        if not name or len(name) < 2:
            continue
        vals = [to_num(x) for x in nums[-cols:]]
        rows.append([name] + vals)
        started = True
    return rows

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("txt")
    ap.add_argument("--start", type=int, default=0, help="起始行号(1-based)")
    ap.add_argument("--marker", help="从包含该字符串的行开始")
    ap.add_argument("--cols", type=int, default=1, help="数字列数")
    ap.add_argument("--json")
    a = ap.parse_args()

    rows = parse(a.txt, a.start, a.cols, a.marker)
    for r in rows:
        print(r)
    print(f"# rows={len(rows)}", file=sys.stderr)
    total = sum(r[1] for r in rows if isinstance(r[1], (int, float)))
    print(f"# sum(col1)={total}", file=sys.stderr)
    if a.json:
        json.dump(rows, open(a.json, "w"), ensure_ascii=False, indent=1)

if __name__ == "__main__":
    main()

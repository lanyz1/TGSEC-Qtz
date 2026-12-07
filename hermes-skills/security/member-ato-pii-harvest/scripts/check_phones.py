#!/usr/bin/env python3
"""号码核对器：一批号码 vs 已收割明文名册，逐号 HIT/MISS。

用法:
    python3 check_phones.py 号码清单.txt
    python3 check_phones.py 13000000000 13188888888
    python3 check_phones.py 号码清单.xlsx --master plain_master.json

号码清单支持 txt/csv/xlsx（xlsx 需 openpyxl），从任意文本里正则抓 1[3-9]xxxxxxxxx。
输出每号一行 HIT/MISS，末尾给命中 N/M。
"""
import argparse
import json
import re
import os
import sys

PHONE_RE = re.compile(r"1[3-9]\d{9}")


def load_master(path):
    """兼容 plain_master.json 的 {id: {...}} 与 {..., 'users': [...]} 两种形态。"""
    data = json.load(open(path, encoding="utf-8"))
    if isinstance(data, dict) and data and all(isinstance(v, dict) for v in data.values()):
        items = data.items()
    elif isinstance(data, dict):
        us = data.get("users") or data.get("list") or []
        items = ((str(u.get("id")), u) for u in us)
    else:
        items = ((str(u.get("id")), u) for u in data)
    idx = {}
    for k, v in items:
        ph = str(v.get("phone") or "")
        if PHONE_RE.fullmatch(ph):
            idx.setdefault(ph, []).append((str(k), v))
    return idx


def harvest_numbers(arg):
    if os.path.exists(arg):
        if arg.lower().endswith(".xlsx"):
            from openpyxl import load_workbook
            wb = load_workbook(arg, read_only=True)
            buf = []
            for ws in wb.worksheets:
                for row in ws.iter_rows(values_only=True):
                    buf.extend(str(c) for c in row if c is not None)
            text = "\n".join(buf)
        else:
            text = open(arg, encoding="utf-8-sig", errors="ignore").read()
    else:
        text = arg
    return PHONE_RE.findall(text)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("inputs", nargs="+", help="号码文件或号码本身")
    ap.add_argument("--master", default="plain_master.json")
    ap.add_argument("--show-source", action="store_true", help="打印数据来源字段")
    a = ap.parse_args()

    idx = load_master(a.master)
    nums = []
    for x in a.inputs:
        nums.extend(harvest_numbers(x))
    nums = list(dict.fromkeys(nums))
    print(f"查询号码 {len(nums)}  库内明文号 {len(idx)}")

    hit = 0
    for n in nums:
        rows = idx.get(n)
        if not rows:
            print("MISS", n)
            continue
        hit += 1
        k, v = rows[0]
        line = "HIT  %s  id=%s  姓名=%s  层级=%s  上级=%s" % (
            n, k, v.get("realname"), v.get("level"), v.get("share_id"))
        if a.show_source:
            src = v.get("src")
            if isinstance(src, (list, set)):
                src = ",".join(sorted(src))
            line += "  来源=%s" % (src or "")
        if len(rows) > 1:
            line += f"  (同号多 id: {len(rows)})"
        print(line)
    print(f"命中 {hit}/{len(nums)}")
    return 0 if hit else 1


if __name__ == "__main__":
    sys.exit(main())

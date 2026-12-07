#!/usr/bin/env python3
"""pwmap → 释放 done —— 破解回灌闭环的通用版。

每跑完一批 hashcat，执行本脚本：
  1) 合并 /tmp/all_cracked*.txt 到 all_cracked.txt
  2) 用兄弟站新表(密码哈希列)反查 mask -> 明文口令(phone[:3]+phone[-4:] 作 key)
  3) 会员号里 mask 命中的，从 *_profile_done.txt 里精确删除 -> 下轮 harvester 自动重试
  4) 已有档案的号不释放（避免重复 append 灌行）

用法: python3 pwmap_release.py --workdir <案卷目录> [--sib xx7_newadd.jsonl --sib xx8_newadd.jsonl]
不改任何远端状态，只动本地文件；幂等，可反复跑。
"""
import argparse, glob, json, os, re, sys


def load_cracked():
    merged = {}
    for f in sorted(glob.glob("/tmp/all_cracked*.txt")):
        for line in open(f, encoding="utf-8", errors="ignore"):
            if ":" in line:
                h, pw = line.strip().split(":", 1)
                merged[h.lower()] = pw
    out = os.path.join("/tmp", "all_cracked.txt")
    open(out, "w", encoding="utf-8").write("\n".join("%s:%s" % kv for kv in merged.items()))
    return merged


def build_pwmap(workdir, sib_files, cracked):
    pwmap = {}
    for name in sib_files:
        path = name if os.path.isabs(name) else os.path.join(workdir, name)
        if not os.path.exists(path):
            print("[skip] %s" % path, file=sys.stderr)
            continue
        for line in open(path, encoding="utf-8", errors="ignore"):
            try:
                r = json.loads(line)
            except Exception:
                continue
            m = re.fullmatch(r"(\d{3})\*{4}(\d{4})", str(r.get("phone") or ""))
            if not m:
                continue
            # 按字段名取哈希，绝不按 32 位 hex 猜（那个常是 token）
            h = ""
            for k in ("password", "pwd", "pass", "passwd"):
                if r.get(k):
                    h = str(r[k]).lower()
                    break
            if h in cracked:
                pwmap.setdefault(m.group(1) + m.group(2), []).append(cracked[h])
    return pwmap


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workdir", required=True)
    ap.add_argument("--member", default="member_hits_all.jsonl")
    ap.add_argument("--done", default="profile_done.txt")
    ap.add_argument("--profiles", default="profiles.jsonl")
    ap.add_argument("--sib", action="append", default=None)
    a = ap.parse_args()
    wd = a.workdir
    sibs = a.sib or [f for f in ("xx7_newadd.jsonl", "xx8_newadd.jsonl") if os.path.exists(os.path.join(wd, f))]

    cracked = load_cracked()
    pwmap = build_pwmap(wd, sibs, cracked)
    members = [json.loads(l)["phone"] for l in open(os.path.join(wd, a.member), encoding="utf-8") if l.strip()]
    have = set()
    prof_path = os.path.join(wd, a.profiles)
    if os.path.exists(prof_path):
        for l in open(prof_path, encoding="utf-8"):
            try:
                have.add(str(json.loads(l).get("phone")))
            except Exception:
                pass
    done_path = os.path.join(wd, a.done)
    done = [l.strip() for l in open(done_path, encoding="utf-8")] if os.path.exists(done_path) else []
    todo = set(p for p in members if (p[:3] + p[-4:]) in pwmap)
    keep, released = [], 0
    for p in done:
        if p in todo and p not in have:
            released += 1
            continue
        keep.append(p)
    seen, keep2 = set(), []
    for p in keep:
        if p and p not in seen:
            seen.add(p)
            keep2.append(p)
    open(done_path, "w", encoding="utf-8").write("\n".join(keep2) + "\n")
    print("cracked=%d masks=%d members=%d matched=%d released=%d done=%d->%d" % (
        len(cracked), len(pwmap), len(members), len(todo), released, len(done), len(keep2)))


if __name__ == "__main__":
    main()

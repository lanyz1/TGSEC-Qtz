#!/usr/bin/env python3
"""批量 MD5 快打（纯 hashlib，不依赖 hashcat）

场景：列表接口带 MD5 密码列，几万个 unique hash。
rockyou 14.34M × 13k hash 实测 22 秒，命中 2,388 个、覆盖 63% 行。

用法:
    python3 md5_rockyou_bulk.py hashes.txt /tmp/rockyou.txt cracked.json

后续：按 hash 回填原表即得每行明文密码，用于 login 神谕解遮打码手机。
命中率不足时下一步：best64 规则 → ?d{6} 掩码 → {拼音首字母}123456。
"""
import sys, json, time, hashlib

if len(sys.argv) < 4:
    sys.exit(__doc__)

hashes = [l.strip().lower() for l in open(sys.argv[1]) if len(l.strip()) == 32]
targets = set(hashes)
found = {}
t0 = time.time()
n = 0

with open(sys.argv[2], "rb") as f:
    for line in f:
        n += 1
        p = line.rstrip(b"\r\n")
        if not p:
            continue
        h = hashlib.md5(p).hexdigest()
        if h in targets and h not in found:
            found[h] = p.decode("utf-8", "ignore")

json.dump(found, open(sys.argv[3], "w"), ensure_ascii=False, indent=1)
print(f"dict_lines={n} hashes={len(targets)} cracked={len(found)} {time.time()-t0:.0f}s", flush=True)

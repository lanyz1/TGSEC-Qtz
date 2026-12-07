#!/usr/bin/env python3
"""随机窗口饱和采样器（page 被忽略型列表接口）

场景：接口接受 page 且返回 N 行，但同 page 连拉两次回来的 id 不同 = 随机采样。
「拉完 1..N 页」永远拉不到全量，必须高频采样 + 按主键去重 + 看饱和曲线。

用法:
    python3 random_window_saturation.py <url> <json_body_template> [rounds] [out.jsonl]
示例:
    python3 random_window_saturation.py \
        https://<host>:8088/api/index/newaddlist \
        '{"site":"<domain>","page":1}'  3000  full.jsonl

判读: 每 500 次打印 unique；连续一窗零新增即 SATURATED。
      参照: N=30 时 1000→86% / 1500→95% / 2000→98% / 3000→100%(15,288)。
"""
import sys, os, json, time, concurrent.futures
import requests

requests.packages.urllib3.disable_warnings()

if len(sys.argv) < 3:
    sys.exit(__doc__)
URL = sys.argv[1]
BODY = json.loads(sys.argv[2])
ROUNDS = int(sys.argv[3]) if len(sys.argv) > 3 else 3000
OUT = sys.argv[4] if len(sys.argv) > 4 else "saturated.jsonl"
WORKERS = int(os.environ.get("WORKERS", "150"))
KEY = os.environ.get("ID_KEY", "id")
H = {"User-Agent": "Mozilla/5.0", "X-Forwarded-For": "127.0.0.1",
     "Content-Type": "application/json"}

seen = set()
if os.path.exists(OUT):
    for line in open(OUT):
        try:
            seen.add(json.loads(line).get(KEY))
        except Exception:
            pass
print("resume from", len(seen), flush=True)


def fetch(i):
    body = dict(BODY)
    if "page" in body:
        body["page"] = i
    try:
        r = requests.post(URL, json=body, headers=H, timeout=10, verify=False)
        j = json.loads(r.text.lstrip("\ufeff"))
        d = j.get("data")
        if isinstance(d, list):
            return d
        if isinstance(d, dict):
            for k in ("list", "data", "rows"):
                if isinstance(d.get(k), list):
                    return d[k]
        return []
    except Exception:
        return []


t0 = time.time()
new = mark = 0
with concurrent.futures.ThreadPoolExecutor(max_workers=WORKERS) as ex, open(OUT, "a") as f:
    for i, lst in enumerate(ex.map(fetch, range(ROUNDS))):
        for row in lst:
            k = row.get(KEY) if isinstance(row, dict) else None
            if k is not None and k not in seen:
                seen.add(k)
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
                new += 1
        if i and i % 500 == 0:
            print(f"req {i}/{ROUNDS} unique={len(seen)} new={new} {time.time()-t0:.0f}s", flush=True)
            if new == mark:
                print("SATURATED at req", i, "unique", len(seen), flush=True)
                break
            mark = new
print(f"DONE unique={len(seen)} new={new} {time.time()-t0:.0f}s", flush=True)

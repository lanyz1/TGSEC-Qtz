#!/usr/bin/env python3
"""逐社区 apply → 全量 activity 落 JSONL（Laravel v3 系互助/会员盘）。

用法：
    python3 community_activity_harvest.py --base https://host/api/v1 --jar jar.txt --out act.jsonl

要点：
- 先 GET /v3/communities 拉全量社区，再逐社区 POST /v3/communities/{id}/apply（多数自动批）。
- activity 需入社区后才可见；未批的社区直接跳过，不阻塞。
- 断点续跑：读已有 JSONL 里的 community_id 集合跳过。
- 并发 8–12 即可；再高会被账号级限速。
"""
import argparse, json, os, threading, queue
from concurrent.futures import ThreadPoolExecutor
import urllib.request, urllib.error

LOCK = threading.Lock()
UA = {"Accept": "application/json", "User-Agent": "Mozilla/5.0"}


def build_opener(jar_path):
    # 从 curl -c 生成的 Netscape cookie 文件里取 name=value
    cookies = []
    if jar_path and os.path.exists(jar_path):
        for line in open(jar_path, encoding="utf-8", errors="ignore"):
            if line.startswith("#") or not line.strip():
                continue
            p = line.rstrip("\n").split("\t")
            if len(p) >= 7:
                cookies.append(f"{p[5]}={p[6]}")
    opener = urllib.request.build_opener()
    if cookies:
        opener.addheaders = [("Cookie", "; ".join(cookies))] + list(UA.items())
    else:
        opener.addheaders = list(UA.items())
    return opener


def call(opener, method, url, data=None):
    body = json.dumps(data).encode() if data is not None else None
    req = urllib.request.Request(url, data=body, method=method,
                                 headers={"Content-Type": "application/json"})
    try:
        with opener.open(req, timeout=25) as r:
            return json.loads(r.read().decode("utf-8", "ignore"))
    except urllib.error.HTTPError as e:
        try:
            return json.loads(e.read().decode("utf-8", "ignore"))
        except Exception:
            return None
    except Exception:
        return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True, help="如 https://host/api/v1")
    ap.add_argument("--jar", default="jar.txt")
    ap.add_argument("--out", default="act.jsonl")
    ap.add_argument("--workers", type=int, default=10)
    a = ap.parse_args()

    opener = build_opener(a.jar)

    done = set()
    if os.path.exists(a.out):
        for line in open(a.out, encoding="utf-8"):
            try:
                done.add(json.loads(line)["community_id"])
            except Exception:
                pass

    comms, page = [], 1
    while page <= 200:
        r = call(opener, "GET", f"{a.base}/v3/communities?page={page}")
        if not r:
            break
        data = r.get("data") or []
        rows = data if isinstance(data, list) else (data.get("data") or [])
        if not rows:
            break
        comms += rows
        last = r.get("last_page") or (r.get("meta") or {}).get("last_page") or page
        if page >= last:
            break
        page += 1

    todo = [c for c in comms if c.get("id") not in done]
    print(f"communities={len(comms)} todo={len(todo)}")
    fh = open(a.out, "a", encoding="utf-8")
    q = queue.Queue()
    for c in todo:
        q.put(c)
    stats = {"rows": 0, "pages": 0}

    def worker():
        while True:
            try:
                c = q.get_nowait()
            except queue.Empty:
                return
            cid = c["id"]
            call(opener, "POST", f"{a.base}/v3/communities/{cid}/apply", {"community_id": cid})
            for p in range(1, 80):
                r = call(opener, "GET", f"{a.base}/v3/communities/{cid}/activity?page={p}")
                if not r:
                    break
                rows = r.get("data") or []
                if isinstance(rows, dict):
                    rows = rows.get("data") or []
                if not rows:
                    break
                with LOCK:
                    for row in rows:
                        row["community_id"] = cid
                        fh.write(json.dumps(row, ensure_ascii=False) + "\n")
                        stats["rows"] += 1
                    stats["pages"] += 1
                    fh.flush()
                if p >= (r.get("last_page") or p):
                    break

    with ThreadPoolExecutor(max_workers=a.workers) as ex:
        for _ in range(a.workers):
            ex.submit(worker)
    fh.close()
    print(f"DONE rows={stats['rows']} pages={stats['pages']} -> {a.out}")


if __name__ == "__main__":
    main()

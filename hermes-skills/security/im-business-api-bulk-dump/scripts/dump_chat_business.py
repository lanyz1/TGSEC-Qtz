#!/usr/bin/env python3
"""Generic openim-chat business API bulk dumper.

Usage:
  python3 dump_chat_business.py --base https://chat.example.com/chat --token <chatToken> --mode users --out users.jsonl.gz
  python3 dump_chat_business.py --base ... --token ... --mode ledger --types 3,4 --out ledger.jsonl.gz

users:  POST /user/search/full {keyword:"", pagination:{pageNumber,showNumber}} dedupe by userID,
        two passes because the list contains duplicate rows / offset drift.
ledger: POST /user/account/log {accountType, pagination:{...}} per type, dedupe by logID.
Resume state: <out>.state.json
"""
import argparse, gzip, json, os, queue, random, ssl, threading, time, urllib.request

ctx = ssl.create_default_context()
ctx.check_hostname = False
ctx.verify_mode = ssl.CERT_NONE


def post(base, path, body, token, timeout=180, retries=4):
    h = {"Content-Type": "application/json",
         "operationID": str(random.randint(10**15, 10**16 - 1)),
         "token": token,
         "User-Agent": "okhttp/4.12.0"}
    req = urllib.request.Request(base + path, data=json.dumps(body).encode(), headers=h, method="POST")
    last = None
    for a in range(retries):
        try:
            return json.loads(urllib.request.urlopen(req, timeout=timeout, context=ctx).read().decode())
        except Exception as e:
            last = e
            time.sleep(2 * (a + 1))
    return {"errCode": -1, "errMsg": str(last)}


def run(base, token, mode, out, types, page, workers):
    state_path = out + ".state.json"
    state = json.load(open(state_path)) if os.path.exists(state_path) else {"done": {}}
    lock = threading.Lock()
    q = queue.Queue()

    if mode == "users":
        first = post(base, "/user/search/full", {"keyword": "", "pagination": {"pageNumber": 1, "showNumber": page}}, token)
        total = ((first.get("data") or {}).get("total") or 0)
        if not total:
            print("no total; check token/endpoint:", json.dumps(first, ensure_ascii=False)[:300])
            return
        pages = (total + page - 1) // page
        print("server total", total, "pages", pages)
        for pn in range(1, pages + 1):
            q.put((0, pn))
            q.put((0, pn))  # second pass
    else:
        for t in types:
            for pn in range(1, 1000):
                q.put((t, pn))

    def worker():
        while True:
            try:
                t, pn = q.get_nowait()
            except queue.Empty:
                return
            if mode == "users":
                d = post(base, "/user/search/full", {"keyword": "", "pagination": {"pageNumber": pn, "showNumber": page}}, token)
                rows = ((d.get("data") or {}).get("users") or [])
                key = f"u:{pn}:{id(object())}"
            else:
                d = post(base, "/user/account/log", {"accountType": t, "pagination": {"pageNumber": pn, "showNumber": page}}, token)
                rows = ((d.get("data") or {}).get("logs") or [])
                key = f"l{t}:{pn}"
            if rows:
                with lock:
                    with gzip.open(out, "at", encoding="utf-8") as f:
                        f.write(json.dumps(rows, ensure_ascii=False) + "\n")
                    state["done"][key] = len(rows)
                    if len(state["done"]) % 20 == 0:
                        json.dump(state, open(state_path, "w"))
            q.task_done()

    ths = [threading.Thread(target=worker, daemon=True) for _ in range(workers)]
    for th in ths:
        th.start()
    for th in ths:
        th.join()
    json.dump(state, open(state_path, "w"))

    seen = {}
    with gzip.open(out, "rt", encoding="utf-8") as f:
        for line in f:
            for r in json.loads(line):
                k = r.get("userID") if mode == "users" else r.get("logID")
                if k:
                    seen[k] = r
    print("unique", len(seen), "-> rewriting")
    tmp = out + ".tmp"
    with gzip.open(tmp, "wt", encoding="utf-8") as f:
        for r in seen.values():
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    os.replace(tmp, out)
    print("done", out, len(seen))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True, help="e.g. https://chat.brand.com/chat")
    ap.add_argument("--token", required=True)
    ap.add_argument("--mode", choices=["users", "ledger"], required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--types", default="3,4")
    ap.add_argument("--page", type=int, default=10000)
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()
    run(a.base.rstrip("/"), a.token, a.mode, a.out, [int(x) for x in a.types.split(",") if x.strip()], a.page, a.workers)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""SOCKS-pool directory scanner.

Why not ffuf: ffuf with a single -x proxy has no resume, no retry on connection
resets, and no body capture for catch-all comparison. This one binds each worker
to one exit, retries connection errors, appends JSONL as it goes (resumable),
and saves the body of every non-404 so hits can be judged offline.

Deps: requests, PySocks (requests[socks]).

Example:
  python3 socks_dir_scan.py --base http://10.0.0.1:8081 \
    -w raft-small-directories.txt \
    --socks 127.0.0.1:9060,127.0.0.1:9061,127.0.0.1:9062 \
    -c 9 -o out.jsonl --savebody
"""
import argparse, hashlib, json, os, queue, re, threading, time
import requests
import urllib3
urllib3.disable_warnings()

TITLE_RE = re.compile(rb"<title[^>]*>([^<]{0,120})</title>", re.I)
lock = threading.Lock()


def fetch(session, url, timeout, tries):
    last = None
    for attempt in range(tries):
        try:
            return session.get(url, timeout=timeout, allow_redirects=False, verify=False), None
        except Exception as e:  # connection reset / socks stream closed / timeout
            last = f"{type(e).__name__}:{str(e)[:80]}"
            time.sleep(0.35 * (attempt + 1))
    return None, last


def worker(q, out, args, bodies_dir, wid):
    s = requests.Session()
    s.headers.update({"User-Agent": args.ua, "Accept": "*/*"})
    for h in args.header or []:
        k, _, v = h.partition(":")
        s.headers[k.strip()] = v.strip()
    proxy = args.socks[wid % len(args.socks)]
    s.proxies = {"http": f"socks5h://{proxy}", "https": f"socks5h://{proxy}"}

    while True:
        try:
            word = q.get_nowait()
        except queue.Empty:
            return
        path = args.pattern.replace("FUZZ", word)
        url = args.base.rstrip("/") + path
        t0 = time.time()
        r, err = fetch(s, url, args.timeout, args.retries)
        rec = {"url": url, "word": word, "t": round(time.time() - t0, 3),
               "port": url.split(":")[2].split("/")[0] if url.count(":") > 1 else "80"}
        if r is None:
            rec.update({"status": 0, "size": 0, "err": err})
        else:
            body = r.content or b""
            m = TITLE_RE.search(body[:4000])
            rec.update({
                "status": r.status_code,
                "size": len(body),
                "ctype": r.headers.get("Content-Type", "")[:60],
                "loc": r.headers.get("Location", "")[:200],
                "title": (m.group(1).decode("utf-8", "replace").strip() if m else ""),
                "md5": hashlib.md5(body[:8192]).hexdigest()[:12],
            })
            if args.savebody and r.status_code != 404:
                safe = re.sub(r"[^A-Za-z0-9_.-]", "_", path.strip("/") or "root")[:120]
                try:
                    with open(os.path.join(bodies_dir, f"{rec['port']}_{rec['status']}_{safe}"), "wb") as f:
                        f.write(body[:400000])
                except OSError:
                    pass
        with lock:
            out.write(json.dumps(rec, ensure_ascii=False) + "\n")
            out.flush()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True, help="http://host[:port]")
    ap.add_argument("-w", "--wordlist", required=True)
    ap.add_argument("-o", "--out", required=True)
    ap.add_argument("--pattern", default="/FUZZ")
    ap.add_argument("--socks", default="127.0.0.1:9050,127.0.0.1:9060",
                    help="comma-separated host:port exit list, rotated per worker")
    ap.add_argument("-c", "--concurrency", type=int, default=9)
    ap.add_argument("--timeout", type=float, default=25)
    ap.add_argument("--retries", type=int, default=3)
    ap.add_argument("--ua", default="Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                                    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36")
    ap.add_argument("--header", action="append", help="extra header, repeatable")
    ap.add_argument("--savebody", action="store_true")
    ap.add_argument("--resume", action="store_true")
    args = ap.parse_args()
    args.socks = [x.strip() for x in args.socks.split(",") if x.strip()]

    bodies_dir = os.path.join(os.path.dirname(os.path.abspath(args.out)), "bodies")
    os.makedirs(bodies_dir, exist_ok=True)

    done = set()
    if args.resume and os.path.exists(args.out):
        for line in open(args.out, encoding="utf-8", errors="replace"):
            try:
                d = json.loads(line)
                if d.get("status"):
                    done.add(d["word"])
            except Exception:
                pass

    words = [w.strip() for w in open(args.wordlist, encoding="utf-8", errors="replace")
             if w.strip() and not w.startswith("#")]
    q = queue.Queue()
    for w in words:
        if w not in done:
            q.put(w)
    total = q.qsize()
    print(f"[*] {args.base} pattern={args.pattern} words={total} skip={len(done)} "
          f"conc={args.concurrency} exits={len(args.socks)}", flush=True)

    out = open(args.out, "a" if args.resume else "w", encoding="utf-8")
    threads = [threading.Thread(target=worker, args=(q, out, args, bodies_dir, i), daemon=True)
               for i in range(args.concurrency)]
    t0 = time.time()
    for t in threads:
        t.start()
    while any(t.is_alive() for t in threads):
        time.sleep(15)
        n = total - q.qsize()
        rate = n / (time.time() - t0) if time.time() > t0 else 0
        eta = (q.qsize() / rate / 60) if rate else 0
        print(f"[.] {n}/{total} {rate:.2f} rps eta {eta:.1f} min", flush=True)
    for t in threads:
        t.join()
    out.close()
    print(f"[+] done in {(time.time() - t0) / 60:.1f} min -> {args.out}", flush=True)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Probe candidates against the REAL target API with a tested-ledger (resumable).

Every result (ok / http_bad / nonjson / err) lands in the ledger, so a restart never
re-probes a dead proxy. Alive rows also go to a separate file for benchmarking.
Load-aware: backs off when the box is busy (shared-machine discipline).

CAND=candidates.txt TARGET=https://host/api/index/check_phone BODY='{"phone":"139..."}' \
  WORKERS=260 TIMEOUT=4 LOADCAP=14 python3 proxy_probe_ledger.py
"""
import os, json, time, threading, queue, random
import requests

CAND = os.environ.get('CAND', 'candidates.txt')
ALIVE = os.environ.get('ALIVE', 'alive.jsonl')
LEDGER = os.environ.get('LEDGER', 'tested.jsonl')
TARGET = os.environ['TARGET']
METHOD = os.environ.get('METHOD', 'POST').upper()
BODY = os.environ.get('BODY', '{"phone":"13946560001"}')
FIELD = os.environ.get('FIELD', 'code')
TIMEOUT = float(os.environ.get('TIMEOUT', '4'))
WORKERS = int(os.environ.get('WORKERS', '200'))
LOADCAP = float(os.environ.get('LOADCAP', '14'))
HDRS = {'User-Agent': 'Mozilla/5.0 (Linux; Android 13) Chrome/120.0 Mobile Safari/537.36',
        'Content-Type': 'application/json'}

lock = threading.Lock()
done = 0
stats = {'ok': 0, 'http_bad': 0, 'nonjson': 0, 'err': 0}
t0 = time.time()


def loadavg():
    try:
        return os.getloadavg()[0]
    except Exception:
        return 0.0


def probe(proxy):
    s = requests.Session()
    s.trust_env = False
    try:
        t = time.time()
        r = s.request(METHOD, TARGET, data=BODY, headers=HDRS,
                      proxies={'http': proxy, 'https': proxy},
                      timeout=(3.5, TIMEOUT), verify=False, allow_redirects=False)
        ms = int((time.time() - t) * 1000)
        if r.status_code != 200:
            return {'p': proxy, 'st': 'http_bad', 'code': r.status_code, 'ms': ms}
        # target bodies often carry a UTF-8 BOM -> r.json() raises, decode utf-8-sig
        try:
            j = json.loads(r.content.decode('utf-8-sig', errors='replace').strip())
        except Exception:
            return {'p': proxy, 'st': 'nonjson', 'ms': ms, 'snip': r.text[:80]}
        if isinstance(j, dict) and FIELD in j:
            return {'p': proxy, 'st': 'ok', 'ms': ms, 'body': str(j)[:120]}
        return {'p': proxy, 'st': 'nonjson', 'ms': ms}
    except Exception as e:
        return {'p': proxy, 'st': 'err', 'e': type(e).__name__}
    finally:
        s.close()


def worker(q):
    global done
    while True:
        try:
            proxy = q.get_nowait()
        except queue.Empty:
            return
        while loadavg() > LOADCAP:
            time.sleep(2)
        res = probe(proxy)
        with lock:
            done += 1
            stats[res['st']] = stats.get(res['st'], 0) + 1
            with open(LEDGER, 'a') as f:
                f.write(json.dumps(res) + '\n')
            if res['st'] == 'ok':
                with open(ALIVE, 'a') as f:
                    f.write(json.dumps(res) + '\n')
            if done % 2000 == 0:
                el = time.time() - t0
                print(f'[{done}] {done/el:.1f}/s ok={stats["ok"]} err={stats["err"]} '
                      f'nonjson={stats["nonjson"]} load={loadavg():.1f}', flush=True)
        q.task_done()


def main():
    cands = [l.strip() for l in open(CAND) if l.strip() and not l.startswith('#')]
    seen = set()
    for f in (LEDGER, ALIVE):
        if os.path.exists(f):
            for l in open(f):
                try:
                    seen.add(json.loads(l)['p'])
                except Exception:
                    pass
    todo = [c for c in cands if c not in seen]
    random.shuffle(todo)
    print(f'candidates={len(cands)} already={len(cands)-len(todo)} todo={len(todo)}', flush=True)
    q = queue.Queue()
    for c in todo:
        q.put(c)
    th = [threading.Thread(target=worker, args=(q,), daemon=True) for _ in range(WORKERS)]
    for t in th:
        t.start()
    for t in th:
        t.join()
    el = time.time() - t0
    print(f'DONE {done} in {el:.0f}s => {done/max(el,1):.1f}/s | {stats}', flush=True)


if __name__ == '__main__':
    main()

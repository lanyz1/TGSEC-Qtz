#!/usr/bin/env python3
"""TLS MITM gate: is this proxy intercepting TLS, or reaching the real certificate?

Fast free proxies frequently terminate TLS and re-sign with their own CA: they 'work'
under verify=False while controlling every byte of your oracle. Run this BEFORE
trusting any proxy for collection.

  ok_now    >=4/6 handshakes validate      -> safe to trust answers
  cert_mitm every attempt dies with SSLError -> ban it
  conn_fail can't connect

IN=alive.jsonl TARGET=https://host/api N=6 PAR=12 python3 proxy_tls_gate.py
"""
import os, json, time
import requests
from concurrent.futures import ThreadPoolExecutor

IN = os.environ.get('IN', 'alive.jsonl')
OUT = os.environ.get('OUT', 'tls_gate.json')
TARGET = os.environ['TARGET']
BODY = os.environ.get('BODY', '{"phone":"13946560001"}')
N = int(os.environ.get('N', '6'))
PAR = int(os.environ.get('PAR', '12'))
MIN_RPS = float(os.environ.get('MIN_RPS', '0'))
HDRS = {'User-Agent': 'Mozilla/5.0 (Linux; Android 13) Chrome/120.0 Mobile Safari/537.36',
        'Content-Type': 'application/json'}


def targets():
    rows = [json.loads(l) for l in open(IN) if l.strip()]
    urls = []
    for r in rows:
        u = r.get('proxy') or r.get('p') or r.get('url')
        if not u:
            continue
        if r.get('rps') is not None and r['rps'] < MIN_RPS:
            continue
        urls.append(u)
    return sorted(set(urls))


def check(url):
    ok = ssl_err = conn_err = 0
    for _ in range(N):
        s = requests.Session()
        s.trust_env = False
        try:
            r = s.post(TARGET, data=BODY, headers=HDRS,
                       proxies={'http': url, 'https': url}, timeout=(3.5, 8),
                       verify=True, allow_redirects=False)   # <- the whole point
            if r.status_code == 200:
                try:
                    j = json.loads(r.content.decode('utf-8-sig', errors='replace').strip())
                    if isinstance(j, dict):
                        ok += 1
                except Exception:
                    pass
        except requests.exceptions.SSLError:
            ssl_err += 1
        except Exception:
            conn_err += 1
        finally:
            s.close()
    verdict = 'ok_now' if ok >= 4 else ('cert_mitm' if ssl_err >= max(1, N - 2) else 'conn_fail')
    return url, {'ok': ok, 'n': N, 'ssl_err': ssl_err, 'conn_err': conn_err, 'verdict': verdict}


def main():
    urls = targets()
    print(f'TLS gate {len(urls)} proxies N={N} PAR={PAR} verify=True', flush=True)
    res, t0 = {}, time.time()
    with ThreadPoolExecutor(PAR) as ex:
        for i, (u, v) in enumerate(ex.map(check, urls), 1):
            res[u] = v
            if i % 25 == 0:
                clean = sum(1 for x in res.values() if x['verdict'] == 'ok_now')
                mitm = sum(1 for x in res.values() if x['verdict'] == 'cert_mitm')
                print(f'[{i}/{len(urls)}] clean={clean} mitm={mitm} {time.time()-t0:.0f}s', flush=True)
    json.dump(res, open(OUT, 'w'), indent=1)
    c = {}
    for v in res.values():
        c[v['verdict']] = c.get(v['verdict'], 0) + 1
    print('verdicts', c, '->', OUT, flush=True)


if __name__ == '__main__':
    main()

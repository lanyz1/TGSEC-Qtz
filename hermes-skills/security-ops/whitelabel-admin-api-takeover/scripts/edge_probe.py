#!/usr/bin/env python3
"""Probe each edge host in a domain pool for HTTP method support + IP-gate behavior.

Usage:
  python3 edge_probe.py https://api.a.com https://api.b.com ...
  python3 edge_probe.py --rate https://api.a.com 100

POST uses a throwaway random username, so no real account is touched.
"""
import sys, time, json, random, string
import requests, urllib3
urllib3.disable_warnings()

UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/131.0 Safari/537.36'
H = {'Accept': 'application/json', 'Content-Type': 'application/json', 'User-Agent': UA}


def rand_user():
    return 'zz_' + ''.join(random.choice(string.ascii_lowercase) for _ in range(10))


def classify(txt, code):
    if not txt or code in (405, 502, 503, 504):
        return 'NOFORWARD'
    if '禁止访问' in txt:
        return 'IPBAN'
    if txt.lstrip().startswith('{') or '"status_code"' in txt:
        return 'PASS'
    return 'ODD'


def probe(host):
    host = host.rstrip('/')
    out = {'host': host}
    try:
        r = requests.get(host + '/api/admin/public-config', headers=H, timeout=10, verify=False)
        out['get'] = r.status_code
        try:
            d = r.json().get('data') or {}
            out['site'] = d.get('site_name')
            out['ver'] = d.get('app_version')
        except Exception:
            pass
    except Exception as e:
        out['get'] = 'ERR:' + type(e).__name__
    try:
        r = requests.post(host + '/api/admin/auth/login',
                          json={'username': rand_user(), 'password': 'zz_not_real_9f2'},
                          headers=H, timeout=10, verify=False)
        out['post'] = r.status_code
        out['post_class'] = classify(r.text, r.status_code)
        if out['post_class'] == 'IPBAN':
            out['app_sees'] = r.text[:160]
    except Exception as e:
        out['post'] = 'ERR:' + type(e).__name__
    return out


def rate(host, n=100):
    host = host.rstrip('/')
    t0 = time.time()
    ok = 0
    for i in range(n):
        try:
            r = requests.post(host + '/api/admin/auth/login',
                              json={'username': rand_user(), 'password': 'zz_%d' % i},
                              headers=H, timeout=8, verify=False)
            if r.text.lstrip().startswith('{'):
                ok += 1
        except Exception:
            pass
    dt = time.time() - t0 or 1e-9
    print('rate %s: %d/%d real in %.1fs -> %.1f/s' % (host, ok, n, dt, ok / dt))


if __name__ == '__main__':
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    if '--rate' in sys.argv:
        host = args[0]
        n = int(args[1]) if len(args) > 1 else 100
        rate(host, n)
    else:
        for h in args:
            print(json.dumps(probe(h), ensure_ascii=False), flush=True)

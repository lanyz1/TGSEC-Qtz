#!/usr/bin/env python3
"""Build a tiered pool JSON + markdown table from bench rounds + TLS verdicts.

BENCH=benchA.jsonl,benchD.jsonl   newest last wins for rps/fail
TLS=tls_gate.json                {url: {ok,n,verdict}}

Tiers: primary (rps>=MIN_PRIMARY & fail<=0.2 & TLS ok) / backup / slow /
       unverified / mitm (banned) / dead.

Note the explicit None checks: 0.0 is a legal fail_rate, and `(x or 1) <= 0.2`
silently turns a perfect 0% into 100%.
"""
import json, os, time

BENCH = [x.strip() for x in os.environ.get('BENCH', 'benchD.jsonl').split(',') if x.strip()]
TLSF = os.environ.get('TLS', 'tls_gate.json')
POOL = os.environ.get('POOL', 'proxy_pool.json')
MIN_PRIMARY = float(os.environ.get('MIN_PRIMARY', '5'))
MIN_BACKUP = float(os.environ.get('MIN_BACKUP', '3'))
now = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())

latest = {}
for f in BENCH:
    if not os.path.exists(f):
        print('skip', f)
        continue
    n = 0
    for l in open(f):
        try:
            r = json.loads(l)
        except Exception:
            continue
        u = r.get('proxy') or r.get('p') or r.get('url')
        if u:
            r['url'] = u
            latest[u] = r
            n += 1
    print(f'{f}: {n}')

tls = json.load(open(TLSF)) if os.path.exists(TLSF) else {}

proxies = []
for u, r in latest.items():
    v = tls.get(u, {})
    verdict = v.get('verdict', 'unknown')
    rps = r.get('rps')
    rps = 0.0 if rps is None else float(rps)
    fail = r.get('fail_rate')
    fail = 1.0 if fail is None else float(fail)
    ok_n = r.get('ok') or 0
    if not ok_n:
        tier = 'dead'
    elif verdict == 'cert_mitm':
        tier = 'mitm'
    elif verdict != 'ok_now':
        tier = 'unverified'
    elif rps >= MIN_PRIMARY and fail <= 0.2:
        tier = 'primary'
    elif rps >= MIN_BACKUP and fail <= 0.35:
        tier = 'backup'
    else:
        tier = 'slow'
    proxies.append({'url': u, 'rps': round(rps, 2), 'fail_rate': fail,
                    'p50_ms': r.get('p50_ms'), 'p90_ms': r.get('p90_ms'),
                    'n': r.get('n'), 'conc': r.get('conc'), 'ok': ok_n,
                    'tls_verdict': verdict, 'tls_ok': v.get('ok'),
                    'tier': tier, 'bench_at': now})

order = {'primary': 0, 'backup': 1, 'slow': 2, 'unverified': 3, 'mitm': 4, 'dead': 5}
proxies.sort(key=lambda p: (order[p['tier']], -p['rps']))
d = {
    'generated_at': now,
    'bench_rounds': BENCH,
    'counts': {t: sum(1 for p in proxies if p['tier'] == t) for t in order},
    'capacity_rps_primary': round(sum(p['rps'] for p in proxies if p['tier'] == 'primary'), 1),
    'capacity_rps_usable': round(sum(p['rps'] for p in proxies if p['tier'] in ('primary', 'backup')), 1),
    'proxies': proxies,
    'recommended_urls': [p['url'] for p in proxies if p['tier'] in ('primary', 'backup')],
}
json.dump(d, open(POOL, 'w'), ensure_ascii=False, indent=1)

lab = {'primary': '主用', 'backup': '备用', 'slow': '慢/不稳',
       'unverified': 'TLS未验', 'mitm': '禁用·MITM', 'dead': '失效'}
rows = ['| # | 协议://ip:port | req/s | 失败率 | p50 | TLS | 档 |',
        '|---|---|---|---|---|---|---|']
for i, p in enumerate(proxies[:300], 1):
    t = '✓' if p['tls_verdict'] == 'ok_now' else ('✗MITM' if p['tls_verdict'] == 'cert_mitm' else '—')
    rows.append(f"| {i} | `{p['url']}` | {p['rps']:.1f} | {p['fail_rate']*100:.0f}% | "
                f"{p['p50_ms']} ms | {t} | {lab[p['tier']]} |")
open('table.md', 'w').write('\n'.join(rows) + '\n')
print('counts', d['counts'], '| cap primary', d['capacity_rps_primary'],
      '| usable', d['capacity_rps_usable'])

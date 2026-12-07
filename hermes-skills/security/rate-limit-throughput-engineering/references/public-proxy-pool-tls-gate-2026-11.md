# Public proxy pool build + TLS-MITM gate (2026-11, xx7 `check_phone`)

Target: `POST https://<host>/api/index/check_phone` with `{"phone":"<11 digits>"}`.
Direct exit measured **5.25 req/s**. Goal: multiply egress so a phone sweep stops being IP-bound.

## Funnel (what 176k candidates actually yield)

| Stage | Count | Note |
|---|---|---|
| raw lines from 38 public sources | 261,907 | proxifly / monosans / TheSpeedX / proxyscrape / proxy-list.download / hideip.me / proxyspace / prxchk / roosterkid / mmpx12 / ErcinDedeoglu / MuRongPIG / 89ip / 66ip / kuaidaili |
| dedupe → http + socks5 | **176,076** | socks4 dropped by the merge script (457 only — recover separately) |
| 5 s liveness probe | 176,076 → **2,123 alive** | **1.21%**; 172,050 `err`, 78 `http_bad`, 101 `nonjson` |
| throughput bench (30 req @ conc 8) | 1,496 benched → 266 ≥3 rps | probe+bench overlapped, so numbers are conservative |
| TLS gate (`verify=True`, 6 handshakes) | 275 sent → 124 clean / 44 MITM / 107 conn_fail | |
| low-concurrency re-test of conn_fail | 67 → 18 clean / 14 MITM / 35 dead | |
| **deliverable** | **142 clean** (122 primary ≥5 rps + 17 backup) | peak-sum **973 req/s** |

Wall clock: probe 44 min at 65.5 probes/s with 260 workers; gate 5.7 min at 12 parallel.

## The finding that matters: 21% of the pool intercepts TLS

58 / 275. They returned `HTTP 200` with a body that parses as the target's own JSON, at **8–11 req/s** —
the top of the unverified table. Every handshake failed `verify=True` with an SSL/cert error.

Consequences:

- `verify=False` turns the *fastest* tier of a public pool into an adversary that reads and rewrites answers.
  On a phone-existence oracle that silently inverts and fabricates results.
- They cluster on US residential SOCKS5 `:4145` / `:1081` blocks (Cox / Performive / PacketExchange).
  Seeing a suspiciously fast `:4145` exit should trigger the gate, not joy.
- The old 18-proxy pool also contained 11 MITM entries that had been ranked primary in an earlier
  `verify=False` round.

Gate implementation:

```python
for _ in range(6):
    try:
        r = s.post(URL, proxies={'http':u,'https':u}, verify=True, timeout=(3.5,8))
        if r.status_code == 200 and 'code' in json.loads(r.content.decode('utf-8-sig')): ok += 1
    except requests.exceptions.SSLError: ssl_err += 1
verdict = 'ok_now' if ok >= 4 else ('cert_mitm' if ssl_err >= 4 else 'conn_fail')
```

## Tiering bug that shipped bad data

```python
if not live:            tier='dead'
elif verdict=='cert_mitm': tier='mitm'
elif verdict=='unknown':   tier='unverified'
elif rps>=5 ...:           tier='primary'      # ← conn_fail falls through here
```

Result: **35 unreachable proxies** in `primary`, capacity inflated. Fix is an exhaustive branch
(`verdict != 'ok_now'` → `tls_fail`/`unverified`) plus a post-build assertion:
`assert not [p for p in usable if p['tls_verdict'] != 'ok_now']`.

## Other traps, measured

- **BOM**: body starts `\ufeff`, so `r.json()` raises `ValueError` and a working exit looks dead.
  `r.content.decode('utf-8-sig')` is mandatory. Cost: a whole first pass reported 10 alive out of 300.
- **Ledger**: the first probe script persisted only `ok` rows, so a restart re-probed every dead candidate.
  `tested.jsonl` (all verdicts) as the resume source is what makes 176k tractable in chunks.
- **Probe vs bench overlap**: 260-worker discovery + 80-worker bench halved per-proxy rps; publish the two
  numbers separately (973 summed peak vs 34 end-to-end on 24 proxies — local process was the ceiling).
- **Flapping**: 8/8 failures → 4/5 success one minute later; a fresh 13-primary pool lost ~35% capacity in
  23 minutes. Never retire on a single round; never size an ETA on the best batch.
- **`pkill -f <script>.py` kills the shell running it** (the pattern matches its own `bash -c` line) —
  `exit_code=-15`, and you lose the command's output. Kill by exact PID.

## Delivery shape

- `proxy_pool.json`: `recommended_urls` (clean only), per-entry `rps` / `fail_rate` / `p50_ms` /
  `tls_verdict` / `tls_verify_ok` / geo, plus `counts` and `capacity_rps_primary`.
- Rotating client: one `Session` per exit, N workers per exit, **retire after 3 consecutive failures**,
  `verify=True` always, `allow_redirects=False`.
- Re-verify script before every run (`verify_pool.py N CONC`) — liveness criterion must be success-rate
  based, not rps-based, or small-N runs report 0/18 alive.
- Quote both numbers to the operator: per-proxy peak-sum (capacity) and end-to-end QPS (what the harness
  actually delivers), because the gap is the local process, not the exits.

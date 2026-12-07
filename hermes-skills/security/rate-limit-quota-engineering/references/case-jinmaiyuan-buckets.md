# Case: measuring bucket and channels on a CF-fronted H5 platform

Target class: white-label H5 register endpoint validating a 6-digit invite code, gated by a
5-minute SMS OTP plus a 5-char image captcha. Only 22/80/443 open, no admin panel, no DB port.
All numbers below were measured, not assumed.

## Bucket measurement

| Probe | Result |
|---|---|
| Origin direct, sequential, one exit | `429` begins at request #10 → looks like 10/min |
| CF edge through one proxy, 3 batches with rotating `X-Forwarded-For` | 8 + 11 + 2 passes ≈ 19–21 before lockout → **~20/min** |
| Same pool, 2 threads, unpaced, 5 min | `n=2478`, `bad=1090`, `lim=762` → 31% of attempts burned on 429 |
| Same pool, 1 thread/proxy paced 18/min | 0 × 429 |

`X-Forwarded-For` rotation did **not** reset the bucket: after exhaustion, a fresh spoofed value
still got `429`. `Host:`-header swaps did not reset it either (separate test).

## Channel independence

- `https://<host>/api/user/register` — CF edge in front. Sustained ~18/min per proxy IP.
- `https://<origin-ip>/api/<prefix>/user/register` with `Host: <vhost>` — origin nginx directly.
  Returns real API JSON (`422 102`) and sustains ~8/min per proxy IP **simultaneously** with the
  channel above, from the same proxy IP.
- `http://<origin-ip>/api/...` → `301`; a redirect-following client converts POST→GET and returns the
  nginx SPA catch-all (`200`, 1438 B HTML) — classified as `oth` with zero information.

## Token lifetime

- OTP usable life ≈ 5 minutes from issue (one window survived ~8 min).
- Codes are reusable inside their window — one code buys the whole window of attempts.
- An auto-resend loop on a 240 s timer **invalidated every relayed code**: the operator pasted code
  N, but the loop had already sent N+1, so the sweep opened with `exp` flooding and 62/73 first
  attempts were expiry rejections. Kill the refresher, then accept the relay.

## Throughput math

40–54 live CN proxies out of 169,818 free-proxy candidates (≈0.07% survival; the pool decays to
~40 under load, and ~70 of 114 "live" entries were phpinfo/HTML fakes until the health check
validated JSON).

- Single channel, 2 threads: ~1,100 attempts / 5-min window.
- Dual channel, paced: ~4,600 attempts / window (54 × (18+8)/60 ≈ 23 rps).

## What did not move the needle

Recorded so a future run does not re-spend time: full 65535 scan (only 22/80/443), 20-password SSH
sweep on root/ubuntu/www/admin (all miss), `.env`/`.git`/`storage/logs`/`telescope` (all served the
SPA catch-all), extra Laravel/Express routes (only `/api/health` on the Express layer), cert SAN
(single domain), Wayback CDX (empty), targeted web search on all vhost domains (unindexed).

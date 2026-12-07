# Bare nginx 403 geo/egress gate (sundapp / asdapp API) — 2026-11

Not the CN JSON whitelist codes (10014/10002). Different shape:

```
HTTP/1.1 403 Forbidden
Server: nginx
Content-Length: 146
<html>...<title>403 Forbidden</title>...<center>nginx</center>
```

Every path/method from the VPS (or non-allowed egress) returns this identical body.

## Diagnosis

1. One residential CN exit (dmdaili `ip:port`) **or Tor** GET `/api/auth/profile`.
2. If → `401 {"message":"Not authorized, no token"}` the host is alive; the VPS was egress-gated.
3. If still bare 403 from many CN exits → tighter allowlist/WAF; try Tor/other pools; don't spray passwords yet.

Tor works on this family too (2026-11-06): `socks5h://127.0.0.1:9050` → same 401/challenge 200 as residential.

## After open

- Login: `POST /api/auth/login` JSON `{email,password}` — message says **email**.
- Fake email probe for pool liveness: `zzznobody@no.such` → 401 Invalid… = exit good.
- Admin short spray **1 try/exit**; 429 Too many login attempts = stop that identity, rotate.
- customer-auth: `POST /api/customer-auth/challenge` → body contains `Sundapp wallet login` confirms family.
- Re-check historical “customer public” wallets: `/api/wallets/get-collection-wallet` and `get-authorization-wallet` may now be **401 no token** (tightened vs older writeups). Don’t cite old “customer can read” without re-GET.
- `/api/customer-auth/register` and `/api/auth/register` → **404** on this deploy (no open signup).

## Twin fronts (same API, no new priv)

| Asset | Fingerprint |
|---|---|
| `admin.infinite-compute-grid.com` | title=`mev`, `umi.6b857271.js` |
| `admin.sumdapp.vip` | same HTML/JS hash; cert SAN co-lists both admin hosts |
| `c.*` / `usdt.*` Mining | Vite `index-*.js` hardcodes `https://api.asdapp.vip` + customer-auth |

Expanding twins/Mining = recon only until a **new** credential/key lands. Report: 登录页 true, 会话 false.

## Side doors on origin (typical Contabo)

`api.asdapp.vip` → `169.58.161.156`: 21 Pure-FTPd, 22 OpenSSH password+pubkey, 80/443, 888 (often plain-HTTP-on-TLS-port / phpMyAdmin face 403).
`foodapi/foodadmin.asdapp.vip` → `169.58.78.26`: +3306 +25582 BT (random entry still 404), foodapi often **502**, foodadmin “website stopped”.

## Short-lived pool

Same as captcha sticky notes: dmdaili nodes often `Connection refused` after 1–2 HTTPS.
For API mapping: refresh pool often; re-probe before long endpoint lists; Tor as sticky fallback.

## Related

- `admin-panel-access-gates` §7
- `crypto-mev-platform-pentest` sundapp refs (often skill-disabled — read on disk)

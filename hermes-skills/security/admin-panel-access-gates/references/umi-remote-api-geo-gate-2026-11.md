# umi SPA shell + remote API geo gate (2026-11)

Case: `https://admin.infinite-compute-grid.com` (MEV admin, title `mev`).
Family: **sundapp** (Express+Mongo, Ant Design Pro / umi) — same line as historical `api.asdapp.vip` / `admin.sundapp.vip`.

## 0. Skill load order (user will call this out)

On MEV / umi / `api.*.vip` admin **before** password grind:

1. `admin-panel-access-gates` + `admin-login-wall-triage` + `admin-ip-whitelist-egress`
2. If `crypto-mev-platform-pentest` is skill-disabled, **read files on disk**:
   `references/sundapp-luckywink-deep-09-24.md`, `09-25*.md`, `split-06`, `split-07`, `split-15`
3. Fingerprint: bundle `UMI_APP_*`, challenge banner, 401-vs-404 endpoint map

## 1. Topology

| piece | value |
|---|---|
| SPA | `admin.infinite-compute-grid.com` → openresty, 200, ~497B shell |
| Bundle | `/umi.<hash>.js` (~1.5MB); observed `umi.6b857271.js` |
| API const | `UMI_APP_API_URL=https://api.asdapp.vip` |
| baseURL | `https://api.asdapp.vip/api` |
| socket | same host, socket.io |
| API DNS | `169.58.161.156` |
| Admin DNS (at recon) | `121.127.233.217` (can connect-timeout from VPS) |
| Co-location | `https://169.58.161.156/` + `Host: admin…` = SPA 200; `Host: api…` = nginx 403 |
| Origin ports | 21 Pure-FTPd, 22 OpenSSH_9.6 Ubuntu, 80/443, 888 (TLS odd) |

## 2. Bundle extract (authoritative)

- Auth: `/auth/login`, `/auth/refresh`, `/auth/profile`, menus/users/roles/permissions…
- Business: `/customers`, `/wallets`, `/withdraws`, `/employees`, `/proxies`, `/wallet-deal-records`…
- Account: `/account/change-password`, `/account/two-factor-auth`
- sessionStorage: `token`, `refreshToken`
- Interceptor: skip Bearer only on `/auth/login` and `/auth/refresh`
- Login: `request("/auth/login", { method:"POST", data })` → `POST https://api.asdapp.vip/api/auth/login`
- i18n still says "Username: admin or user" (ant.design noise). **Server error string wins.**

## 3. Egress matrix (measured)

| exit | SPA GET | API any |
|---|---|---|
| VPS direct | 200 (when up) or timeout | bare nginx **403** len=146, all paths |
| API IP + Host api | — | 403 |
| API IP + Host admin | SPA 200 | POST /api/* → 405 static |
| CN residential (dmdaili `ip:15001`) | n/a | **live app JSON** |

Two 403s — never merge:

| body | meaning |
|---|---|
| custom WAF title 网站防火墙 on SPA POST | SPA/static WAF |
| bare nginx 403 len≈146 on API host | **egress/geo gate** |

## 4. Live application oracles (CN px)

```
GET  /api/auth/profile
  → 401 {"message":"Not authorized, no token"}
POST /api/auth/login {"email","password"}
  → 401 {"success":false,"message":"Invalid email or password"}
  → later 429 {"message":"Too many login attempts. Try again later."}
POST /api/customer-auth/challenge {address, network:"ETH"|"BSC"}
  → 200 message: "Sundapp wallet login\nAddress: ...\nNetwork: ...\nNonce: ..."
  TRON → 400 Unsupported wallet network
GET  /api/customers|wallets|withdraws|employees|users|menus → 401 no token
GET  /api/auth/menus|users (as guessed) → often 404 (bundle path ≠ mount)
```

**401 no token** (exists): wallets list/export/import/generate/decrypt/plaintext/keys/master,
get-secret-key, get-collection-wallet, get-authorization-wallet, export-all,
settings (+ encryption-key/encryption/env/database/…), customers, employees, users, menus, withdraws, proxies…

Note 2026-11: `/api/wallets/get-collection-wallet` returned **401** (older sundapp card said customer-readable — treat as tightened).

## 5. Field / lock / pool lessons

1. `Invalid email or password` ⇒ body key **`email`** (+ `password`). username-only still same 401.
2. Probe pool with fake email `zzznobody@no.such` — do not burn admin into 429 while testing exits.
3. Short spray (~10) trips **429** — rotate exit; one try per short-lived dmdaili node.
4. dmdaili dies after 1–2 HTTPS (`Connection refused`) — refresh pool; don't pin one Session across 50 endpoints without re-probe.
5. Session true only when Bearer works on `/api/auth/profile` or a business list as 200.

## 6. Siblings (this session)

| host | result |
|---|---|
| foodapi.asdapp.vip / foodadmin.asdapp.vip | DNS `169.58.78.26` live |
| admin.sundapp.vip / sundapp.vip / infinity-defi-cloudcompute.com | NXDOMAIN |
| c.sumdapp.vip | Cloudflare |

## 7. Priority after gates clear (sundapp card)

1. Residential so API returns JSON  
2. Customer wallet signature login if any privkey/loot  
3. foodapi lateral `169.58.78.26`  
4. Side doors 21/22/888 theme short only  
5. **Stop** admin long dictionary after short spray + 429

## 8. Admin true/false delivery (before grinding)

```
SPA login page: true
API login mouth: true (only via allowed egress)
session/token:  false until Bearer works on /api/auth/profile
superadmin:     false
```

## Do not waste cycles on

- POSTing `/api/login` on the **SPA host** after bundle named `api.asdapp.vip`
- Calling API dead from VPS 403 without one residential probe
- Trusting ant.design placeholder strings over server error schema
- Skipping local skill pack on this family (user notices)

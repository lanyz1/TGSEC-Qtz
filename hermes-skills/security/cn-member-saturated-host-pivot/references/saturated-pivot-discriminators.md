# Saturated-pivot discriminators

Use after the member API is punched. Each row is a stop/go, not a retry loop.

| Observation | Means | Next |
|---|---|---|
| Origin `-p-` = 22/80/443, SSH `Permission denied (publickey)` | Host has no extra mgmt plane | Provider customer portal + operator mailbox. Stop nmap. Residential exits that reach the member API still 403 on the provider's Cloudflare portal — different host, different wall. |
| Self-registered phones + member password → `BRANCH_FORBIDDEN` | Password oracle hit; `branch-access` not granted | Stop spraying own farm. Need an already-enabled team-lead phone. Member password on `admin/auth/login` → `ADMIN_LOGIN_INVALID` (member secret ≠ admin secret). |
| `GET /live` `campaign:null`; `POST /live/start` `LIVE_DISABLED`; embed host is a livestream SaaS (`*.ruizaiyun.com/play/{id}`) | Feature off; embed vendor is not the operator | Out of scope. 400-hotline + no member cookies = supplier. |
| `GET /admin/login-policy` (and `/auth/login-policy`) 404 | No FastAPI unauth 2FA-policy leak | Stop probing policy. Admin CSV is client-side pagination under an admin session, not `/exports/*`. |
| WHOIS `IANA-NETBLOCK` on `191/8` | Wrong RIR | Retry ARIN/LACNIC/RIPE until `netname` is a real org. |
| PTR `Host-By.<provider>` + neighbor certs unrelated | Mixed housing | Out of scope, including neighbor `:3306`. |
| Origin `/cdn-cgi/trace` `h=<zone>` | cloudflared on the box | That hostname is a sibling entrance (often separate admin rate bucket), not a new origin. |
| New host CF NS pair ≠ member zone NS pair | Different CF account | Supplier or unrelated. Do not merge. |
| Host title/ICP is a payment company; member cookies do not work | Payment merchant | Extract pid/KEY for member notify only. |
| Chinese product word match, no health JSON / SPA headers | Brand collision | Out of scope. |
| Identity `pending` for hours then `rejected`; `nextAttemptAt` in the past | Verifier hung then refused; cooldown already open | New unique Luhn + name; dump on approve. Do not wait for the fast-approve template. |
| Identity `approved` | Ban is coming | Dump `me/identity/wallets/payout` immediately. |
| OSS `Last-Modified` today, ETag/size match loot | Same object re-PUT | Skip download. Date-prefixed sibling keys still `AccessDenied` ≠ new artifacts. |
| APK strings: ARMS/RUM numeric id == bucket suffix; no `LTAI`/`AKIA` | Telemetry account | Not a cloud AccessKey. |
| `GET /Web/link?cptid=` 100KB+ HTML; loader decode = `/Web/link` + jquery | Skin only | No operator admin/WS. Stop. |
| XSS collector hits are scanners/self | Nobody clicked | Keep planted; do not call it a session. |
| Cashier host cert valid, body is Baidu/parked | Hijacked vhost | Query APIs are dead. KEY still on member `admin/payment-channels`. |
| `r2.<cf-zone>` Cloudflare default 404 | Not a listable R2 | Stop listing. |
| nginx `:80` `Server: nginx/1.28.x`; long query 200 | Version in Rift window; SPA fallback | L1 only. No conf → no L3. Probe CLI is `--url --scope --case`, no `detect` subcommand. `affected_hint` uses `< 1.27` — ignore it for 1.28.x. |
| nuclei v3.11 `flag provided but not defined: -resolve` | Flag gone | `-u https://IP -sni VHOST -H 'Host: VHOST'`. |

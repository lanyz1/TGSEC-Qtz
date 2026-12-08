---
name: admin-panel-login-gate-analysis
aliases: ["后台密码怎么试都不对", "登录口爆破没结果", "后台登录逻辑怎么绕", "账号密码都对还是进不去", "登录报错但不锁"]
description: Use when an admin panel login resists passwords.
---

# Admin panel login gate analysis

Use before spending login attempts on a hardened admin panel. The order of checks, the attempt budget, and the lock semantics decide whether a brute is viable at all.

## 参考文件

本卡内容在 `references/`，共 1 件：

- `references/ga-oracle.md`（905B）— FastAdmin GA oracle (single request, no lock)

## Procedure

1. **Find the real gate.**
   - Request the login page with and without candidate allowlist headers (`X-Forwarded-For`, `X-Real-IP`, `Host`). A 403 → 200 flip proves a header allowlist, not an IP ban.
   - Mine config leaks, debug pages, and error pages for the allowed value.
   - A host-based firewall/ICP block in front of the panel often skips requests with **HTTP/1.0 and no `Host` header**; once a TCP connection passes, later requests on the same socket also pass. Reuse one socket for the login loop — this can turn a 0.02/s login rate into 7+/s.

2. **Map the check order** with deliberately invalid values:
   - Send a random GA/TOTP code with a 1-character password. If the response is a password-length validation error, the GA check passed and sits ahead of the password. If it is a GA error, GA is first.
   - A username oracle only exists for accounts that skip the earlier checks (an exact-match GA-exempt username, e.g. lowercase `root`).

3. **Use a safe oracle.** A request that fails a *validation* after the target check (1-char password → length validation) returns before the credential check, so it does not increment `loginfailure` and does not consume the password budget. Use it to test GA codes and headers without burning attempts.

4. **Compute the attempt budget** from the app's settings (`ip_login_nums`, the `loginfailure` threshold). It is often 5, not 10. Order the 5 passwords by probability; the database/bootstrap password outranks generic defaults.

5. **Lock semantics.** Account-level, 24h from the last failure; a failure while locked usually does not write; captcha/GA failures do not count. Never probe a known-locked account.

6. **keeplogin.** FastAdmin requires `fa_admin.token` (a UUID reset on each login) plus `config('token.key')`; the password salt is not involved. Brute is a dead end unless the token column leaks.

7. **Rate.** Measure with 40 concurrent threads, not one connection. A 6-digit GA space at ~195 rps is ~1.5 h expected; below ~10 rps it is effectively dead.

## Pitfalls

- **源站直连打登录：先做 Origin 差分，否则整批 403 白跑。** 实测：源站 IP + SNI=relay-origin 打 `/api/v1/admin/auth/login`，带 `Origin`（<目标>/relay/main/null 全试）→ `403 ADMIN_ORIGIN_INVALID「不允许跨站后台操作」`；**完全不带 Origin 头 → 401 凭证错误，登录逻辑真的执行**。该实现把「Origin 缺失」当放行。爆破前先两发定基（带/不带 Origin），403 批次一律作废重跑。
- **限流窗口按出口实测，别套通用阈值。** 同一目标：边缘 ~200 次/5 分钟、源站直连 ~30 次/5 分钟，超了全 `429 ADMIN_RATE_LIMITED「验证次数过多，请 5 分钟后重试」`；`X-Forwarded-For`/`X-Real-IP` 轮换**无效**（按真实 IP 计）；Tor 可续但每请求 2s+ 且电路复用仍会撞窗。先测「30 次内是否全 401」再定字典规模，否则 3000 组里 2900 组是 429 噪声。

- **Uniform error + constant latency = a pre-password gate, not a credential oracle.** If every username (including nonexistent ones) returns the identical error body and 5+ samples land within ~10 ms of each other, the request is rejected before the password comparison — no dictionary can ever succeed. Stop the brute and hunt the gate instead: IP allowlist, header/Host allowlist, or a permission annotation on the login route. RuoYi-class backends sometimes annotate `/api/login` with a permission check (uniform message like `暂无权限`) while the real login is the encrypted `/api/auth/login`.
- **Encrypted-envelope login needs the frontend's key, not a default.** RuoYi-Vue-Plus `/api/auth/login` wraps the body in RSA+AES with the operator's own public key; the shipped default key pairs fail with `Failed to decrypt request body` / `RSA key format is not supported`. The key is baked into the admin frontend build (`VITE_APP_RSA_PUBLIC_KEY`), so locating that frontend is the prerequisite — brute-forcing credentials without it is wasted effort.
- A correct-format wrong password at the wrong moment burns the budget; sequence matters.
- A GA hit does not imply a weak password — the 5 password attempts are the real gate.
- A 302 with an empty `Location` is not success; require a menu URL or a success JSON code.
- ASP.NET rejects `<`/`>` in form values with a 500; filter brute lists.
- If the login page echoes the client IP, suspect an IP-allowlist second factor before assuming a wrong password.
- `adminid`/`adminname` in a KYC record is the reviewer, not the account's privilege.
- **Origin allowlist and IP 429 are independent gates.** Sending `Origin`/`Referer` of an allowed frontend origin (sibling/white-label host mined from the admin bundle) against the origin IP can change `ADMIN_ORIGIN_INVALID` / a cross-origin reject into a credential error — the login handler ran. That flip does not lift a source-IP 429; `X-Forwarded-For` still does not count. After the origin bypass, spray still needs a clean egress, not more Origin variants.
- A member cookie/JWT on `/api/.../admin/*` returning `ADMIN_UNAUTHENTICATED` means a separate admin table, not a bad member token. Stop replaying member sessions at the panel.
- **Prove the gate is the credential, not the network, before spending a dictionary.** Replay the same wrong-password login from a second egress (Tor exit or overseas proxy). Identical body and timing = no IP allowlist and the handler really compares the password; a different body (403/block page/timeout) = network gate, fix that first. This also tells you whether a token obtained here would be usable from your egress.
- **Captcha-per-attempt logins cap the dictionary at the solver rate.** With one captcha per attempt the ceiling is the OCR throughput (~9/s with 8 workers on 8 cores), so 80k candidates ≈ 2.5 h. Once rockyou + CN top-10k + platform variants + a full 4-digit PIN all miss, the admin password is strong — stop widening the dictionary and move to a data plane (member API, object storage, KYC screenshots). Adding another wordlist only burns egress.
- **A hidden SPA login path is a route, not an API.** A random-prefixed path (e.g. `/JYQUs6iBoxZmm/login`) that 404s/405s on the API port but renders the SPA shell on the web port is just the frontend router. The real call is the UUID-prefixed login endpoint mined from the bundle; do not keep fuzzing the pretty path.
- **Rebuild the login contract from the bundle, not from the rendered form.** The JSON key may be `user_name` while the form field is `name`; sending the form key returns a `...字段不能为空` validation error instead of a credential error. Grep the auth chunk for the axios call (`post('/api/<uuid>/login', ...)`) and copy the exact keys.

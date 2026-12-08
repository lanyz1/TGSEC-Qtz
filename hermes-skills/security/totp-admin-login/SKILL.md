---
name: totp-admin-login
aliases: ["管理员登录卡在动态码", "六位动态码过不去", "后台二次验证挡路了"]
description: Use when an admin login is gated by TOTP/Google Auth.
---

# TOTP-gated admin login

Google Authenticator / TOTP on an admin login is not a hard stop. The gate is beatable when it sits **before** the captcha and is **global** (checked before the username lookup): the 10^6 code space can then be swept at request speed with no captcha cost and no per-account lockout. Confirm both properties before spending an hour on the sweep.

## 参考文件

本卡内容在 `references/`，共 1 件：

- `references/fastadmin-backend.md`（3.6K）— FastAdmin / ThinkPHP 5.0.x backend notes

## 1. Map the check order first

Send a wrong 6-digit `code` together with a deliberately short `password` (1-2 chars), then read the error:

- Wrong code on a **nonexistent** username still returns the GA error (`谷歌口令错误`, `Google code error`, `动态码错误`) -> the GA check is **global and pre-auth**. GA failures are not tied to any account, so no lockout accrues and one valid code works for every username.
- With a wrong code, a short password never produces a length error -> GA runs before the validator. Good: the GA stage needs no captcha and no valid password.
- Once a code is valid, the same request with a short password returns the password-length error (e.g. `密码长度不符合要求`), which is the cheapest **hit oracle**: any response that is not the GA error means the code was correct.
- If a captcha error (`验证码不能为空`) appears before any length/username error, the captcha sits ahead of the password; the password phase will need OCR.
- If real and nonexistent users give different GA errors, the check is per-user: failures may count toward that account's lockout. Do not sweep blindly.

## 2. Decide whether the 6-digit sweep pays

- Space = 1,000,000 codes rolling every 30 s. Guaranteeing a hit in one window needs >33k req/s; a sustained sweep relies on expected time = 1e6 / R seconds, and a hit in any window is enough. At 200-400 req/s expect roughly 40-90 minutes; +/-1-step acceptance (3 valid codes per 90 s) cuts that ~3x.
- Measure before committing: 20 independent sessions x 10 random codes, then 100 threads. If rps holds with no 429 / `wait` / lock / WAF block, the sweep is viable. A server with a per-request delay, per-IP ban, or account lock is a stop.
- **No captcha at the GA stage is the whole game.** If the captcha comes first, OCR caps throughput at tens of requests per second and the sweep no longer pays.

## 3. Run the sweep correctly

- One `requests.Session` per thread. PHP locks a session file per request, so concurrent requests on one PHPSESSID serialize and the rate collapses.
- Reuse the login page's `__token__` (CSRF) across many failed attempts; it is not consumed on GA failure. Rotate the session when a response looks like a token/session error (`令牌错误`) rather than a GA or password error.
- Stagger thread start (e.g. 10 ms x N) and reconnect on exceptions: 100-200 simultaneous cold session creations can kill every worker thread and the run exits with zero attempts.
- Treat any response that is neither the GA error nor a transport/token error as a hit, stop the sweep, and keep the code. The code is valid only for the current step (often +/-1), so the password phase must start immediately.

## 4. Act inside the TOTP window

On a hit, run both phases before the step rolls:

1. **Username enumeration** with a valid-length password and a solved captcha. Typical discriminators: `用户名不正确` / `用户不存在` = no such user; `密码不正确` / `密码错误` = username exists; a lock message = exists but locked; a `code:1` success JSON = logged in.
2. **Password dictionary on the confirmed username**, ~20 threads, captcha OCR behind a single lock (ddddocr is not reliably thread-safe). A 2,000-entry Chinese password list fits a 60-90 s window at 30-50 attempts/s. Put site-specific candidates first: DB password, Redis password, site name/version pinyin, admin nickname, common numeric patterns.

If the window closes before the dictionary finishes, the sweep must find another code; log each hit time and treat every hit as one more password batch.

## 5. Pitfalls that cost the most time

- **Display name is not the login name.** Nicknames shown in records (KYC audit `adminname`, admin logs) are often not the `username`. Enumerate usernames with a valid code instead of assuming.
- **The lock check runs before password verification.** Once the account is locked (`请于1天后再尝试登录`), even the correct password is refused; further attempts are wasted. After expiry a single wrong password refreshes the lock timestamp, so plan on **one real guess per day** unless the code explicitly resets the counter.
- **Do not schedule the retry at exactly +24 h from the first failure.** The lock is `now - logintime < 86400` and lock-check requests may refresh `logintime`; schedule >=24 h after the **last** request that touched the account, and verify the message before spending the daily guess.
- **Try `keeplogin` before waiting a day.** FastAdmin-style autologin cookie is `id|md5(password_hash . salt)`. When `salt` is empty this reduces to `md5(md5(md5(password)))`; test `keeplogin=<admin_id>|<hash>` against the dashboard and look for a 200 page without the login form. A non-empty salt makes this path dead in minutes - do not grind it.
- The sweep is useless when the target account skips GA (a developer backdoor whose username may be `root`); for that account the password and lockout are the only barriers.

Framework mechanics for FastAdmin / ThinkPHP 5.0.x (renamed admin entry + XFF ACL, lockout fields, LFI/upload/RCE status, token-scoped member API, post-auth user dump): see `references/fastadmin-backend.md`.

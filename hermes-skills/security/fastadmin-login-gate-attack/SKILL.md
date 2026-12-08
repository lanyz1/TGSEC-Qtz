---
name: fastadmin-login-gate-attack
aliases: ["fa后台登录框怎么破", "验证码绕不过去", "登录口爆破被封ip", "后台登录能撞库吗"]
description: "Use when attacking FastAdmin admin login gates."
---

# FastAdmin Admin Login Gate Attack

## When to use

A FastAdmin backend (login page with `name="__token__"`, 4-digit captcha, sometimes a custom `谷歌口令` field) sits between you and the data (`fa_user`, KYC records, exports). The entry file is renamed (`master.php`, `manage.php`, ...) and the panel is IP-gated.

## Step 1 — Reach the panel

- The gate often compares the client IP against `PHP_ADMIN_ALLOW_DOMAIN` values leaked by the ThinkPHP debug env. Send that value as `X-Forwarded-For` **and** `X-Real-IP`.
- If the exact IP is unknown or rejected, probe **neighbors in the same /24**. Whitelists are frequently prefix or CIDR checks (`169.40.80.1` and `.2` both passed; `.3` did not). A 200 with `name="__token__"` is a pass; a short 403 page is the ACL.
- Keep the host header matching the vhost that serves the panel.

## Step 2 — Determine GA scope with a zero-attempt oracle

The captcha validator runs before the custom GA check, and the GA check usually runs before the username lookup. Send **no captcha** and read the message:

| Response | Meaning |
|---|---|
| `谷歌口令错误` | Username is GA-enabled, or does not exist (unified message — no enumeration) |
| `验证码不能为空` (or other captcha error) | **GA is skipped for this username** — account exists and is GA-exempt |
| `请于1天后再尝试登录` | GA-exempt account, currently locked |

This request does **not** submit a password, so it does not increment `loginfailure`. Always include a fresh `__token__` from the login page; omit only the captcha.

## Step 3 — Enumerate GA-exempt usernames

Run a short list through the oracle: `root`, `admin`, `administrator`, `system`, `test`, `ceshi`, `kefu`, `kf001`, `service`, `laicai`, `boss`, `gm`, `super`, `manager`, `houtai`, `guanli`, `运营`, `客服`, the site brand/pinyin, and `root` case variants.

- The exemption is a strict exact match on most installs: `root` skipped GA; `Root`/`ROOT`/`root ` did not (trailing space trims back to the exempt path).
- Expect exactly one backdoor account, typically `root`. If none is found, the GA gate is global and password attacks are pointless until the secret or a session is obtained.
- **GA-enabled accounts** are invisible to the zero-attempt oracle. To reach them, brute a 6-digit code until the reply changes from `谷歌口令错误` (a hit lands around 100–150k tries on an unthrottled IP), then enumerate 200+ usernames inside that ~30s window at 40–50 threads: any reply other than `用户名不正确` is an existing account, and its `loginfailure` is usually still 0. Run the widened list before concluding only `root` exists.
- That window costs a large volume of login POSTs and servers throttle: observed throughput collapsing from ~437 rps to ~65 rps and stalling near 26k attempts on a target that had previously absorbed 129k. When the rate collapses, stop the run — a valid code is unlikely to arrive, and the sustained traffic gets the egress IP blocked for the one-shot password attempt.

Ready-made: `scripts/ga_oracle.py --base http://TARGET:PORT --entry master.php --xff IP --users root,admin,kefu`.

Budget check: the front settings endpoint (`POST /api/index/get_setting` or equivalent) often leaks `ip_login_nums` (the failure threshold) and `ip_black`. Read it before spending a window — it confirms the lock math without touching the admin account.

## Step 4 — Lockout discipline (critical)

FastAdmin locks the **admin row**, not the IP:

```
loginfailure >= login_failure_retry (default 5)
AND now - logintime < 86400  ->  "请于1天后再尝试登录"
```

- Rotating proxies or `X-Forwarded-For` does **nothing**; every fresh IP sees the same lock.
- The lock check runs **before** password verification, so even the correct password is refused while locked.
- `index/logout` does **not** clear it: verified `GET /<entry>/index/logout` returns 200, yet the next attempt still answers `请于1天后再尝试登录`. Only a successful password resets `loginfailure`; do not burn the window on logout or session-reset ideas.
- The `keeplogin` cookie (`id|md5(password_hash . salt)`) is not a lock bypass: the per-admin `salt` is never exposed by the login page, debug page, or member APIs, so hash-formula guessing (triple-md5, id-mixed, `md5(pass . salt)`) is dead. Verified against the full candidate dictionary — skip it.
- Therefore: enumerate GA-exempt accounts first (Step 3), then spend **at most 4 password attempts per 24h window**; one wrong batch re-locks for another 24h.
- Candidate order: `root` (username=password backdoor), `123456`, credentials reused from the app environment (DB password, Redis password from the ThinkPHP debug page), then brand/pinyin passwords. Do not waste the window on a generic 10k list.
- Schedule the retry as a one-shot cron at `logintime + 24h + a few minutes`; do not sit in-session waiting.
- **Egress fallback for the one-shot.** When the direct IP is throttled or banned on the login endpoint, reach the panel through a CN HTTP proxy: verify it returns the real form (`200`, `<title>登录</title>`, `__token__`) before scheduling, and have the cron script read a `PROXY` env var with a direct-IP fallback. Test each proxy once — consumer proxies time out mid-session; never chain the cron to a single unverified proxy.
- A high-defense reverse proxy that mirrors `/api/` (200 on `get_setting`) may still 502 the admin entry (`/<entry>/index/login`). Treat that 502 as "cannot carry the login", not as a dead target.

## Step 5 — Captcha + login mechanics

- Captcha: `GET /index.php?s=/captcha` in the **same** session. Solve 4 digits with ddddocr (`DdddOcr(show_ad=False).classification(bytes)`).
- Post `username`, `password`, `code` (GA), `captcha`, `keeplogin`, `__token__` with `X-Requested-With: XMLHttpRequest`.
- `验证码错误` means OCR failure, not a password attempt — refresh the captcha and retry.
- Success is `{"code":1,...}`. Never infer success from "message not in my failure list": `密码不正确` and `密码错误` are both failures and a synonym you did not enumerate will break the loop on attempt one.

## Step 6 — After login, dump the data

- FastAdmin datatables: `GET /<entry>/user/user/index?offset=0&limit=500&sort=id&order=asc` with `X-Requested-With: XMLHttpRequest` returns `{"total":N,"rows":[...]}`. Paginate 500 at a time and persist each page.
- Custom KYC controllers usually live beside it: `user/auth`, `user/realname`, `user/verify`, `user/member`. Parse the dashboard sidebar HTML for the real controller names before guessing.
- Try `/<entry>/user/user/export?filter={}&op={}` for a direct CSV export.

## Step 7 — Related FastAdmin checks (often patched — verify, do not assume)

- **Route parameter in the POST body.** FastAdmin/TP5 reads `s` from POST, while nginx `allow`/`deny` and literal `$arg_s`/path blocks only inspect the query string. When `/<entry>?s=/admin...` is 403 but the front controller is reachable, `POST /<entry>` with body `s=/index/login` reaches the login action (verified: 302 to the real login page). Limit: the admin base controller redirects unauthenticated requests before the routed method executes, so this opens gate actions, not `user/user` — do not expect TP5 `invokefunction` RCE through it.
- **Sensitive-file probe interpretation.** `/./<literal-name>` can slip a literal WAF filename rule (`/./www.zip` 403→404) while extension rules (`.sql`, `.env`) still fire. Read 404 as "rule bypassed, file absent" and 403 as "still blocked"; never report a 404 as proof the extension rule was bypassed.
- **Admin-module debug traces are usually off.** Re-triggering the array-parameter typeCast on the admin entry (`POST /<entry>/index/login` with `username[]=x`) returns a short custom `发生错误` page with no trace. The full ThinkPHP trace — framework source, `$_ENV`, DB/Redis creds, allowlist — comes from the **API module** (`POST /api/index/login` with an array field). Probe debug leaks on the API entry, not the admin entry.
- `ajax/lang` LFI: `?controllername=../../../extra/site`. Patched versions basename the controller and turn dots into slashes; confirm by requesting a real controller (`config`) and watching whether the response differs from the default pack.
- Unauthenticated `/api/common/upload` allowlist on this class of site: `mp4`, `wgt`, `zip`, `rar` pass; images need real image bytes; `svg/html/txt/js/php` are rejected. Chunk parameters are ignored when the upload config has `chunking=false`.
- **Member KYC (`/api/user/authadd`) is often a mirror check, not a verifier.** When a genuinely valid 三要素 and a synthetic ID return the identical `信息有误` message with identical timing, the server is matching name+ID against the account's preloaded `fa_user` row: a freshly registered account can never pass, and only a real registered user's exact name+ID does. Recognise this after one real + one synthetic probe and pivot to credential attacks instead of spending more IDs.
- `index/user/_empty` LFI, chunked-upload merge RCE, and TP5 `__construct` RCE are commonly patched or WAF-blocked. Do not lead with them; test them only after the login path stalls.

## Brute harness rules (apply to any credential attack here)

- Start workers **before** the queue loader, or run the loader in its own thread. A synchronous loader fills `maxsize` and blocks forever while no consumer runs — the process looks alive with zero progress.
- Heartbeat every 25–50 attempts and print the last candidate. Zero output for >60s means deadlock, not a slow target; measure one request end-to-end before launching 10k candidates.
- Positive success predicate only (`code == 1`). Count attempts inside a `finally`/`except`, not only after a successful parse.
- For per-IP limits randomize `X-Forwarded-For`; for per-account locks only ordering and waiting help.
- Keep each batch's result on disk (`result.json`) so a restart or cron run can resume without re-spending attempts.

## References

- `references/fastadmin-login-oracle.md` — request matrix, lock math, ddddocr login function.

---

## 脚本清单

本卡自带 1 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `ga_oracle.py` | FastAdmin GA-exemption oracle. |

```bash
cd /root/.hermes/skills/security/fastadmin-login-gate-attack/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```

---
name: fastadmin-surface-mapping
aliases: ["fa站先摸一遍资产", "tp5黑盒怎么起手", "这种站扫什么路径", "黑盒打点先看什么"]
description: Use when targeting FastAdmin/ThinkPHP 5.x black-box.
tags: [targeting]
---

# FastAdmin / ThinkPHP 5.x black-box surface mapping

FastAdmin hides a second application (the member frontend) behind the same domain as the API and the admin panel. The expensive mistakes are: concluding the frontend is closed from `/index.php` root behavior, missing an `app_trace` structure leak, and burning hours on a public exploit that this build already patched. Map first, then attack.

## 参考文件

本卡内容在 `references/`，共 1 件：

- `references/auth-and-patch-checks.md`（3.5K）— FastAdmin auth model and patch checks

## Standing rules

1. **Never conclude the frontend is closed from the root path.** `/index.php` returning 302/404 or a decoy JSON endpoint says nothing about `/index/user/*`. Probe the frontend controllers directly before writing it off.
2. **Any HTML page whose footer contains `think_page_trace` is a structure leak.** Mine it before probing blind: full document root, loaded-file list with sizes, SQL debug panel, config file names.
3. **Use the route oracle.** In FastAdmin modules an unknown action returns 404/`温馨提示`, while an existing action behind auth returns `请登录`. “请登录” means the action exists — enumerate names and treat that pair as the existence signal.
4. **Frontend session token and API token are different credentials.** Do not try to reuse the frontend `token` cookie (a UUID) as the mobile API `token` (32-hex body param). They are issued by different logins and stored in different places.
5. **Verify a public exploit's patch state before running it.** FastAdmin removed `_empty` and hardened `ajax/lang`; hitting them on a patched build produces a misleading 200/404 that looks like a WAF.

## Procedure

### 1. Fingerprint the three entries
- Admin: `/master.php/index/login`, `/admin.php`, `fa_` table prefix, `buildparams`/`filter`/`op` in JS.
- API: `/api/<controller>/<action>` (POST JSON, common params `site`, `app_ver`, `hotver`, `token`).
- Frontend: `/index/user/login`, `/index/user/register`, `/index/user/index`, `/index/ajax/lang`, `/index/ajax/upload`.

### 2. Probe the frontend even when the root looks dead
Send plain GETs to `/index/user/login`, `/index/user/register`, `/index/user/index`, `/index/user/profile`, `/index/ajax/lang?controllername=user`. A real login/register page (tens of KB, title `登录`/`注册`) means the frontend is alive.
- Check whether registration requires an invite: read the form's hidden fields. `invite_user_id=0` and no `share_code` means open registration — a business-logic bypass when the mobile API registration enforces an invite code.
- Register a throwaway account (email/username/password/mobile + OCR the 4-digit captcha) to obtain a member session. This is often the only way to reach authenticated frontend pages.

### 3. Mine the debug trace
On any frontend page look for `think_page_trace`. It leaks:
- absolute document root (`/www/wwwroot/<site>/`),
- every loaded file with size, e.g. `application/database.php`, `application/extra/site.php`, `application/common/library/Token.php`, `token/driver/Mysql.php`,
- query count and an SQL debug tab.
Use the file list to target LFI/file-read attempts and to learn which token driver is in use. Do not assume `app_debug` is on for every module: admin/API exception pages are often custom and show no trace.

### 4. Enumerate live actions with the route oracle
Fuzz controller/action names and keep anything that answers `请登录` instead of 404. On FastAdmin member APIs the management names are worth trying: `gmlist`, `gmuser`, `gm`, `gminfo`, `gmstatus`, `memberlist`, `alluser`, `manage`, `admin`, `export`, `audit`, `withdraw`, `recharge`. Their presence means a GM/admin action surface exists; access needs the GM credential, so record them and return to them once you hold a privileged token.

### 5. Map the auth contract of each entry point
- Frontend login: POST `account`/`password`/`__token__`; usually no captcha on login. Success sets `uid` and `token` (UUID) cookies. The CSRF `__token__` is single-use: fetch the login page again for every attempt.
- API login: POST `phone`/`password`; returns a 32-hex `token` used as a body param. It queries the `phone` column only — a user created by the frontend registration (which writes `mobile`) is invisible to it. Do not chase that mismatch; it is a dead end unless you can write `phone`.
- Frontend profile form posts to `/api/user/profile.html`; the `.html` route is the frontend `Api` controller and still enforces the API token. A frontend session cookie does not satisfy it.

### 6. Harvest the login oracle before brute force
Frontend login distinguishes `账户不正确` (no such account) from `密码不正确` (valid account). Enumerate a username list first. Then rate-test with ~100 attempts: FastAdmin frontend logins frequently have no captcha and no lockout, so a sustained 30–60 attempts/s is possible with fresh GET+POST per attempt. Only after confirming no lockout commit a large dictionary.

### 7. Admin panel: GA order and lock semantics
- The Google-Auth code is validated before the username. A valid 6-digit code stays valid for its ~30 s window and can be reused for a burst of requests — enough to enumerate usernames in that window.
- The `root` account may skip GA entirely; the barrier becomes the password plus the 24 h account lock in `fa_admin.loginfailure`/`logintime`.
- The lock is account-level: changing source IP, `X-Forwarded-For`, or hitting logout does not reset it. After 5 failures only one attempt per day is available — sequence the password list deliberately.
- Tens of thousands of login attempts cause the endpoint to throttle hard (hundreds of rps down to tens); rotate source IP or pause before concluding the GA space is unguessable.

### 8. Network-layer notes that saved time
- `POST` body `s=<route>` reaches ThinkPHP routing even when nginx blocks `?s=admin...` (nginx inspects `$arg_s`, not the body). It does not bypass controller auth, only the path filter.
- `/./<file>` bypasses WAF rules written against a literal filename (403→404) but not extension rules (`.sql`, `.env` stay blocked).
- A high-defence reverse proxy in front of the origin may forward only `/api/` and return 502 for `master.php`, and may ignore the `Host` header (every domain resolves to the same old backend). Test what it actually forwards before assuming it reaches a second origin.

## Pitfalls
- Treating an unauthenticated `200 温馨提示` on `/index/user/_empty` as the vulnerable `_empty`: on patched builds that is the custom 404 page; the authenticated request returns nginx 404 because the method is gone.
- Assuming a route exists because a GET returns 200: the SPA catch-all returns the same HTML for every path. Require a method-specific JSON/`请登录` response.
- Assuming the frontend `fa_user` table is the API member table: the frontend may hold a handful of rows (ids 1–7) while the API members are in the hundreds of thousands. Check the ids you get back.
- Running a big dictionary before the rate test: confirm the lockout behavior first, and always fetch a fresh `__token__` per attempt.

See `references/auth-and-patch-checks.md` for the FastAdmin version/patch table and the token-model details.

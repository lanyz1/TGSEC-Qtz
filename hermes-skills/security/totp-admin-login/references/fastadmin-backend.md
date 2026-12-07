# FastAdmin / ThinkPHP 5.0.x backend notes

## Admin entry and IP ACL

- The admin entry file is renamed; try `master.php`, `manage.php`, `console.php`, `audit.php` before assuming `admin.php`. Nginx may block the literal `admin` in `$args` (`?s=/admin` 403) while a renamed entry works.
- `PHP_ADMIN_ALLOW_DOMAIN` leaks in ThinkPHP debug pages and holds the admin IP allowlist. Spoof `X-Forwarded-For` with a listed IP to turn a 403 into the login page. A whole /24 may pass (e.g. `.1` and `.2`), which also gives a second XFF value for rate-limit spreading; the account lock is still on the admin row, not the IP.
- Login form fields: `username`, `password`, `code` (GA), `captcha` (4 digits), `__token__`, `keeplogin`.

## Lockout fields

- `fa_admin.loginfailure` (int) and `fa_admin.logintime` (unix ts). Default retry limit is 5.
- Message: `请于1天后再尝试登录`. The check is `loginfailure >= limit && time() - logintime < 86400` and runs **before** password verification.
- `logintime` is refreshed on a failed password attempt. Captcha failures and lock-check responses do not verify the password and may or may not refresh it.

## Patched file-read / RCE surface

- `index/ajax/lang` old POC `?lang=..//..//application/database` plus `Cookie: think_var=...` fails on patched builds: `loadlang()` applies a name regex then `str_replace('.', '/')`, so `..` cannot survive. `getlang` / `loadlang` / `language` are not LFI aliases (they render a notice page).
- `s=captcha` accepts GET (returns the PNG). POST returns 404 on this build, so the `_method=__construct` chain never reaches the constructor. A WAF in front blocks `__construct`, `invokefunction`, `display`, `template`, `filter[]`, `select`, `sleep`.
- Chunked upload merge requires `chunking=true`; the login page's `require` config leaks the current value. With `chunking=false` the merge path is unreachable.
- Upload behavior: stored name is `md5(content).ext` - null byte, double extension, case, trailing dot and `::$DATA` all land as the original extension. Images are re-encoded through GD, which strips appended PHP payloads. Only `mp4/wgt/zip/rar` pass without image validation.

## Member API (token-scoped)

- `Api::get_member_info()` loads the member from `fa_token` by the `token` param. All `/api/user/*` endpoints act on that member; `id`, `member_id`, `uid`, `user_id`, `phone` are ignored - confirm this rather than hunting IDOR in them.
- `update_pass` / `update_securitypass` also only touch the token's member (`原密码错误` for a wrong old password regardless of extra params).
- A verified member account (`is_auth=1`) unlocks the endpoints behind the real-name wall; unverified accounts get `{"code":-6,"msg":"请先完成实名认证"}` on most business endpoints. Existing verified accounts are therefore the prize: crack a registered user's weak password instead of trying to pass a dead KYC provider.
- KYC: `authadd` checks the ID locally (`该身份证已经认证`) before any image processing; image fields do not fetch remote URLs - no SSRF there.

## Post-auth dump

- Dashboard and list endpoints need the session cookie from a successful login.
- FastAdmin index actions return JSON when sent `X-Requested-With: XMLHttpRequest`: `GET /master.php/user/user/index?offset=0&limit=500&sort=id&order=asc` -> `{"total":N,"rows":[...]}`.
- Repeat for `user/auth`, `user/realname`, `user/verify`, `user/member`; loop offset until a batch is smaller than the limit. These controllers carry the KYC/full-PII columns that `user/user` may not.
- There is also an export action (`user/user/export?filter=...&op=...`); try it after login if the row lists are incomplete.

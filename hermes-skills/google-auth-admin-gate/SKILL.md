---
name: google-auth-admin-gate
aliases: ["谷歌动态口令怎么绕", "管理员绑了2FA", "登录要6位动态码"]
description: Use when admin login requires a Google Auth code.
---

# Google Authenticator Admin Gate

## Order of work

1. **Fingerprint the panel and find its real ACL.** FastAdmin/ThinkPHP panels usually sit behind a renamed entry (`master.php`, `admin.php`, random `.php`). A 403 on the panel is frequently an IP whitelist, not a dead end: read the debug page or site config for `PHP_ADMIN_ALLOW_DOMAIN`, then replay with both `X-Forwarded-For` and `X-Real-IP` set to a listed value. A 403 -> 302/200 flip confirms the bypass. Enumerate the last octet (the listed site IP may 403 while a sibling `.1`/`.2` passes). **Carry the same header into anything you deliver to that panel:** a stored-XSS payload that fetches `/master.php/...` from an admin's browser is stopped by the same ACL unless its `fetch` sets `X-Forwarded-For: <listed value>`. Verify the payload's request lands on application JSON (e.g. `{"code":0,"msg":"请登录后操作"}`) rather than the gateway's short 403 before counting the delivery as live — a payload that never clears the gateway is a silent total loss.
1b. **Sweep every other port on the origin for a second deployment before you accept the lock.** The same app often runs from a second docroot on a neighbouring port (main `9990` vs staging `9987`), with `app_debug=1`, no edge ACL, and a cloned member DB. Replay the `code[]` array probe there: a ~40KB debug page prints the `login()` source and the env dump (`PHP_DATABASE_*`, Redis password) that the hardened main vhost refuses to emit. Do this before spending any password attempt — it is the cheapest non-brute source of credentials and code.
2. **Run the GA-exempt username oracle before any password guess** (below). This is the highest-value step: it finds the backdoor account without touching the login-failure counter.
3. **Only after a GA-exempt account is found, automate the captcha login.**
4. **Respect the lock math** (below). After the lock, one password guess per 24h.
5. **After login, export the target table** and verify the exported rows actually contain the fields you need.

## GA-exempt username oracle

The GA check usually runs before the captcha and password validators. Post `username=<candidate>`, any password, `code=000000`, and **omit the captcha parameter**:

- `谷歌口令错误` / "Google code error" -> GA-enabled **or** nonexistent; the two are indistinguishable, do not brute.
- `验证码不能为空` / "captcha required" -> **account exists and GA is skipped** (empty per-admin secret or a hardcoded exemption).
- `请于1天后再尝试登录` / "try again in 1 day" -> account-level lock already active; stop probing.

Enumerate backdoor-style names first: `root`, `admin`, `test`, `ceshi`, `kefu`, `service`, `运维`, `客服`. Exemptions are normally exact-match: `root` passes while `Root`/`ROOT`/`root ` fall back to the GA path, so test the exact lowercase spelling and treat case variants as separate candidates. This oracle never submits a password, so it does not increment the login-failure counter.

### 有有效 TOTP 时：GA 分支本身就是存在性 oracle（不锁号）

GA 校验按用户名取该管理员的 secret，且先于密码长度校验。拿一个已命中的有效 TOTP 配上 1–2 位密码提交：

- 回 `密码长度不符合要求` = 该用户名存在且这个 TOTP 匹配它的 secret —— 密码长度校验发生在 GA 之后，这个响应不写库、不计 `loginfailure`；
- 回 `谷歌口令错误` = 用户名不存在，或该 TOTP 不属于它。

这把「GA-enabled 与不存在不可区分」变成可区分：先用不加锁的 1 位密码探明存在性，再在码的 30 秒窗口内补一个 6+ 位密码进真实密码阶段。**别用昵称当用户名提交**：KYC 审核记录里的 `adminname`（如「来财来财」）是昵称不是登录名，拿它打只会白烧一次 GA 命中。

## Captcha login automation

- Captcha endpoint is usually `/index.php?s=/captcha`, session-bound, 4 digits. Solve with ddddocr: `from ddddocr import DdddOcr` (the class is `DdddOcr`, not `Ddddocr`).
- GET the login page for `__token__`; POST `username`, `password`, `code` (empty for a GA-exempt account), `captcha`, `keeplogin=1`, with `X-Requested-With: XMLHttpRequest` on the POST only.
- On `验证码错误`, fetch a fresh captcha and retry. Captcha failures are not password failures and do not count toward the lock.

## Lock math — the rule that decides the whole attempt

FastAdmin's `Auth::login` checks `loginfailure >= login_failure_retry` and `time() - logintime < 86400` **before** verifying the password, returning `请于1天后再尝试登录`.

- Every wrong password increments `loginfailure` and refreshes `logintime`; a lock-check response does not.
- After the 24h window, assume **only the first password guess counts**: a wrong guess re-arms the lock for another 24h while the counter stays high. Do not queue a dictionary; pick the single most likely value.
- Best single guesses for a developer backdoor: `root`, `123456`, then reuse of the database or Redis password from the debug dump. Username=password is common for a `root` backdoor.
- **优先用平台自己的默认口令，不要用你自建账号的密码**：如果会员侧存在全站默认密码（实证 `998877` 对 322/322 会员有效），它比 `Abcd123456` 这类你自己注册时设的值可信得多——后者只证明你设过，不反映运营者习惯。候选顺序：平台级默认密码 > DB/Redis 口令 > 用户名=密码 > 通用弱口令。
- Rotating source IPs or `X-Forwarded-For` does **not** clear an account-level lock. Test one sibling XFF value to confirm it is account-level, then stop probing and wait for expiry.
- `index/logout` only destroys the session; it does not reset `loginfailure`/`logintime`. Logging out and re-probing returns the same lock message — do not spend a probe on it.
- **第一次进密码阶段有 `login_failure_retry` 次配额（默认 5）**，第 5 次错即锁 24h。5 个候选按概率排序：同站 DB/Redis 口令 > `root`/用户名=密码 > `123456`/`admin` 这类通用值；把通用弱口令放在后面，前 4 发留给「运营者会复用的强口令」。
- **锁期不是干等**：把解锁时间换算成 UTC，建一次性定时任务（cron/后台进程）在到期后自动用第一候选密码 + 有效码重试；人肉盯时钟会漏窗口，也会把整晚耗在等待上。
- **GA 命中不等于后台到手**：命中只证明码对；接下来 5 次密码全错就是 24h 锁定。没有把握的密码表时，先停下来把候选收敛到一个，不要连打。

### Autologin cookie — the cheap lock bypass to test first

Before waiting out the 24h window, spend two minutes on FastAdmin's `keeplogin` cookie. `Auth::autologin` accepts `keeplogin=<admin_id>|<md5(password_hash . salt)>`; with an empty salt the hash degenerates to `md5(md5(md5(password)))`. Send `GET /<entry>/index/index` with the cookie for the top few passwords and the admin id (a member KYC `authinfo` leaks `adminid`), trying triple-md5, double-md5, and id-mixed variants. A 200 dashboard (sidebar / `控制台`, no `__token__` login form) means the cookie bypassed both GA and the lock. If no degenerate form hits, the salt is real — stop; hash-formula brute cannot converge.

## GA secret sources, and when brute is actually worth it

`application/extra/site.php`, `fa_config` (`site.google_secret`), `fa_admin.google_secret`, or a hardcoded secret in the custom `Index.php` near the `code` input.

Brute is a real option — but only after the exemption oracle clears the field:

- If every real username is exempt (the site has only `root`), a valid code buys nothing: the exempt account skips GA and the account lock is the wall. Do not brute.
- If a non-exempt real username exists, benchmark before committing: 20 threads, then 100; measure req/s and confirm no 429/lockout over ~1000 wrong codes. At ~300 req/s the 1e6 space is ~1 hour expected.
- GA is validated before the captcha, so each attempt is just `username` + `password` + `code` — no captcha solve and no `__token__` refresh. Fresh connection per worker, staggered worker starts; 200 threads at once collapses the pool and the run exits at zero attempts.
- Hit signal: the response stops being `谷歌口令错误` and becomes a password-length or captcha error. The code stays valid for ~30s — move straight into the password phase in the same session.

## FastAdmin custom-GA variant: one shared secret, hardcoded root exemption

A common Chinese FastAdmin build drops the plugin and hardcodes the check inside `application/admin/controller/Index.php`:

```php
$secret = Db::name('admin')->where('id',2)->value('google');
if($secret && $username != 'root'){
    include_once APP_PATH.'/../vendor/google/GoogleAuthenticator.php';
    $ga = new \PHPGangsta_GoogleAuthenticator();
    $checkResult = $ga->verifyCode($secret, $this->request->post('code'), 1);
    if(!$checkResult){ $this->error('谷歌口令错误'); }
}
```

- The secret lives in the **`google` column of admin row id=2** and is applied to **every** username — one recovered secret validates all non-root accounts. `root` is an exact string compare and is the only account that skips GA.
- **Validation order inside `login()`**: field format (password `length(3,30)`) -> GA -> captcha -> `Auth::login` (lock check). A 1-char password returns `密码长度不符合要求` without touching GA or the lock; a 6+ char password reaches GA.
- **`index/code` is a decoy.** It is in `$noNeedLogin` and returns `{"code":1,"msg":"测试","data":{"secret":"...","url":"..."}}`, but it calls `createSecret()` and never persists it (the page trace reports `0 writes`); the write path is `index/bind`, which requires a session. Verify before believing: submit that TOTP and read the response — still `谷歌口令错误` means the secret is not live. Never build a login plan on it.
- **`code[]` array** reaches `verifyCode($secret, array, 1)` and raises a TypeError, but a hardened site serves the admin module a ~5KB generic error page even when the frontend runs `app_trace`; no stack, no secret. Check the response size before re-triggering. The **same probe on a staging vhost with `app_debug=1` returns a ~40KB page** with the full `login()` source snippet and the `Server/Request Data` env block — response size is the discriminator between "debug off, stop" and "debug on, read the source". If that staging tree is missing `vendor/google/GoogleAuthenticator.php`, every non-`root` login dies inside `include_once` (500 + source) and only the exact `root` account is usable there.

## Post-auth export

- FastAdmin datatable JSON: `GET /<entry>/user/user/index?offset=0&limit=500&sort=id&order=asc` with `X-Requested-With: XMLHttpRequest`; paginate until `rows` is short. `user/user/export` returns CSV.
- Parse the dashboard sidebar for custom member/KYC controllers (`user/auth`, `user/realname`, ...); each is another datatable.
- Confirm the rows contain phone/ID/bank fields; the default `user/user` list may omit custom columns, in which case use the KYC controller or the export with the custom filter.

## Pitfalls

- Do not brute usernames with passwords. The lock is per account; a handful of guesses burns it for a day. Use the no-captcha oracle.
- **别把「数组 `code` 后返回 `密码不正确`」当成 GA 绕过**：唯一免 GA 的是精确 `root`，它本来就会走到密码校验；非 root 传数组只会 500。误读成绕过会让你在错误方向上把唯一一次密码机会烧掉，再锁 24h。判断依据：同一次测试里换一个非 root 用户名，看是否 500。
- Do not assume the GA gate is global. Per-admin empty secrets are common; exact `root` is the usual exemption. Case variants do not inherit it.
- Do not read a `s=captcha` POST 404 as a WAF block: the captcha route may be GET-only. Send a benign POST first to distinguish.
- The password-length validator runs before the username lookup. A password under 3 chars returns `密码长度不符合要求` for every username and masks the `用户名不正确` / `密码不正确` oracle — always send 6+ characters when enumerating usernames.
- Do not present "wait for the lock" or "send me the password" as the primary answer. Keep producing concrete technical attempts and report commands plus results. When the user asks whether brute is the only way, give the non-brute queue instead of a shrug: staging-deployment source/env leak → DB credentials; FastAdmin `keeplogin` cookie; session store (PHP sessions in Redis) reachable through any SSRF/RCE; stored-XSS session theft via an admin list sink; credential reuse between staging and production.
- When nginx blocks the admin entry on the `?s=` literal (a `$arg_s`-based rule), ThinkPHP still reads `s` from the **POST body**: `POST /master.php` with body `s=/index/login` returns a 302 to the real login page. This only bypasses the query-string rule; the controller `_initialize` login redirect runs before the action, so do not treat it as an RCE gap or use it to reach unauthenticated actions.
- Array-parameter debug pages can be replaced by a ~5KB custom error page on hardened sites (no source snippet, no stack). If the debug page has no `Index.php` code block, stop re-triggering it — it only writes logs.

## Staying on the primary target

Side assets (IM backend, customer-service SaaS, vendor website, APK buckets) are not progress toward the target database. When the user says "get into the internal network", enumerate direct entry before side apps: SSH/DB/Redis/panel ports on the origin, `CONNECT` and absolute-URI on every reverse proxy, then every URL-taking field for SSRF (listener plus timing), then upload/RCE primitives. A reset or 404 is a result, not a dead end. "Continue" means switch technique and keep attacking, not summarize, ask for credentials, or wait on a scheduled job.

See `references/fastadmin-tp5-surface.md` for the FastAdmin/ThinkPHP 5 fingerprints, ACL bypass, and the hardened-surface matrix (what to test and what each result means).

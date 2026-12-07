# FastAdmin 1.3.4 backend internals (black-box)

## Public static assets (no auth)

- `/assets/js/require-table.js` — `Table.api.formatter` implementation and `events.image`.
- `/assets/js/backend/<controller path>.js` — per-page column definitions: visible columns, formatters.
- `/assets/js/backend/index.js` — dashboard shell; it does not list custom controllers. Enumerate
  controllers with `/master.php/<dir>/<ctrl>`: `404` = missing, JSON `请登录后操作` = exists.

## Formatter strings (1.3.4)

```js
// image
'<a href="javascript:"><img class="' + classname + '" src="' + url + '" /></a>'
// click handler: 'click .img-center' -> Layer.photos({photos:{data:[{src:url,thumb:...}]}})  // renders <img>

// url
'<div class="input-group..."><input ... value="' + value + '"><span ...><a href="' + value + '" target="_blank" ...>'

// search
'<a href="javascript:;" class="searchit" data-toggle="tooltip" title="' + __('Click to search %s', value) + '" data-field="' + field + '" data-value="' + value + '">' + value + '</a>'
```

The `search` formatter is raw in `title`, `data-value` **and** link text — a value like
`<img src=x onerror=...>` becomes a live element when the grid renders. Columns commonly using it:
`loginip`, `joinip`.

User-list columns (`/assets/js/backend/user/user.js`) have **no formatter** on `username`, `nickname`,
`email`, `mobile` — but the backend strips tags on username and validates email/mobile, so they are
not injectable. `avatar` uses the image formatter (attribute injection only if the value is writable).

## Admin login lock (`application/admin/library/Auth.php`)

```php
if (Config::get('fastadmin.login_failure_retry')
    && $admin->loginfailure >= Config::get('site.ip_login_nums')   // threshold, e.g. 5
    && time() - $admin->updatetime < 86400) { deny; return; }      // no DB write

if ($admin->password != md5(md5($password) . $admin->salt)) {
    $admin->loginfailure++; $admin->save();                        // refreshes updatetime
    return false;
}
// success: loginfailure = 0
```

- `ip_login_nums` is the **threshold**, not an attempt budget. Once at the threshold, one wrong
  password after expiry re-locks for another 24h → **one password attempt per 24h**.
- Captcha failures do not increment `loginfailure`; only password misses do.
- The lock lives on the `fa_admin` row: changing IP, proxy or `X-Forwarded-For` does not reset it; no
  logout/keeplogin path clears it.
- GA/TOTP gate oracle: submit a 1-character password. A bad code returns the GA error without a DB
  write; a valid code falls through to the password-length error. The custom GA code usually lives in
  `application/admin/controller/Index.php` and exact-matches an exempt username (e.g. `=== 'root'`).

## Admin edit mass assignment

`Backend::edit` calls `allowField(true)->save($params, $ids)`, so `row[loginfailure]=0`,
`row[status]=normal` are writable from an authenticated session. The password field accepts plain text
(the controller/model hashes it). Admin-session payload order:

1. `GET /master.php/auth/admin/edit?ids=<id>&dialog=1` → parse `__token__`
2. `POST /master.php/auth/admin/edit?ids=<id>` with `row[password]`, `row[loginfailure]=0`, `__token__`
3. Then bulk-fetch `/master.php/user/user?offset=N&limit=500` and `/user/...` pages.

## XFF → loginip chain

- nginx with `real_ip_header X-Forwarded-For` (normal behind a WAF/CDN) rewrites `REMOTE_ADDR` from
  XFF. That is also why spoofing a whitelisted IP in XFF bypasses the site WAF (btwaf) — the app and
  the WAF both judge the client by the spoofable header. The PHP env leak (`ADMIN_ALLOW_DOMAIN` in a
  ThinkPHP debug page) hands you the whitelisted addresses.
- TP 5.0 `Request::ip($type = 0, $adv = false)` returns `REMOTE_ADDR` and does **not** read XFF by
  itself. If XFF shows up in IP fields, realip is doing it — verify before assuming PHP trusts XFF.
- `fa_user.loginip` / `joinip` are written from `request()->ip()` on login/registration; the admin
  user list renders them with the `search` formatter → zero-click payload for every poisoned account.

## Upload endpoint

`POST /index/ajax/upload` with `type=file` and a multipart part typed `application/octet-stream` skips
image-content validation; only the extension whitelist applies.

- Allowed (observed): `svg`, `mp4`, `wgt`, `zip`, plus real image types.
- Blocked: `php`, `php5`, `phtml`, `pht`, `phar`, `shtml`, `.htaccess`, `.user.ini`, `ini`, `html`,
  `htm`, `xml`, `js`, `css`, `txt`.
- Saved name is a content hash; the same bytes always return the same URL — you cannot overwrite.
- SVG is served `image/svg+xml` with no `Content-Disposition` and no `nosniff` → executes only when
  navigated to directly (not inside an `<img>`).

## Membership endpoints

- Registration can be closed server-side without notice: a legitimate registration returns the same
  generic "温馨提示" page as a rejected one. Do not read that page as a payload problem.
- The frontend profile page may post to a dead API route (`/api/user/profile.html` 404) — treat profile
  editing as unavailable and look for other field-write paths.
- Member `username` is tag-stripped at registration; email/mobile are format-validated; nickname has
  no write path. Do not spend time on them.
- `/api/user/index` can be a stub returning `data: []` even for a logged-in account — it is not a
  reliable read-back for fields like `loginip`.

## GA gate (`application/admin/controller/Index.php`)

- `login()` reads the secret with `Db::name('admin')->where('id', 2)->value('google')` and skips the
  check only for the exempt literal username (`root`); every other account is GA-gated.
- `code()` is in `$noNeedLogin`: it **generates** a secret and renders the QR but never saves it, so
  it cannot overwrite the stored secret. `bind()` saves but requires a logged-in session.
- Sending `code[]` (array) instead of a string throws a TypeError inside `verifyCode`; on a
  deployment with `app_debug=1` the 500 page prints the controller source around that call.
- The password is length-validated (3-30) **before** the GA check: a 1-character password reveals the
  validation rule without touching `loginfailure`.

## Second deployment (test/QA vhost)

- The production host often runs a second copy on another port (e.g. `:9987` next to `:9990`): same
  app, same member table, but `app_debug=1` and no WAF.
- Debug pages leak the env: DB host/user/password, Redis host/password, `ADMIN_ALLOW_DOMAIN`.
- Error pages print controller source line ranges under `/www/wwwroot/<dir>` — the custom auth code
  comes out without any file-read primitive.
- Its `fa_admin` is a separate row set: locks and GA secrets are per-deployment, and a 24h lock on
  the test box does not lock production (and vice versa).
- `/uploads/` on the second vhost serves only its own files (listing 403) — not a mirror of
  production uploads.

## Post-auth endpoint worth remembering

- `/api/common/unzip` is an admin-only Backend method (401 without a session): an upload+unzip
  primitive once an admin token exists.

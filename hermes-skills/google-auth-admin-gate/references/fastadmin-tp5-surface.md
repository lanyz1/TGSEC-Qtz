# FastAdmin / ThinkPHP 5 hardened surface

## Fingerprints

- Table prefix `fa_`; `buildparams`, `filter`, `op` in the JS; `/assets/js/require.js`; login form fields `username`, `password`, `code`, `captcha`, `__token__`.
- Renamed admin entry (`master.php` is common); `admin.php` is often blocked by an nginx literal-prefix rule on `$args`.
- `app_debug=1` leaks `PHP_DATABASE_*`, `PHP_REDIS_*`, `PHP_ADMIN_ALLOW_DOMAIN`, and the site path through any 500 page.
- Two vhosts of the same app can serve **different login-page builds** (7KB classic vs 32KB with GA block) and sit on different ports; a smaller page is a hint at an older/staging tree, not a different product.

## Admin ACL bypass

- Read `PHP_ADMIN_ALLOW_DOMAIN` from the debug page. It usually contains the site IP and one or two operator/office IPs.
- Send both `X-Forwarded-For` and `X-Real-IP` with a listed value. The panel flips 403 -> 302/200.
- The listed site IP may 403 while a sibling (`.1`/`.2`) passes; enumerate the last octet. Only values matching the whitelist reach the login page.
- `PHPSESSID` plus the `server_session_*` cookie from the upstream WAF must be kept across the captcha and login POST.

## Hardened-surface matrix

Check each of these; the result tells you whether to continue, not whether the target is secure.

- `POST /index.php?s=captcha` with `_method=__construct` -> 404 when the captcha route is GET-only; a **benign POST also 404s**. GET returns the captcha PNG. This is not necessarily a WAF block.
- `s=index/\think\App/invokefunction`, `\think\view\driver\Php/display`, `\think\template/driver/file/write` -> 404 or btwaf 461.
- `index/ajax/lang?controllername=../../../extra/site` -> patched in current FastAdmin: `Loader::parseName` then `str_replace('.', '/')` kills `..`. Older builds return the included array (site config) as `define({...})`.
- `index/user/_empty?name=...` -> patched (warning page).
- Chunked upload: `chunking:false` in the require config disables the chunk-merge path; `chunkid`/`chunkindex` are ignored.
- The admin module rejects a member API token in `token`/`X-Token`/`Authorization`/cookie; the Backend session is separate.
- `php://filter` in `lang`/`controllername` is killed by the WAF (461) or by the path prefix; a wrapper only works if the parameter is passed to `include` verbatim, which these builds never do.

## Upload behavior

- Allowlist observed: jpg/jpeg/png/gif/webp/mp4/wgt/zip/rar (real images pass `getimagesize`). php/phtml/pht/phar/inc/shtml/htaccess/user.ini are rejected.
- `svg` is accepted when the multipart part is sent with `Content-Type: application/octet-stream` (the image-content check is skipped) and is served `image/svg+xml` — the one upload type that runs script in a browser.
- `.wgt`/`.zip`/`.rar` land in `/uploads/YYYYMMDD/<md5>.<ext>` and are not extracted by the API.
- `savekey` and `chunkid` are ignored; the save name is the content hash, so the client cannot choose the path or suffix.
- Images are GD-re-encoded and saved as `<md5>_800.jpg`, so JPEG+PHP polyglots lose the appended payload. Filename bypasses (`shell.php%00.jpg`, `shell.php.jpg`, `shell.php.::$DATA`, trailing dot/space, case, `%2e`, `;`) all save as `.jpg`; the save name is the content hash, not the client filename.
- Path-info execution (`/uploads/x.svg/.php`) 404s or returns `Access denied.`; the upload dir is not a PHP handler.

## Admin-panel render sinks (payload delivery)

Read the formatter source from `/assets/js/require-backend.min.js` before planning a delivery — the sink decides click vs zero-click, and old case notes are frequently wrong about it.

- `url` formatter: `'<input class="form-control input-sm" value="' + value + '"><a href="' + value + '" target="_blank">'` — the value is concatenated **raw**. Any field rendered this way (feedback `site`, other `url` columns) accepts `"><img src=x onerror=...>` and executes **on list render, no click**. These free-text columns usually have no quote/entity validation; confirm by storing one and reading the API echo.
- `image` formatter: `'<a href="' + value + '" target="_blank"><img src="' + url + '">'` — an uploaded `.svg` does **not** run inline (`<img>` never executes SVG script) but **does** run when the admin clicks the thumbnail and it opens as a top-level document. Treat KYC/ID-image columns as a **click** vector, not a dead one.
- `search` formatter (`loginip`/`joinip`): text/title/`data-value` are raw — but the value comes from `request()->ip()` (XFF), which the edge only accepts as a **valid IP**. On a realip stack this sink cannot carry HTML; do not spend time on it.
- The admin module's `index/code`, `index/index`, `user/user` and the dashboard are all HTML pages that render these columns — a list page open is enough; the payload needs no navigation from the victim.

## Second deployment on the same host

Scan every port on the origin and fingerprint each vhost separately. A second admin deployment (e.g. `9987` next to the main `9990`) often runs from a different docroot (`/www/wwwroot/adminphp`), with `app_debug=1`, no WAF, and a **clone** of the member DB (same `total_user`, same login/KYC responses, different record ids). It is the cheapest source of:

- env leak (`PHP_DATABASE_*` of the clone, Redis password) from any 500 page;
- source disclosure: the staging tree often lacks `vendor/google/GoogleAuthenticator.php`, so any non-`root` username dies at `include_once` and the debug page prints the `login()` source (GA logic, `id=2` lookup); `index/code` 500 prints the `code()` method the same way;
- a separate `fa_admin` lock row — production locks/credentials do not transfer, so a test-DB lock costs nothing on the production panel (and vice versa).

Do not assume the staging host runs a throwaway test corpus: `authinfo` on the staging port returns the **same `id`/`member_id`** as production, i.e. the data is cloned/synced — a staging login is a path to production-equivalent member data, not a sandbox. The `fa_admin` lock/`google` rows may still be separate (a staging lock was seen on its own schedule while production held a different lock); probe one non-`root` login to read the lock message before spending a password on the account you actually need.

## SSRF checks

- Image/attachment fields (`sfzz_image`, `sfzf_image`, `shouchiface`, `images`, `image`, `url`, `files`) are stored as paths; they are not fetched. Verify with a public listener plus response timing before concluding; do not assume either way.
- `getline` and the `site` parameter do not fetch user-supplied URLs.
- The KYC `authadd` returns `该身份证已经认证` for an already-bound ID **before** any image processing, so image-fetch tests with a bound ID prove nothing; a new synthetic ID hits the provider check next.

## Member-side pivot (FastAdmin custom API)

- Find a registered phone with `check_phone`; the member login has no lockout observed over 70+ attempts. Crack the password, then log in: `is_auth:1` unlocks the 90+ business endpoints behind the real-name wall.
- The API is token-scoped: `id`, `member_id`, `uid`, `user_id`, `phone` are ignored on user endpoints; `sort`/`order`/`limit`/`page` are fixed. Do not expect IDOR.
- `is_auth` is per account; a verified account is required for `apply*`, `house`, `product`, `juankuan`.
- KYC `authadd` with a new identity fails at the provider (dead) or at `该身份证已经认证` (bound); there is no bypass via `status=1` or mass assignment of `is_auth`. The register endpoint silently drops extra fields (`is_gm`, `gmstatus`) — mass assignment does not stick.
- `user/index` returns a bare `[]` for verified accounts too; the response_fields seen in a probe can come from a different endpoint. Do not build a list primitive on it.

## Entry points / panels

- Baota: 8888/888/8443. A 502 seen through an HTTP proxy on every port is the proxy's own error, not the target; confirm with SOCKS5 or raw sockets before reporting a port state.
- A host-based reverse proxy (e.g. 29906) resets `CONNECT` and absolute-URI requests and only forwards HTTP GET; it is not a tunnel. Send a benign POST before reading a reset as a WAF verdict.
- A 301 from a high-defense IP to a notice page is the provider's default vhost, not the operator's panel.
- Full-port scans behind a tarpit report thousands of high ports "open"; confirm with a real handshake and a second host before believing a port list.

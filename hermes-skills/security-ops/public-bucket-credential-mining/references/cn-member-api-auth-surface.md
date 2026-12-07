# CN member-app auth surface (hd / movie_cra style kit)

Observed contract shape for Chinese white-label member apps built on the same base as `movie_cra`. Confirm against the live bundle before relying on any field name.

## Endpoints
- Member login: `POST /api/<uuid>/login` — JSON `{mobile, password, captcha, captcha_key}`.
- Register: `POST /api/<uuid>/register` — JSON `{mobile, password, recommend_code, real_name, id_card, captcha, captcha_key}`. Validation order: captcha → mobile/password → real_name → id_card → **then** recommend_code, so "实名字段不能为空" does not prove the code is valid.
- Password reset: `POST /api/account/findpassword` — JSON `{mobile, password, id_card, real_name, captcha, captcha_key}`. All three identity fields are required; a KYC image that yields phone+id_card+real_name is a complete takeover triple.
- Profile: `POST /api/account/info` → `user_id`, `real_name`, `mobile` (masked), `pid`, `recommend_user`, `auth_status`, `level`.
- Team: `POST /api/group/statistics` with `{pid, page, page_size}` — returns `group_users`, `level1_users`..`level3_users`; level-0 accounts get `超出查看限制` for every pid including their own upline.
- Admin login: `POST /api/<uuid>/login` on the admin port — JSON `user_name` (NOT form `name`), `password`, `captcha`, `captcha_key`.

## Status codes
- `status: 2` — captcha wrong / field validation error (`fields.<x>字段不能为空`).
- `status: 8` — user exists but password wrong (user enumeration oracle on the login endpoint).
- `status: 403` / `登陆失效,请重新登陆` — missing or expired token on admin APIs.
- Non-existent admin user returns `无法获取记录信息`, distinguishing it from `status: 8`.

## Captcha
- `POST /api/captcha` → `{key (20 alnum), captcha (data:image/png;base64, 240x80)}`.
- ddddocr beta + grayscale threshold 60 + majority vote over multiple decodes is the reliable pipeline.
- Key is unlimited-use until the first successful validation, then consumed; consumption is atomic (no concurrent reuse). No lockout and no per-IP rate cap on the login endpoint.

## JWT
- Member token is HS256 with `iss`-style `hd org`; payload carries a UUID `user_id`. Forging requires the secret — a rockyou run is usually negative; don't sink time there unless the kit is known to ship a default secret.

## Useful side endpoints (member token)
- `/api/property/list` — often fully unauthenticated, leaks platform domains and feature flags.
- `/api/getUrl` — returns a presigned upload URL exposing file host, bucket and AK ID.
- `/api/assetRight/status` — platform-wide asset total.
- `/api/shareholderCert/info` — self-scoped shareholder certificate: returns `real_name`, full `id_card`, `cert_address`, `cert_no`, `shareholder_code`, masked mobile. The `id` parameter is ignored (no IDOR); it is the fastest way to recover a complete identity triple (mobile masked, but name+id_card+address full) for an account already held.
- `/api/deposit2/check` + `/api/deposit2/create` — payment channels (`name`, `pay_type`, `number`); the callback that credits balance is server-side and not in the bundle.

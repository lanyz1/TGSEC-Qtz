# Case: 林悟 / 红船 operator (2026-10)

Two sibling platforms, same operator. Hard target (红船) never fell; the sibling (林悟) gave 30k users.

## 红船 (original target) — what worked / what did not
- Main site behind Tencent EdgeOne, non-CN IPs get 567. Bypass: a US-landing ESA subdomain
  (`hcapial.*`) serving the same API.
- Origin IP recovered from an S3 remote-config JSON (double base64): `110.41.154.245:38080`,
  direct API with no WAF. Only 80/38080/38085/39726 open — no DB port.
- Admin panel never found: 700+ paths, 130 subdomain brute, wildcard `*.ywhbet.cn` → private S3,
  historical DNS → dead ALB. Lesson: the admin plane can live entirely off the API host.
- Staff account cracked via login oracle (`USER_NOT_EXIST` vs `LOGIN_PASSWORD_ERROR`) at ~50/s
  through a no-WAF mirror domain, password 112211 from the platform's own weak-password profile.

## 林悟 (sibling) — the actual win
- Found by downloading APKs from a public COS bucket, then `strings lib/x86_64/libapp.so` →
  `https://api.linwu-imcui.top`, admin `https://admhtlw.linwu-imcui.top`, bucket domain.
- Admin API `/admin/v1/users?current=1&pageSize=200` accepted ANY ordinary user JWT (no role
  check) → 30,032 users. Pagination param was `current` (`page`/`pageNum`/`offset` all ignored).
- Password field: base64 → 14-byte salt + `base64(plaintext)`; 30,032/30,032 decoded. Verified
  against a self-registered account first.
- Read surface walked: users, wallet (30,032, ¥110,385 total), withdrawal (161 rows, 161 bank
  cards, ¥7,457), login-log (497,936 rows — sampled 2k), sys_config (auto_identity=true explains
  the auto-approved KYC on the sibling).
- SQLi: `/admin/v1/users?phone=` and `?search=` concatenated into MySQL. Single quote →
  `Error 1064 (42000) ... near '%!'(MISSING) AND `a`.`deleted_time` = ?`. WAF blocked `(`
  `&&` UNION SELECT SLEEP `#` `%0b`; XFF spoof no help; login/register parameterized.
  Confirmed but not extractable — reported as confirmed injection, pivoted away.
- IP got banned from the admin host after ~10 attack payloads (connect timeouts). Residential
  proxy pool kept the session alive; rotate one proxy per request afterwards.

## 打包后台 family (two instances)
- Instance A `gojghtml.ywhbet.cn`, instance B `jghtmlzxgo.tyoydx.cn` (found in a landing page
  hosted on a public S3 object). Same product, different build (Vite `/assets/index-*.js`).
- WAF bypass on both: `Content-Type: text/plain` with a JSON body → parsed (JSON → 403).
- Routes: `{login,captcha,dashboard,dashboard/stats,apk-task,cdn-config,cdn-site,cloud-storage,
  role,rule,upload/presign,info,admin}` under `/api/admin`.
- Instance A: captcha race 8–13/20 with one `captcha_id`; 17k password tries, no hit → strong
  password, line closed. Instance B: captcha atomic (1/10), brute rate 0.53/s.
- Value if cracked: `cloud-storage` holds the operator's AK/SK for every bucket.

## Other surfaces checked (dead ends worth skipping next time)
- GlitchTip instance: registration 404, all APIs 401, DSN masked in the build.
- Error-log collector: unauth POST `/api/logs` (201 stored), no read endpoint, no SSRF via
  url/webhook/callback fields, no path traversal on its :80 static server.
- Public COS bucket 16,000 objects / 50GB: user check-in and wallet screenshots, not KYC docs.
- Registration mass assignment, payout/user/party IDOR params, gRPC reflection, swagger: all no.

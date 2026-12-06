---
name: hunt-jeecgboot
aliases: ["积木报表登录口怎么破", "后台验证码能不能绕", "jeecg后台默认口令试过没", "低代码后台怎么进"]
description: "Use on JeecgBoot /sys login, captcha and MFA oracles."
version: 1.0.0
tags: [pentest, jeecgboot, java, spring-boot, captcha, user-enumeration, mfa]
---

# JeecgBoot Auth-Surface Hunt

Class: Spring Boot + Vue admin/panel built on **JeecgBoot** (often a custom fork: `/sys/*` controllers,
`X-Access-Token`, `{"success":...,"code":...}` envelopes, SPA under `/panel/`). The whole panel is usually
reachable; the question is which `/sys/*` paths sit before the global token filter. Map **oracles** first —
username existence, MFA state, captcha acceptance — before spending anything on passwords.

## Procedure

1. **Fingerprint from the SPA, not the title.** `/panel/static/config.js`, `/panel/js/app.*.js`, chunks with
   `/sys/login`, `/sys/user/list`, `/sys/role/list`, `/online/cgform/*`, `/sys/dict/loadTreeData`. The real
   API base may be another host in `VUE_APP_API_BASE_URL` (e.g. `https://api.example.net/app`) — pull it from
   the bundle instead of guessing.
2. **Probe the auth-free set.** Typically open: `GET /sys/randomImage/{key}` (base64 captcha),
   `POST /sys/login`, `POST /sys/user/register`, `POST /sys/email`, `POST /sys/mfa-check`. Everything else
   returns the same 401 JSON (`Token expired or incorrect!`) — that JSON is the filter, not a route oracle.
3. **Solve the captcha and use the login oracle.** `GET /sys/randomImage/<checkKey>` → base64 image → OCR
   (ddddocr); `POST /sys/login {username,password,captcha,checkKey}`; the `checkKey` must be the same key used
   for the image. A wrong captcha answers `Wrong verification code`; a valid captcha with a bad login gives
   **different messages**: `Username not exist. please sign up first.` vs `Username or password incorrect`.
   That is a clean username oracle. Enumerate a small, curated list (`admin`, `superadmin`, `jeecg`, `root`,
   brand names, `admin@brand`) — then STOP; do not turn it into a dictionary run.
4. **Check MFA state without credentials.** `POST /sys/mfa-check {"username":"<found>"}` often answers
   `200 Enabled` / `Not enabled`. That tells you whether a correct password alone is enough; do not burn
   attempts on an account you know is MFA-gated.
5. **Understand the email/SMS senders before registration.** `POST /sys/sms` is commonly behind the token
   filter (401) even though the register page calls it — registration is then closed. `POST /sys/email` is the
   **forgot-password** sender: it refuses new addresses with `Username not exist`; `smsmode` variants (`1`, `3`,
   `0`) can return `Verify code workable in 10 min！` while the mail is never delivered. Treat a non-delivered
   code as a closed channel, not as a registration path.
6. **Only after oracles + registration + MFA state are understood** consider default credentials
   (`admin/123456`, `superadmin/123456`, `root/123456`, brand variants). Jeecg default JWT secrets
   (`jeecg`, `jeecg-boot`, `jeecgboot`, `jeecg123456`, brand name) are worth one forged-token test each;
   a 401 on every `/sys/user/list` with a signed token means the secret is custom.
7. **Path-traversal auth bypass (`..;/`, `;.js`, `//`) only works if you reach the origin.** Behind
   Cloudflare it returns an HTML `403 Forbidden` before the app; do not read that as "Jeecg is patched".
   Find the origin (passive DNS, cert SANs, sibling A records) or retire the lever.

## Negative-code map (this stack)

- `{"success":false,"message":"Username not exist. please sign up first.","code":500}` → oracle: user absent.
- `{"success":false,"message":"Username or password incorrect","code":500}` → user exists, bad password
  (or MFA-gated account).
- `Wrong verification code` → captcha mismatch, retry OCR; not a credential verdict.
- `手机验证码失效，请重新获取` on `/sys/user/register` → SMS channel closed/unusable; parameter-shape tricks
  (empty phone, null, numeric code) do not pass it.
- `503 Not allowed` on `/jmreport/*` or `/actuator/*` → an app/edge deny rule, not a missing route.

## Pitfalls
- **Do not report "no SQLi" from `superadmin' --` returning `Username not exist`** — that is the expected
  answer for a non-existent username string. Compare against the real account's message.
- **Do not report `Enabled`/`Not enabled` as an auth bypass.** `/sys/mfa-check` is a status oracle; it does not
  issue a session.
- **`/sys/email` is not registration.** New-address refusal and undelivered codes are the normal state.
- **A 401 on every path includes fake paths.** Use the open set + message differences for routing; status-code
  scanning is useless behind a catch-all filter.
- **Do not ask the user for an admin account.** When the panel is MFA-gated and registration is closed, state
  the hard blocker and pivot to the operator estate; the user takes their own accounts (2026-10 correction).

## Support files
None yet — add `references/<case>.md` with the exact messages/hosts when a new fork is worked.

# Invite-code enumeration on a white-label platform (measured, 2026-10)

Target shape: H5 registration requiring phone + SMS OTP + 6-char `invite_code` + image captcha,
fronted by Cloudflare, origin reachable directly with the right `Host:` header.

## Measured rate limits (same egress IP, same endpoint)

| Path | Limit | Notes |
|---|---|---|
| `https://<cdn-host>/api/user/register` | ~20/min/IP | burst of ~19-20 passes then 429 |
| `https://<origin>/api/<app>/user/register` + `Host: <vhost>` | 10/min/IP | earlier measurement, separate zone |
| `http://<origin>/api/...` | — | 301 → client re-issues POST as GET → SPA HTML (1438B). Use HTTPS. |
| config GET on origin | 50 req / 10s | recovers in ~10s |
| XFF / `CF-Connecting-IP` rotation | no effect | 8 passes on XFF=A + 11 on XFF=B then 429 ⇒ edge keys on real IP |

## Sweep economics actually observed

Free CN proxy pool: 169,818 candidates → **114 verified live**, of which **40-55** usable at any
moment. The health check must validate a JSON body, not just status 200 — 70 of the 114 "live"
proxies were returning phpinfo/HTML and manufacturing false HITs.

| Mode | Config | Useful evaluations per ~200s window |
|---|---|---|
| Hammering | 2 threads/exit, no pacing | ~1,090 (`lim` ≈ 760 of 2,480 sends) |
| Paced single channel | 18/min/exit | ~2,400 (projected) |
| Paced dual channel | 18/min CF + 8/min origin | ~4,700 (projected) |

## Deductions that saved time

- An exhaustive sweep of `100000`–`110093` returned zero valid codes ⇒ the code space is not dense
  there. On a 6-digit random space with ~300 users the expected count is ~1.7, so a single "zero" is
  weak evidence; zero across a *dense sequential band* is strong evidence the codes are not
  sequential from that offset.
- `user/receiveInvite` and `receiveOther` both return **401 unauthenticated** — not usable as a
  validation oracle.
- `login` requires a password (no SMS-only login / auto-registration); `find` is the password-reset
  path and needs phone + OTP.
- Field precedence: a stale OTP + a wrong invite code returns the **OTP** error, so SMS is validated
  first and every invite guess costs a live code.
- Infrastructure side was closed: only 22/80/443 on the origin; SSH with no weak credentials across
  root/ubuntu/www/admin; `.env`/`.git`/`storage/logs`/`telescope`/backup paths all answered the same
  1438B SPA shell; the `/api/` Express layer exposed only `/api/health`; the TLS certificate listed a
  single SAN.

## Relay hygiene failure worth remembering

An auto-resend loop (one SMS every 240s) invalidated the code the user had just pasted two rounds in
a row — latest-code-wins. The sweep then started on an already-dead code (`exp=62` within 10s).
Send on demand only. Also: after roughly 20 sends to the same number the send API kept returning
`{"code":200,"message":"短信发送成功"}` while nothing was delivered — per-number daily cap, not a
client bug.

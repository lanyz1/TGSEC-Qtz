---
name: auth-contract-recon
description: "Use when attacking a login: verify the real auth contract."
---

# Auth contract recon (login / register / invite)

Front-end code lies about the auth contract. Establish what the server actually accepts with a handful of calibration requests BEFORE spending a wordlist, a scan, or a conclusion on it.

## Procedure

1. **Extract the client-side transform, then treat it as a hypothesis.**
   Pull the login/register chunk and record how the password/code is encoded (base64, RSA, md5, custom prefix). Then send the SAME known-real account with each form and diff the responses:
   - plaintext
   - exactly what the client sends
   - raw base64 / urlencoded without prefix
   - md5/sha1 of the plaintext

   The form that returns a token (not "wrong password") is the contract. A base64/`encodeURIComponent` wrapper on the front end is frequently cosmetic and the server compares plaintext — verify, never assume the fancy one.

   **A token that comes back truncated/masked is itself a hypothesis.** A login response like `Bearer eyJ0eX...bA9o` (literal ellipsis in the middle) is often still the real credential: replay that exact string in `Authorization` before declaring the API unusable. Measured case: the truncated token authenticated while the `laravel_session` cookie was rejected — the server treats it as an opaque session key instead of verifying a JWT signature.

2. **Calibrate the username space with one account you control.**
   Try phone, numeric id, uid, username, email separately. A login page may accept only the phone even though the profile API returns `uid` and `userid`. Do not build a spray on an identifier the login has not been proven to accept — check one real value first (a fresh account's uid returning "user not found" means uid is not a login key).

3. **Map every ID column before calling a table empty.**
   `id`, `userid`, `uid` are separate values with separate shapes (sequential int, random 7-digit, phone). A scan of one column returning 3 rows proves nothing about the table. Size the table from an auto-increment: register two accounts and diff the sequential field — the delta is the row count. See `references/id-columns-and-invite-codes.md`.

4. **Invite/registration gates: find what the code actually is.**
   In CN member platforms the invite `recommend`/`code` field is usually a member's `uid`, not the `id`. Verify with a real member's uid. If the server validates a CN ID card it enforces the mod-11 check digit — generate a valid one with `scripts/cn_id_gen.py`; junk IDs die at "invalid identity" and mask whether the invite gate passed.

5. **Validate any negative fuzz against a known-good endpoint.**
   Before concluding "no endpoints", replay one endpoint that must work with the same headers. A WAF/IP ban returning 502 with a generic HTML page silently turns every probe into a false negative; a 0-hit run is invalid until the probe is proven. Rotate `True-Client-IP: 127.0.0.1` or per-request spoofed values, then re-run the interesting subset. Drop catch-all `__call` echoes: a response that is just the method name (<20 bytes) is not a hit.

6. **Replay the API path on every vhost of the deployment.**
   Config leaks (`backData`, image_server, kefu, download hosts) list sibling hosts. Asset/image CDNs and payment vhosts on the same backend often proxy the whole origin — and the asset vhost usually has a weaker WAF. Test `/appai/system/backData`, `/index.php`, login/register on each host.

7. **Scope discipline.**
   Stay on the target the user named. Peripheral systems (IM, support chat, download mirrors) are evidence only when they hold the target's data; never present their progress as progress on the main goal. Do not repeatedly ask the user for accounts/credentials — exhaust the self-serve paths, state the blocker once, keep attacking.

8. **Captcha field names come from SPA, not from `/captcha` path guesses.**
   CN member H5 often uses `GET /api/v1/auth/captcha` → `{token, image}` and login body `captchaCode` + `captchaToken`. Hitting `/auth/image-captcha` or posting `captcha` alone returns `API_NOT_FOUND` / `CAPTCHA_INVALID` — that is a contract miss, not a dead account or a bad OCR. Account dumps that store only phone/password have no cookie: OCR-login every time, same session as the image GET.

9. **Nest LoginDto: when `totpEnabled`, `password` IS the 6-digit TOTP.**
   Calibrate with a controlled account first. Whitelist often = `phone` + `password` only. For totp-on roots the server consumes the dynamic code in the `password` field — spraying the login password string against that account is the wrong contract. Sliding-window brute of 1e6 codes across 30s windows is not a viable path; pivot to steal `totpSecret`, disable the flag via a real write (read-back verified), or hit the admin plane.

10. **Withdraw / recharge time windows fire BEFORE secret checks.**
    `withdraw/apply` returning "非营业时间" with a guessed `tradePassword` proves nothing about the password. Wait for the window (often 09–17 CST withdraw, 08–22 recharge), then re-test. Never record a trade-password oracle from an out-of-window response.

## Pitfalls
- Brute-forcing the client-encoded password form when the server accepts plaintext yields a whole wordlist of "wrong password" and a false "strong password" conclusion.
- Calling an API dead because its token looks masked/truncated — replay the string verbatim first; the ellipsis may be exactly what the server stored.
- Declaring a DB empty after scanning ids 1..N when the real key is a random uid — the table can hold 100k rows.
- Treating a WAF 502 page as "endpoint missing" — validate the probe first.
- Counting `__call` method-name echoes as live endpoints.
- Upload STS tokens are usually PutObject-only (`ListObjects` = ImplicitDeny); do not plan a bucket dump on them.

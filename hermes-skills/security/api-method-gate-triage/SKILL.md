---
name: api-method-gate-triage
description: "Use when every non-GET call returns one business error."
version: 1.0.0
license: MIT
author: hermes-curator
metadata:
  hermes:
    tags: [api, method-gate, write-surface, mass-assignment, idor, whitelabel]
    category: security
---

# Method-gate triage: find the writes that still pass

A platform can front the whole member API with a global interceptor that rejects every non-GET request with one fixed business message (e.g. "no line available, contact support"). This is an application-layer gate, not a WAF and not an IP ban. It is also never total: login/register/captcha and a handful of business writes are whitelisted so the app can function. The job is to find that whitelist empirically and test it.

## 1. Build the real endpoint list

- Extract every path from the client bundle (`/client/...` in the app-service JS, or the admin SPA's chunks) — do not hand-list from the UI.
- The bundle's calls give you path + method; keep both. A POST in the bundle may also answer GET.

## 2. Run the method matrix

- For each endpoint × {PUT, PATCH, DELETE} (and POST), send a minimal valid body and classify the response:
  - fixed gate message → blocked, but the route exists;
  - parameter validation error (`X不能为空`) → **gate passed**, controller reached;
  - 200 → open.
- Also run GET on every POST endpoint. GET is usually outside the gate; the controller often ignores the identity parameter and returns the caller's own object — that is still a useful baseline (it proves the route/method mapping).
- 300+ requests across 100+ endpoints is normal; thread it and log every response.
- **Size the matrix before launching it.** Requests = endpoints × params × payloads × methods, and the
  product explodes (540 endpoints × 15 params × 5 payloads × 2 methods ≈ 81k). At a 6s timeout that is
  hours, and a foreground call dies long before it finishes. Thread at 30–40, cap the timeout at 5–6s,
  and cut the endpoint set to the classes that can plausibly reach the sink (upload, export, preview,
  callback, anything taking a URL or a filename) instead of every route in the list. If the first run is
  still crawling after two minutes, kill it and narrow — do not sit on a matrix that cannot finish.

## 3. Test the whitelisted writes

Each gate-passing write is a candidate for a real bug. In order:

1. **Mass assignment**: add ownership/role/status fields (`customerId`, `userType`, `isVip`, `saleId`, `status`, `isIdentityAuthentication`) to the legal body and re-read the object. A field the server copies is a privilege or approval bypass.
2. **Status self-approval**: endpoints that create an approval record (`creatIdCard`, KYC, applications) often take a `status` column. Setting the approved value can satisfy downstream gates (withdraw, tax, card purchase) without the reviewer; verify by calling a gated flow and checking whether it now asks for the next input instead of "please verify your identity".
3. **IDOR**: resend with a target object id and diff against the no-param and random-param responses; a response byte-identical to your own data means the parameter is dropped (no IDOR), not that the target has no data.
4. **Password/identity writes**: password-change endpoints may require the old password only when the old-password field is present at all. Send the new password with no old field; if it succeeds, test whether an id/username parameter moves the effect to another account.

## 4. Report what the gate still lets through

- The matrix is the deliverable: endpoint × method × verdict, with the gate message quoted once as the class signature.
- Distinguish "gate passed" (validation error) from "exploited" (state actually changed). A 200 is not proof; re-read the object or run the dependent flow.
- Path tricks (double slash, `./`, `;`, `%2f`, `%252f`, case, `X-Original-URL`, `X-Rewrite-URL`) are normalized or rejected by the same filter — one pass to prove it, then stop.

## Pitfalls

- **A credential write silently revokes every live token.** Password/identity endpoints often respond `200 修改成功` and invalidate the caller's session server-side; the next unrelated request returns `403 登录令牌已失效` and reads like "auth is broken / whitelist closed". Re-login after every credential write, and re-baseline one known-good endpoint before interpreting further 403s — otherwise a single password test poisons the whole matrix run.
- **`200 提交成功` on a status field means accepted, not applied.** Approval creates (`KYC`, workstation, withdrawal, application) may accept `status` / `auditStatus` / `realNameState` in the body and drop them in the DTO whitelist; the response is still 200. Re-read the record and check the stored value before calling it a self-approval. Try the field names one at a time, not bundled — bundling cannot tell you which was filtered. **One account per variant**: approval creates are usually one-record-per-account, so the second submit on the same caller answers `已有记录` and a loop that reuses the account tests only the first variant while looking like it tested all of them; register a fresh account per field (or find the resubmit/update route) and confirm the returned record id changes.
- **Old-password failures that kill the session are a deliberate lock, not a bug to route around.** When a wrong old password returns "session expired" instead of "wrong password", the backend revokes on first failure; brute-forcing the field only burns the session. Record it and move on.
- **Let the validation ladder name the fields.** Successive `X不能为空` errors hand you the real schema (`oldPassword` → `confirmPassword`), which beats guessing `newPassword`/`password2`. Change one field per request and read which message advances.
- Do not conclude "all writes blocked" from 10 sample POSTs; the whitelist is per-path and includes non-obvious entries (address edit, avatar update, transfer, password change).
- Do not treat the gate message as a WAF block: no header (XFF/X-Real-IP/True-Client-IP), no origin, no proxy exit changes it. Chasing egress rotation is wasted time.
- The gate may be method-based, not path-based: the same route can answer GET normally and reject POST. Always try GET.
- A 500 with business text (`请求失败`) on a whitelisted path usually means a missing parameter or wrong context, not a dead route — vary one field at a time and watch which validation message moves.

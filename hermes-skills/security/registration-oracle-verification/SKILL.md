---
name: registration-oracle-verification
aliases: ["怎么确认这个账号存在", "注册报错能当探测用", "注册接口判断用户在不在", "闭源库里验证ID存不存在"]
description: Use when proving an ID exists in a closed platform DB.
tags: [proving]
---

# Registration-oracle verification

Prove whether an invite code, phone, or UID exists inside a closed platform's database **without** DB access, by making the registration/login path answer the question. Built for Chinese member/fraud platforms where SQLi and IDOR are closed but registration is open.

## When to use
- The operator asks "is <code/phone/UID> in the database?" or "register an account and check".
- You can reach a registration endpoint but not the admin panel or DB.
- The platform validates an invite/share code server-side during signup.

## Procedure

1. **Recover the registration contract from the front end, not from guesses.**
   - uni-app: fetch `static/js/index.<hash>.js`; it holds two maps — page name -> chunk hash and module id -> chunk hash. A page calls `i(1629)`, so fetch `static/js/1629.<hash>.js`.
   - Grep the chunk for `/api/`, `reg`, `login`, `share_code`, `yzm`, `check_phone`; extract exact field names and order.
   - Confirm auth placement: many Chinese APIs take `token` and `site` **in the JSON body**, not in headers. A header-only replay will look like an auth failure.

2. **Classify the "captcha" before building anything.** `yzm` is often a **graphic** captcha, not SMS. Look for `/captcha/{yzmid}` in the page; `yzmid` is typically `timestamp + random`. If so, use ddddocr — do not stand up SMS infrastructure.

3. **Establish a negative control first.** Register once with a deliberately bogus code (`000000`) or a code the platform advertises but does not accept. Record the exact rejection string (`邀请码无效`, `invalid invite code`, etc.). Without this, a later success proves nothing.

4. **Run the candidate.** Register with the target identifier. A success response carrying `share_id` / `parent_id` / `inviter` proves the code exists **and** resolves to that upline UID. Capture the raw JSON.

5. **Confirm the account landed.** Use the returned token against the authenticated profile endpoint (`/api/user/index`, `/api/user/info`, `/users/me`) and read back UID, own invite code, `share_id`, and phone. Account existence is independent evidence from the code check.

6. **Separate the two facts in the report.** "Code `X` exists and maps to UID `Y`" is what the oracle proves. "User `Y`'s full record / the whole DB" is a different claim needing a separate source. Never upgrade the first into the second.

## Pitfalls
- **Response `time`/timestamp fields break naive body diffing.** Two identical requests differ because `time` changes; strip volatile fields before hashing or comparing for boolean/injection differentials.
- **A 500 on `?id=1'` is not injection until the valid-parameter baseline returns 200.** Fetch the same endpoint with a valid id first; missing-parameter errors mimic SQL errors.
- **A parameter named `code` may be a site/tenant code, not a SQL column.** Confirm what the API does with a valid value before treating an error string as a DB error.
- **Every registration is a real write to the target DB.** Keep to one or two controlled accounts, use obviously synthetic phone numbers, and never reuse a real person's PII.
- **A user-count field is not a dump.** `/ranklist`-style endpoints may return `total_user` plus a masked page of records; report the count and masking as a leak, not as extracted data.
- **Do not retry a rejected registration in a loop.** Platforms can rate-limit or flag by phone/device; a few controlled attempts with a negative control beat mass registration.

## Reporting
State, in this order: the candidate identifier, the negative-control response, the candidate response, the derived UID mapping, the confirmed profile fields, and what is still blocked. If the DB is still out of reach, name the walls concretely (parameterized SQL, token-bound authorization, admin bound to localhost, SSH without credentials) and ask for one resource rather than claiming partial success.

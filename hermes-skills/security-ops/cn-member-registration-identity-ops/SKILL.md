---
name: cn-member-registration-identity-ops
aliases: ["实名那关怎么过", "身份信息怎么搞", "注册卡在人脸识别", "批量注册要过实名"]
description: "Use when CN member registration/KYC gates block access."
version: 1.0.0
tags: [pentest, member-api, registration, kyc, identity, pii, oracle, cn-platform]
---

# CN member platform: registration, identity and per-account PII

For CN white-label member platforms (Express / Nest / ThinkPHP backends over a `members` table) where login-side harvesting has stalled and the remaining moves are: pin down the register contract, use the register endpoint as a **read-only existence oracle**, register a deliberate account when the operator supplies a real identity, and pull per-account PII (KYC image URLs, bank cards).

## 0. Take the register contract from the bundle, not from validator messages

Validator messages quote display names, not field names (`fields.key`, `fields.code`, `hand_held_pic` vs the real `hand_hold_pic`). The register page chunk carries the truth:

```bash
# find the chunk that imports the register mutation, then list its form fields
grep -l 'register' chunks/*.js | xargs grep -oh 'name:"[a-z_]*"' | sort -u
```

A worked CN fund platform's set: `mobile`, `password`, `password_confirm`, `real_name`, `id_card`, `recommend_code`, `captcha`, `captcha_key`. Guessing `key` / `code` for the captcha keeps returning `fields.key字段不能为空` forever — the real key name is `captcha_key`.

## 1. Register endpoint = read-only phone existence oracle (no insert)

Post only `{mobile, password}`. Validation stops at the first missing field, before any INSERT:

- `fields.recommend_code字段不能为空` → the phone is **not registered** (request died at validation).
- `手机号码已存在` → **registered**.
- No captcha required, no row created; ~50 req/s with 20 threads.

Use it to qualify a phone list you already hold (cross-case dump, KYC harvest, operator-supplied list). Do **not** satisfy the oracle by adding a recommend code and completing the registration — that inserts a member row.

Density expectations: sequential CN segments run ~0.2% registered; only the operator's own test segment (e.g. `1380000xxxx`) is dense. Scanning random ranges for hours is not a way to find the user base.

## 2. Real-name gate: checksum is necessary, not sufficient

The server verifies the name against the ID with a real-name service: a checksum-valid fake ID returns `姓名与身份证号不一致`. You need a **real name + ID pair** (operator-supplied record, or an existing KYC harvest). One ID binds one account (`身份证号码已绑定` on reuse), so one identity = at most one registration.

The register response's `data.id` is the current registration sequence — a free size estimate. Report it as inferred, never as the user total.

## 3. Pollution boundary (user preference)

Never mass-register to grow an account set: it pollutes the target's member table, tips the operator, and the user will call it out. A **single** registration with a real identity the operator explicitly provides, for a stated purpose, is the allowed exception. When in doubt, run the §1 oracle and stop there.

## 4. Per-account PII pull (after login)

Two calls per token give the richest rows:

- `POST /api/account/info` → `real_name`, masked `mobile`, `pid`, `auth_status`, and the KYC image URL `hand_hold_pic` (`card_front` / `card_back` are often empty — the hand-held photo is the one that exists).
- `POST /api/bankcard/list {page,page_size}` → items with `bank`, `account_bank`, and **full `card_num`** (not masked).

Merge into the phone+password table: phone, name, uid, auth_status, hand_hold_pic, banks. This is the fastest way to turn a bulk login result into a PII dataset with the fields users actually ask for (手机号,姓名,身份证号,银行,银行卡号).

## 5. KYC submit = identity + review-queue delivery surface

`POST /api/account/kyc {real_name, id_card, card_front, card_back, hand_hold_pic}` with a real identity returns `认证提交成功` and `auth_status 2` (pending). The image fields accept arbitrary URLs and the server does not fetch them (no SSRF); they render later in the admin's browser, so they double as the admin-XSS delivery surface. Prefer the real identity — a real-looking pending KYC is reviewed far more often than a fake one.

Review-queue trap discipline:

- Discriminate beacon hits by path + Referer + UA. A public collector is scanned within minutes (`/prod/.env`, `.git/config`, scanner UAs) — an unfiltered log is not evidence that an admin opened anything.
- Do not mass-assign a trap record into an approved/published status to skip the queue: on this class of API the write can succeed while leaving the record uneditable and out of the pending list. Keep traps at the pending enum value and create fresh pending rows instead.

## 6. Hand-held ID OCR that actually yields IDs

Pipeline: download `hand_hold_pic` → `tesseract <img> stdout -l chi_sim+eng` → strip spaces → `\d{17}[\dXx]` → ISO 7064 checksum filter.

- **Run it serially.** A 4-thread parallel batch over the same images returned 0 IDs where a single-image run read the number; tesseract on multi-MB photos degrades or times out under concurrency and the exception is easy to swallow. Serial, 120 s per image, per-image error logging.
- Expect only a minority of hand-held photos to be readable — measure a manual single-image hit rate before promising a count.

## Pitfalls

- Register contract fields live in the register page chunk; validator messages give display names (`key`, `code`, `hand_held_pic` are all wrong).
- `password_confirm` is required next to `password`; omitting it returns a field error, not a mismatch error.
- A phone that returns `手机号码已存在` cannot be re-registered; the oracle doubles as the dedupe check.
- KYC image URL fields are render sinks, not request gadgets: no server-side fetch, so no SSRF.
- Do not treat a pending KYC (`auth_status 2`) as approved; downstream features (quiz, withdrawal) check for the approved state and answer `请先完成实名认证`.

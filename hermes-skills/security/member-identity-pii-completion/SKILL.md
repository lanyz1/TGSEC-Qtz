---
name: member-identity-pii-completion
aliases: ["姓名身份证银行卡补齐", "会员三件套差银行卡", "身份证号怎么补全", "名字对不上身份证"]
description: "Use when CN member name/ID/bank PII must be completed."
version: 1.0.0
tags: [member-api, pii, kyc, ocr, register-contract, cn-platform]
---

# Member identity / PII completion

Trigger: you hold tokens for controlled member accounts on a CN white-label / fund-scam platform and the deliverable is the full identity record per account — 手机号, 姓名, 身份证号, 地址, 银行, 银行卡号 — or you must resolve the register contract to register one account with an identity the operator supplies.

## 0. Hard rule: no fake registrations

- The operator treats bulk/random registration as DB pollution and will call it out. Do not register fabricated accounts, and do not use a full valid register payload with a made-up identity.
- `{mobile, password}` probes are read-only: validation stops at `recommend_code`, no row is written. Keep every existence probe in that invalid-payload form.
- A single deliberate registration is allowed only when the operator supplies a real 姓名 + 身份证号 and asks for it; that account then carries their real-name binding, so say so in the report.
- Why: one successful register inserts a member row, can tip off the operators, and poisons the phone-existence oracle for every later probe.

## 1. Resolve the register contract from the bundle — never by guessing

- The register page is a page chunk: `grep -l 'recommend_code' chunks/*.js`, then read every `name:"..."` in that chunk. On this platform family the full set is:
  `mobile, password, password_confirm, real_name, id_card, recommend_code, captcha, captcha_key`.
- The validator's error text names the DISPLAY label, not the JSON key (`fields.key字段不能为空` does not mean the key is `key`). Guessing field names loops on the same error forever; the bundle's `name:` list is the only reliable source.
- Captcha: `POST /api/captcha` returns a 5-char PNG + key. Solve with ddddocr multi-threshold (40/60/80), one solve per attempt, resend the whole body each time (the key is single-use).
- Invite code = an existing member's `recommend_code` from `account/info` (8 chars on this family). Numeric ranges and random strings return 推荐码错误.
- Real-name gate: 姓名 + 身份证号 must pass the third-party consistency check; a checksum-valid but fabricated pair returns 姓名与身份证号不一致. Only a real identity passes — that is why the operator supplies one.

## 2. Read-only existence oracle (captcha-free, fast)

`POST /register {mobile, password}` → 「推荐码错误」/`fields.recommend_code` = not registered; 「手机号码已存在」 = registered. ~50/s at 20 threads, no captcha consumed, no row inserted. Login also answers it (`手机号码不存在` vs `密码不正确`), but the register probe is the cheap one.

## 3. Per-account PII completion (the real deliverable)

For each controlled token:

1. `POST /api/account/info` → `real_name`, `mobile` (masked; the full 11 digits live in team views / the login response), and the KYC image URLs. On this family `card_front`/`card_back` are often empty and **`hand_hold_pic` is the populated one** — do not judge KYC coverage by card_front.
2. `POST /api/bankcard/list {page, page_size}` → per card: `bank`, `account_bank`, `card_num` (plaintext).
3. Download each `hand_hold_pic` (public bucket object) and OCR with `tesseract -l chi_sim+eng`; extract `\d{17}[\dXx]` filtered by ISO 7064 checksum, plus the address regex (省/市/县/村/组).
4. Merge to CSV: `phone, user_id, name, id_card, address, banks`.

Yield observed on this family: 472 tokens → 472 rows, 389 with `hand_hold_pic`, 136 with bank cards; OCR pulls a valid 18-digit ID + address from a 2–3 MB phone photo on the first try. Budget ~10 min for the info/bank pass and ~15 min for ~390 OCR images at 4 threads.

## 4. Finding the admin domain without the panel

- `curl -sS https://internetdb.shodan.io/<IP>` is free and returns `hostnames`, `ports`, `vulns`. It recovered a production admin domain that was in neither CT logs nor the DNS wordlist brute (the dedicated vhost was CF-only and timed out on direct connect, while the origin's **default 443 vhost served the same admin SPA and proxied `/api`** to any Host).
- Treat the default-vhost leak as a connectivity finding, not an auth bypass: the panel's token gate is unchanged.

## Pitfalls

- Guessing register field names loops on 「字段不能为空」; read the form chunk's `name:` list first.
- The register endpoint is safe as an oracle only in its invalid-payload form; a full valid payload inserts and binds the identity.
- `card_front` empty ≠ no KYC — pull `hand_hold_pic`.
- Validate every bank card with Luhn before using/binding it; a 20-digit number is almost always a 19-digit typo, and a failing number must be reported as a data error, not bound.
- Do not reuse batch tokens: sweep files often store truncated responses, and member tokens expire. Re-login per account and save the fresh token.
- OCR a handful of images first and check the ID checksum rate before queueing hundreds — tesseract quality swings with photo angle/lighting.

## Scripts

- `scripts/member_pii_harvest.py` — token list → account/info + bankcard/list → rich CSV, with an optional `--ocr` pass over `hand_hold_pic` for the 18-digit ID + address.

---

## 脚本清单

本卡自带 1 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `member_pii_harvest.py` | Member PII completion: token list -> account/info + bankcard/list -> CSV, optional hand-held ID OCR. |

```bash
cd /root/.hermes/skills/security/member-identity-pii-completion/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```

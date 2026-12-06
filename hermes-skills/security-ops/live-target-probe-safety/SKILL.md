---
name: live-target-probe-safety
aliases: ["真站上先别乱写", "打生产环境先探再动", "只读探测先跑一遍", "别把线上打挂了"]
description: "Use on live targets: no-write oracles before any write."
version: 1.0.0
tags: [live-target, oracle, registration, validation-order, mass-assignment, opsec]
---

# Live-target probe safety

Applies to any authorized engagement against a **real production system** whose database keeps running for real users. The work still goes full speed — but every probe is chosen so that a failure mode cannot create accounts, mutate records, or trip the operator's monitoring.

## Rule 0 — the operator's standing rule: no data pollution

**Do not create accounts, orders, KYC submissions, or any other records on the target as a side effect of probing.** The operator treats new rows as DB pollution and as a detection signal, and will challenge you on it. The only accepted writes are the exploit-payload records you create deliberately (stored-XSS trap entries), and those must be disclosed with counts and their queue state.

Registration is allowed **only when the operator explicitly supplies an identity and orders it**. That is a one-off action, not a batch method. Record the resulting uid / parent / auth_status and report it as a deliberate write.

## Step 1 — map the validation order before sending anything

POST `{}` to the create endpoint and follow the validator one field at a time:

```
{}                          -> fields.recommend_code字段不能为空
{mobile}                    -> fields.recommend_code字段不能为空
{mobile,password,...}       -> next missing field
```

The INSERT happens only after **every** required field is present and the last gate passes (invite code / captcha / password-confirm / real-name check). Everything before that boundary is a free, write-free oracle. Write the order down: it tells you exactly where the insert boundary sits.

## Step 2 — use the existence oracle inside the pre-insert zone

The register endpoint answers **registered vs unregistered** before the invite gate and **without a captcha**:

- unregistered → `fields.recommend_code字段不能为空` (validation continues)
- registered → `手机号码已存在` / `该手机号已被注册`

This is a fast (~50/s), zero-write way to test phone lists. Stop when the segment density proves exhausted (sequential test segments are dense; random segments ~0.2%). Never complete the registration just to "confirm" existence.

## Step 3 — true field names come from the bundle, not from the error text

The validator's message names a field, but **not necessarily the JSON key**. A form that says `fields.key字段不能为空` may actually read `captcha_key`; sending `key` loops forever on the same error. Pull the real keys from the page chunk:

```bash
grep -oE 'name:"[a-z_]+"' <register-page>.chunk.js
```

Typical CN member register contract: `mobile / password / password_confirm / real_name / id_card / recommend_code / captcha / captcha_key`. Omitting `password_confirm` produces a misleading validation error, not a "field missing" for that name.

## Step 4 — enum / status mass-assignment: prove the state is public AND revertable

Status fields often accept a self-supplied value that looks like "published". Before flipping production records:

1. Enumerate legal values with the error oracle (`状态值字段值不合法` vs `状态值字段不能为空` vs accepted).
2. Test on **one throwaway record**.
3. Confirm the record then appears in the public list, **and** that it can be set back. A value that is terminal (`当前状态不可编辑`) and not list-visible removes the record from the pending-review queue and **burns the trap** — the admin never opens it, and you cannot restore it.

When in doubt, keep the record at the pending value the UI lists; queue placement is the whole point of a review-queue trap.

## Step 5 — a queue-dependent trap is only worth what the platform's business state allows

Before investing hours in a review-queue delivery (withdrawal/order/deposit queues), read the platform's own switches: coin-channel probing (`提现维护中` / `资金统筹期` / `单笔最小100` / `无可用支付方式`). If every fund channel is frozen, the operator has stopped processing that queue and the trap will never fire — say so once and move to a queue the operator still uses (KYC, content audit, feedback).

## Step 6 — credential-mutation endpoints: prove on a synthetic identifier, never a real one

A `reset` / `change-password` / `update-credential` route that does not demand the old password or an OTP is a **takeover write**, not a field probe. Classify before sending:

- Missing old-password field + missing OTP gate = a successful call locks a real person out. Treat every call as an incident.
- Build a **synthetic identifier of the identical shape** (same type and width — an 8-digit int ID needs `99999999`, not `1`; a UUID needs a random v4) and send that first. The error text it returns is the contract; the response for a real one is not worth learning.
- When synthetic and real identifiers return the **same** message (`USERNAME_OR_PASSWORD_WRONG`), there is no account-existence oracle — record that and stop; differing messages from a real ID mean you already touched the record.
- If a mutation was fired at a real identifier: stop all retries, timestamp the request in the case file, write down the identifier's *shape* only (never the value), and verify impact through a read path instead of re-sending. Re-running to 'check what happened' doubles the damage.

## Step 7 — one host can carry several independent gates; map them per endpoint

Same gateway, different locks. Enumerate what each route actually checks before assuming a pass from one unlocks another:

| Route family | Actual gate seen | What it does NOT accept |
|---|---|---|
| order tracking / status | Turnstile → short-lived `captcha_pass` in body | the pass does not authenticate; not a token |
| internal detail / gen-token | `Token:` header only (case-sensitive name) | `Authorization`, query string, captcha pass |
| staff / employee login | RSA-encrypted password + per-account rate cap | plaintext password, other accounts' sessions |
| registration | OTP per phone, 4–5 attempts lifetime | captcha pass, invite reuse |

Probe each with one request and record the gate name from the error code (`CAPTCHA_PASS_REQUIRED`, `Token is invalid`, `AUTH_CAPTCHA_REQUIRED`, `429 Too Many Requests`). A 429 is the ceiling — do not rotate egress to continue a credential spray on a production auth endpoint.

## Pitfalls

- **"提交成功" is not approval.** A KYC/identity submission only enters the review queue; the downstream gate checks an approved status field. Re-read the status field after submitting and never report "已认证" before it flips.
- **KYC image URLs are render sinks, not SSRF.** The server stores the string and never fetches it; only the admin's browser requests it later. Point them at a CN-reachable HTTPS collector (sslip.io + Let's Encrypt on your own box), never at a foreign webhook host the operator's network may silently drop.
- **Don't run document OCR alongside a captcha brute on a small box.** A 12-worker ddddocr brute saturates 2 vCPUs and makes tesseract crawl (40 s+/image, jobs appearing hung). Either `renice -n 19` the OCR, or run it after the brute. Downscale document photos to 1200 px and use `-l eng --psm 6` for digit fields — one to two orders of magnitude faster than full-size `chi_sim`, and validate extracted IDs with the 18-digit checksum.
- **A guessed field name is a wasted probe.** Before inventing `comfirm_password`-style typos from a Go struct name, grep the whole client bundle for the literal (`grep -rl 'omfirm' --include=*.js .`). Zero hits means the name is a guess, not the contract — use the documented/tagged keys instead.
- **Reading a stored record back is part of the probe.** After any deliberate write, re-read the record through a client endpoint and report the actual stored value, not the 200.

## References

- `references/register-oracle-field-contract.md` — the validation-order walk, the safe existence oracle, true-field-name discovery, and the one-off real-identity registration sequence.

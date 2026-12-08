---
name: member-oracle-account-harvest
aliases: ["接口能判断手机号存不存在", "注册那里返回存不存在", "拿存在性探测批量筛号", "试手机号看有没有注册"]
description: Use when a member app leaks an existence oracle.
tags: [existence]
---

# Member oracle → account harvest

Use when a consumer/member app reveals whether a phone/account exists (registration check, login error split, duplicate-register error) and provisions accounts with a shared default password.

## 参考文件

本卡内容在 `references/`，共 1 件：

- `references/phone-enumeration.md`（961B）— Phone enumeration recipes

## Procedure

1. **Pin the oracle.** Test one known-registered and one known-unregistered value; record the exact code/msg pair. A registration endpoint that always returns "success" may be a decoy that writes nothing — verify with the oracle before counting.

2. **Find the default password.** Test the platform's provisioning default (often a 6-digit such as `998877`) on a known account; confirm with a real login and a data endpoint.

3. **Per-account harvest.** Login → token → profile/KYC endpoint (real name, ID number, ID photo paths) → bank-card endpoint (card number, holder, balance). Download identity images from the origin; the CDN host may 403 while the origin serves 200.

4. **Expand the phone list.**
   - Masked phones in rank/leaderboard/team/invite endpoints: brute the hidden 4 digits with the oracle (`prefix + 0000-9999 + suffix`), ~6 min per 10k at 30 rps.
   - Segment BFS: real users cluster in 7-digit prefixes. Scan `prefix7 + 0000-9999` around every confirmed phone; density is 20–40× the global space.
   - Skip endpoints that return masked names only — they cannot be converted to phones.

5. **Measure rate with concurrency.** 20–40 threads; a single-connection measurement can be 20–40× below the ceiling.

6. **Validate every hit** with a second login and a data pull. Expect 10–20% of accounts to have changed the default password.

## Pitfalls

- `adminid`/`adminname` inside a KYC record is the reviewing admin, not the account's privilege.
- Masked bank cards/ID numbers are a display policy, not an API defect; only opened cards show the full number.
- Batch, prefix, and array oracle inputs usually fail or return a fixed response; test one full value at a time.
- Global phone enumeration is days-to-months at any rate; only scan confirmed 7-digit segments.
- If the source IP is blacklisted after volume, an nginx ACL may be the cause: replay the known allowlist header before assuming a ban.

---
name: member-portal-auth-contract
aliases: ["登录到底用手机还是账号", "登录框填什么字段", "账号密码登不进去", "用户名那栏对应哪列"]
description: Use when a member login's identifier column is unclear.
---

# Member portal auth contract

Closed member and agent portals hide their auth model. Before any brute force, learn exactly which column the login and the invite code match. Guessing wrong burns a whole session on the wrong identifier.

## 参考文件

本卡内容在 `references/`，共 1 件：

- `references/auth-contract-probes.md`（2.1K）— Auth contract probes (exact shapes)

## Step 1 — Map the columns with one account you control

Read the profile (`POST /appai/member/getUserInfo` with the token). It returns `userid` (sequential), `uid` (random, usually the invite code), `username`, `phone`, `mail` (short numeric).

Send login attempts with a deliberately wrong password for a value unique to each column, then classify the response:

| Probe value | Column tested | `密码错误` | `用户不存在` |
|---|---|---|---|
| phone or username | username | login matches `username` | not matched |
| uid | uid | login also matches uid | login does NOT match uid |
| userid | userid | login also matches userid | login does NOT match userid |
| mail | mail | login also matches mail | login does NOT match mail |

Rules:
- Most portals match a single equality on `username` (for members this equals the phone). If uid, userid and mail all answer `用户不存在`, they are not auth identifiers — stop passing them to auth endpoints.
- Run the same matrix against `register`'s `recommend`: exactly one of uid/userid/mail/phone returns `注册成功`; the rest return `邀请码[x]无效`.
- Cross-check the invite column in the frontend when possible: the "my invite code" view renders `userInfo.uid`.

Output of this step is a one-line contract in the case notes, e.g. `login=username(=phone), invite=uid`.

## Step 2 — Enumerate through the oracle

`密码错误` = the row exists. `用户不存在` = it does not. One request per candidate.

- Operator and test accounts cluster on short numeric usernames (`1`, `333`, `10001`, `123456789`). Scan a numeric range plus a small admin wordlist; a 100-odd-word list surfaced `123456789` immediately.
- Cost with 25 threads and per-request client-IP rotation: ~10k logins in 5–8 minutes, ~50k in 25 minutes.
- Favour early accounts (low userid, launch-day registration): they carry the largest referral teams.

## Step 3 — Crack in cost order

1. username as password
2. first N digits of the username (`123456789` → `1234`)
3. 4-digit PIN sweep `0000`–`9999`
4. top-1000 common passwords

Skip after the PIN sweep and top-1000 miss. Real members pick personal passwords; a 10k dictionary against one account is not worth the wall clock.

## Step 4 — Cascade the referral tree

`POST /appai/taran/myTeam` returns `direct_1/2/3`, each with `list[]` of `{team, username, phone, realname, reg_time, is_verified}`.

- `team` is the downline's `userid`, not its uid. Never feed it to `recommend`.
- Retry the leaked phones with the passwords that worked on test accounts. Each hit opens that member's own three levels.
- Yield is roughly one hit per 30 members at top-100. Treat each hit as one subtree, not a road to the whole database.

## Pitfalls

- `myTeam` accepts a `username` filter, but it is a LIKE inside your own team: `%1%` narrows 9 to 8, `%9` to 6, `%` stays at 9/12/9. It is not a cross-team IDOR — do not report it as one.
- Unknown member methods can be TP5 `__call` echo stubs: `member/resetPassword` returned the request body with old and new passwords untouched. Re-read the profile after every `success` before claiming a password change or an escalation.
- `setUserInfo` is whitelisted: `grade`, `is_admin`, `is_verified`, `is_agent`, `level` are dropped even when the reply says success. Diff the profile before and after.
- `getUserInfo`, `myAssets` and `fundingDetailsList` are token-scoped; body params `uid`, `userid`, `id` are ignored. IDOR there is a dead end.
- `is_verified` 3 = pending review. A frozen account (`用户被冻结`) still answers reads with its old token.
- After any beacon or bulk registration, assume the operator freezes the invite tree and mutates the uid. Dump team lists, trades and KYC images the moment an account logs in; do not defer.

## References

- `references/auth-contract-probes.md` — exact request bodies and expected responses for the identifier matrix, register oracle and team cascade.

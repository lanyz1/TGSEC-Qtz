---
name: invite-code-graph-traversal
aliases: ["邀请码能换出用户编号", "顺着邀请码翻会员", "邀请码和uid对得上"]
description: Use when invite codes gate member signup.
tags: [signup, codes]
---

# Invite-code graph traversal

## 参考文件

本卡内容在 `references/`，共 1 件：

- `references/registration-endpoint-reversing.md`（3.9K）— Registration endpoint reversing (CN member apps)

## When to use
- Registration requires an invite/promotion code and members form a parent tree (`parentId`, `parentPath`).
- You can read your own `id` and `inviteCode` from the member profile endpoint.
- You need the upline's identity (phone, realName, team size) or higher-tier accounts without cracking passwords first.

## Procedure

1. **Collect id/code pairs.** Register or use at least three accounts spread across id ranges. Login, decrypt the profile response (it is commonly AES with a server key wrapped in an RSA header), record `id`, `inviteCode`, `parentId`, `agentGrade`, `memberType`.

2. **Diff for a linear mapping — and stop if there isn't one.** Compute `inviteCode - id` (or `inviteOut - id`) for every pair. A constant difference D means `inviteCode = id + D`. Seeded low-id ranges and later ranges can differ by one — probe D-1, D and D+1 against a known target id, and accept whichever registration returns success.

   **Three or more pairs, three different D → there is no formula.** Codes are independently issued random strings. Do not keep hunting `uid+offset`, and do not treat ancestor-uid zero-padded (`000240` for uid 240) as a near-miss — that returns `INVITE_CODE_INVALID` because the column is not the id. Switch to the random-code oracle in step 2b.

2b. **Random `inviteOut` is still a registration oracle.** Pretty 6-digit codes and zero-padded values are often other members' already-issued `inviteOut`, not `uid=code`. Registering with a hit attaches you under that parent; read `parentId` / `parentPath` / Nest `genTeamRelation.find` (`path`, `grandparentId`) to map branches and the tree root. A hit does **not** prove an arithmetic mapping — never take the new parent's uid, zero-pad it, and spray that as the next code.

   When `teamInfo` / `parentInfo` only list **your** downline and refuse to echo the parent's phone, the oracle's product is attach-point + path, not an upline phone dump. Do not wait for a `parentUsername` field that this build does not emit.

2c. **`GET /api/invite/info?userId=` directory (Nest / similar).** If the SPA or apk paths expose `inviteControllerGetInviteInfo` / `/api/invite/info`:

   - Any **member** token + `userId=<uid>` often returns `{ nick, inviteCode, androidDownloadUrl, iosDownloadUrl }` with **no phone**.
   - Valid uid → nick+code；invalid → business error like 「用户不存在」. Seed/leader uids return title-style nick（领航人-真名）and usable invite codes for registration climb.
   - Prefer **known-uid dense enum** (ids from team dumps, cracked hits, climb parents) over sweeping empty mid-ranges once hit rate collapses.
   - Treat returned download URLs as new asset surfaces: resolve DNS, Host-matrix `admin.`/`api.`/`pc.`, and fetch the APK/H5 for more backends.
   - Pair with `genInviteCodePool/find`: member token may open it, but **Scoped can freeze the list at ~20 rows** no matter page/skip/where — do not page forever; use invite/info per uid instead.

2d. **Egress when register IP is banned.** Socket-level bans ignore `X-Forwarded-For`. Use Tor (`socks5h://127.0.0.1:9050`) or a verified residential exit; rotate NEWNYM between registrations. Captcha still needs fresh key+OCR each try. Platform-wide messages like 「当前注册人数较多」are global rate limits — back off and retry later; they are not invite-code failures.

3. **Probe the target (linear-D builds only).** Register a throwaway account with `promotionCode = target_id + D` (send `invite` with the same value too; builds differ on which field they read). On success, login and call the parent-info and team-info endpoints: both return the parent's `id`, `username` (phone), `realName`, `inviteCode` and `teamNum`. One registration = one identity disclosure. Skip this step when step 2 showed D is not constant — use 2b instead.

4. **批量枚举（要成规模时）.** 把 `teamSubordinate` 的 member id 切成 N 片（如 4×~2k），每片独立脚本、5 线程、每次注册轮换一个 HTTP 出口；每片写自己的 `agent_scan_<start>.jsonl`，最后按 `parentId` 去重。团队会员里代理占比可到 70%（本类样本 7933 人命中 5745）。任务派给多个子代理时，子代理会各自再拉一份同名进程——先 `pgrep` 查重，每片只留一个，否则线程数和代理争抢把成功率打下来。

5. **Climb and spray.** For each discovered parent phone, try the platform default password first — CN agent platforms frequently share one weak six-digit default across staff and agent accounts — then candidates derived from name pinyin, phone tail, id-card digits and invite code. Login, read role fields, then parent-info for the next hop. Repeat to `parentId: 0`.

5. **Triage roles.** `memberType` 0 = member, 1 = agent/staff; `agentGrade` 0-1 = top of tree; `parentId: 0` = root. Record `totalNum`/`registrationNum` for team size and wallet balances as impact evidence.

6. **Map the largest team.** `teamSubordinate?level=1..3` (or `member/subordinate`) returns member id, masked phone, full realName for KYC-verified rows, and per-level totals. Collect each level separately — never compare a cumulative count against a per-level total, or pagination stops early and you silently lose rows.

## Pitfalls
- **恒量 D 要带全.** `inviteCode = id + 66666787/788`，批量脚本里写成 `id + 788` 会全部返回“邀请码错误”，和真实无码无法区分。先用一对已知的 (id, inviteCode) 校验 `D = code - id`，再全量跑。
- **“邀请码错误”可能是限频伪装.** 同一出口连续注册后，服务端会用邀请码错误/操作频繁等不同文案掩盖 IP 级限频；X-Forwarded-For 伪造不解除（按 socket/出口 IP 计）。换真实出口重试同一个已知有效的码；能成功说明是限频，不是码错。
- **注册被码挡住时先试低号默认码.** 平台根账号的码常是小顺序号；`100001`、`100000`、`888888`、`123456` 逐个试，成功注册的响应里通常直接带 token，不必再登录。
- **teamInfo 的 parentUsername/parentRealName 是明文.** 即使团队列表把手机号/姓名打了码，新账号的 teamInfo（以及 parentInfo）仍回吐上级完整手机号+真名；这才是 oracle 的出口，别只盯团队列表。
- Invite codes may be issued only to agents; regular members' codes are random or absent. Registering with a computed code for a regular member returns an invite-code error — confirm the oracle's scope before planning a mass de-mask.
- **Pretty-code / zero-pad hit ≠ `uid=code`.** Six-digit pretty numbers and `000xxx` are often someone else's already-issued random `inviteOut`. Zero-padding the hit uid as the next invite code dies. Once `(id, inviteOut)` pairs scatter on D, stop solving and scan that same 6-digit space for pretty codes and zero-pads.
- **Team endpoints that only list your downline will not dump the parent's phone.** If `teamInfo`/`parentInfo` omit `parentUsername`, the attach oracle's product is `parentPath` plus extra roots, not an unmasked upline. On Nest builds, child `genTeamRelation/find` still yields `parentId`/`path`/`grandparentId` — use that to identify the root uid, then `invite/info?userId=root` for the root invite code.
- **`invite/info` is not a phone de-mask.** It yields nick+inviteCode only. Combine with registration climb or cracked-tree members for phones; do not claim full PII from invite/info alone.
- **Code-pool list size lying.** `genInviteCodePool` may advertise a huge `total` while every page returns the same first N rows — treat as Scoped, switch to per-uid invite/info.
- Your own login overwrites the target's `loginIp` when you send `X-Forwarded-For`. Capture `registerIp`/`loginIp` before logging in as that account.
- Registration is rate-limited per phone and IP: rotate `X-Forwarded-For`, use a fresh phone, OCR the captcha, space attempts ~2s. Consecutive attempts trigger the platform's "do not register frequently" error.
- Mass assignment of `memberType`/`agentGrade`/`parentId` in register or edit-profile requests is ignored by DTO binding in RuoYi-style apps; the new account's grade is derived from the parent (parent.grade+1). Do not plan around minting a higher grade.
- The admin panel is usually a separate `sys_user` table. A `memberType=1`/`agentGrade=0` member token still gets 401 on panel admin APIs. Member-tree top is not panel admin.
- Team-list phone masking is server-side. Real names may be full for verified members while phones stay masked; a masked list is not worthless, and a full name does not imply a full record.

## Verification
- Parent-info `id` equals the target id and `username` is a phone number; team-info `teamNum` > 0.
- The account you registered can login and its `parentId` equals the target id.

## Support files
- `references/registration-endpoint-reversing.md` — driving encrypted register/login endpoints, captcha OCR, field names from the SPA bundle, bundle truncation checks.

---
name: member-tree-invite-climb
aliases: ["邀请码里带会员id", "改邀请码能爬到别人", "邀请码规律怎么找", "顺着邀请码往上翻"]
description: "Use when invite codes encode member IDs; climb the tree."
version: 1.0.0
tags: [invite-code, member-tree, parent-info, default-password, cn-platform, data-scope]
---

# Member-tree invite climb

Use when a CN member/fund/agent portal exposes invite codes, parentId/parentPath and team endpoints, and the goal is top-level accounts or the full member table. The code is often an arithmetic function of the member id, which turns registration into a directory oracle for the upline.

## Hard rules

- Verify the offset on the target before bulk use: solve it from two or three (id, inviteCode) pairs you already control. A formula from another deployment is worthless.
- **If three pairs yield three different offsets, there is no arithmetic code.** Stop solving. Pretty 6-digit and zero-padded values can still be other members' independently issued `inviteOut` — registering with them attaches you under that parent and reveals `parentPath` / extra roots. A hit does not prove `uid=code`; ancestor-uid zero-padded as the next code is usually `INVITE_CODE_INVALID`.
- **After random-code attach, read relation path immediately.** Child login → `genTeamRelation/find` (or equivalent) for `parentId`/`path`/`grandparentId`. One wave of leader-code attaches can expose the whole seed layer and the single grandparent root without ever cracking those leaders.
- **Directory without attach:** if `/api/invite/info?userId=` exists, bulk it on known uids for `nick`+`inviteCode` before burning register quota. Nick is not official realName — store supplemental only.
- The oracle maps **agents**, not all members. Late/regular members get random codes; an invalid code proves only that the id is not an agent. When every owned pair is already random, the remaining oracle is scanning that same-width code space, not computing D.
- Stop at the member API ceiling. A member token — even `memberType=1`, `agentGrade=0`, `parentId=0` — is scoped to itself. The full member table lives behind the admin panel's `/agent/member/list` or the DB; do not report a member token as a full dump.

## Procedure

1. **Collect pairs.** From any account you control call `parentInfo` and `teamInfo`: both return the direct parent's `id`, `username` (phone), `realName`, `inviteCode`. Three pairs are enough.
2. **Solve the offset.** Compute `inviteCode - id` for each pair; a constant offset (e.g. 66,666,787 for low ids) means the code is arithmetic. Confirm with one registration before looping.
3. **Register under a target id.** Fresh phone + OCR captcha + `promotionCode = targetId + offset`, via the member app's register endpoint. On success, login and call `parentInfo`: it returns the target's phone and real name. This is the de-mask.
4. **Walk the low-id range.** ids 1..N are the platform's seed/staff/test accounts; early ids often use short, pretty phone numbers. Map 10–25 of them, checking `memberInfo` for `memberType`, `agentGrade`, `parentId`.
5. **Spray in waves — do not re-burn the saturated top-weak list.**
   - **Wave 0 (provisioning default):** `123456` first on low ids / agents. Then `aa123456` / `a123456` / `12345678` / `111111` once across the named set. Once a wave's hit rate collapses, **exclude those passwords from later rounds** — re-spraying them is pure rate-limit waste.
   - **Wave 1+ (beyond top weak):** rebuild remaining phones from the team dump minus cracked phones, then run a **two-phase** spray:
     1. **TOP-N by welfare/agent** (e.g. 500): cheap name-pinyin **first**, then phone-derived, then a short new-fixed list.
     2. **Bulk remainder:** phone-derived + new-fixed only (no pinyin — cost × hit rate is bad on the long tail).
   - **Phone-derived order:** `phone[-6:]`, `phone[-8:]`, full `phone`. Full-phone passwords cluster on un-KYC / late rows; last6 is sparse after an earlier last6 wave; last8 is often empty.
   - **New-fixed beyond top weak:** `Aa123456` (case still hits after `aa123456` saturates), `888888`, `666666`, then thin follow-ups `a123456` / `000000` / `112233` / `123123` / `654321` on the long tail. Skip `qwe123`/`abc123` unless a sample hit proves them on this population.
   - **Name pinyin (TOP-N only):** pure 2–3 Hanzi `realName` only. Prefer `initials + "123456"` (highest yield), then `initials+"123"`, `full+"123456"`, `full+"123"`. Drop bare full/initials unless length 4–16 and you still have budget. Use `pypinyin` (`lazy_pinyin` + `Style.FIRST_LETTER`). If a fat pinyin+suffix matrix stalls progress with near-zero hits, **kill and thin** to `initials+123456`/`+123` + phone tails + the short fixed+ list — do not keep a heavy candidate set burning the IP budget.
   - **Partial + merge discipline:** write hits only to a round-local file (`named_hits_<round>.json`); never clobber the master hit ledger while other spray/crawl jobs run. Resume from the partial. Merge into the master **by phone key** under a file lock; rebuild `remaining` from the team dump, not a stale snapshot. Concurrent sibling jobs (blind spray, XSS collector, IDOR) stay alive — kill only the spray process you own.
   - Login rate limits are per IP; rotate real egress (Tor/residential). `X-Forwarded-For` alone often does nothing. Local IP banned on register → Tor socks; NEWNYM between accounts.
   - Leader-only pinyin/short-dict sprays often **zero out** after the population has rotated secrets — do not keep expanding the same 15 phones; spend budget on denser invite/info + tree redo of already-cracked fat parents.
6. **Classify the ceiling.** `memberType=1` + `agentGrade=0` + `parentId=0` is the top **member-level** role. `memberType=2` usually does not exist. The panel's admins are a separate `sys_user` table — these tokens do not open `/agent/*`.
7. **Size teams before dumping.** `teamSubordinate?level=1..3` returns per-level totals and full `id` but masked phone (`174****3678`); `realName` is full only for `areRealname=1`. Phone masking is server-side for every role.
8. **When the next hop is the admin panel**, read `references/panel-502-triage.md` before assuming the panel is absent or blocked.

## Pitfalls

- `memberInfo`, `parentInfo`, `teamInfo` silently ignore `memberId`/`id`/`parentId` params. The response is always the token's own object — not an IDOR. Test by comparing two param values before claiming one.
- Registering under id X returns **X's** phone (X is the parent of the new account). To de-mask member Y, use Y's own code; an invalid code means Y is a regular member with no agent code.
- Do not overwrite `loginIp` on accounts you want to fingerprint: every login writes the current client IP (including a random `X-Forwarded-For`). Read `registerIp` and `loginIp` before spraying, or the original operator IP is lost.
- `teamSubordinate` pagination totals are per level; accumulating across levels against one total silently truncates the dump. Collect each level into its own list and paginate against that level's total.
- For multipart upload endpoints, mine the SPA bundle for the field name (`uni.uploadFile ... name:'avatarfile'`, `FormData.append('...')`). A wrong field name returns a generic `服务异常`, not a missing-field error.
- When downloading a bundle for route/field mining, compare `Content-Length` with the bytes on disk; a truncated response hides the app code and chunk map. Resume with `curl -C -`, then grep.
- A member-level token's list endpoints are all token-scoped — including `memberBalanceChange`, `recharge`, `withdrawal`, `bank/getInfo` and team lists. A 0-row response for another member's id is scoping, not a missing record.
- After top-weak saturation, do not pad the next spray with the same `123456`/`aa123456` set — expand phone tails / full phone / case variants / TOP-N pinyin instead. Re-running a dead wave burns the IP budget and yields near-zero new phones.
- Pinyin only on short pure-Chinese `realName` in the high-welfare slice. Team-nick strings (`张三~李四~某某团队`) are not passwords; strip to the realName field before generating candidates.
- A merge that reports `added=0` with every partial phone already in the master is success (another job already merged), not a failed spray — count by `source=` on the master and by the partial file length, not by the merge delta alone.

See `references/named-phone-pinyin-spray.md` for the candidate matrix and phase split.

## Verification

- `parentInfo` returns the expected `id` and a phone that is not masked.
- `memberInfo` shows the expected `memberType`/`agentGrade`/`parentId`.
- The token works on `memberInfo` and `team` endpoints; if it fails on `/agent/*`, that is the separate panel table, not a bad token.

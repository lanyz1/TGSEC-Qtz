# ID columns, table sizing, and invite-code oracles

## The three ID columns (do not conflate)

A CN member table commonly carries all of these at once:

| column | shape | role |
|---|---|---|
| `id` / `userid` | sequential int (e.g. 102144, 102145) | primary key, appears as `team`/`userid` in list APIs |
| `uid` | random 6-7 digit string (e.g. 2075989) | **invite code**, shown as "my code" in the app |
| `phone` | 11-digit mobile | login username |
| `mail` | random 6-digit string | internal message box id |

Consequences:
- Scanning `id` 1..50000 finds only the handful of seeded rows and falsely proves an empty DB. The real table can be 100k+ rows keyed by uid/phone.
- The register `recommend`/`code` field matches `uid` (random 7-digit), not `id` and not `userid`. A 6-digit official code in the settings table is often dead.
- `userid` is the sequential one: create two accounts and diff it to size the table (delta between the two new rows = current row count).

## Register oracle (public, no token needed)

`POST /<module>/member/register` with `phone,password,re_password,recommend,realname,identity_id`:

| response | meaning |
|---|---|
| `邀请码[X]无效` | code does not exist — wrong column or dead code |
| `请填写正确的身份信息!` | **code is valid**; ID card failed format/checksum |
| `该实名认证信息已存在,不可重复!` | code valid, ID valid but already used |
| `注册成功` | account created — log in and pull `getUserInfo` |

The jump from "邀请码无效" to "请填写正确的身份信息" is the proof the invite gate passed.

## Login oracle

`用户不存在` vs `密码错误` gives account existence. The login may accept only the phone plus a few seeded numeric usernames — test a uid you own before spraying: if it returns `用户不存在`, uid is not a login key and a uid spray is wasted.

## Token scoping

Member APIs take `token` in the body and resolve `userid` from the token; `uid`/`userid`/`id` sent in the body are ignored. Do not burn hours on IDOR against profile/asset/order endpoints — confirm with one request that the parameter changes the response before fuzzing variants.

## Admin-adjacent surfaces worth one pass

- `system/backData` style config dump (settings, channels, kefu, download hosts) is usually unauthenticated.
- `member/setUserInfo` is field-whitelisted (realname/identity/images); mass-assignment (`userid`, `grade`, `is_admin`) is rejected.
- Upload STS from `oss/sts` is PutObject-only; `ListObjects` returns `AccessDenied` (ImplicitDeny).

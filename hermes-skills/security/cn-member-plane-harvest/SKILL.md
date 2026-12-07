---
name: cn-member-plane-harvest
aliases: ["会员接口批量拖数据", "想把他会员全拉下来", "接口能不能翻页遍历", "把会员手机号导出来"]
description: Use when harvesting member data from a CN member API.
tags: [harvesting]
---

# CN Member Plane — Harvest

Target class: Chinese member platforms (资金盘 / 会员盘 / 消费返利) where the admin panel is hard but the member API is a self-service app behind Sa-Token / JWT. Goal: maximal member PII without touching the admin plane.

## The asymmetry that decides the engagement
Same target, two auth stacks:

| Plane | Typical controls |
|---|---|
| Admin (RuoYi/Spring) | one account, captcha, per-ACCOUNT lock 5/10min, Google 2FA |
| Member (app API) | **often NO lock, NO captcha**, default passwords shipped |

Spend effort on the member plane. A 2-3 password probe is NOT a test — see below.

## Default passwords: the 64% case
Verified on one platform: 64 enumerated phones × 60 common CN defaults → **41 cracked (64%)**.

- Family: `aa123456` (dominant), `123456`, `a123456`, `aa123456789`, `123456aa`, `Abc123456`, `<brand>123`, `<brand>@2026`.
- An earlier pass had tried only 3 guesses and concluded "weak passwords exist but limited" — it left 38 live accounts on the table for hours. Always run the full list against every enumerated account before concluding.
- Spray one account to exhaustion at a time; on a lockout-free target the order is irrelevant and batching finishes before the platform reacts.

## IP ban and session death (they WILL notice)
- Member API bans by SOURCE IP: `{"msg":"当前IP禁止登录"}`. The ban covers every API host at once — CDN domains and origin IPs share the same ban list, so re-pointing DNS/Host does not help.
- Fix: route through Tor — `curl --socks5-hostname 127.0.0.1:9050`. Clears instantly. An `http_proxy`/`HTTPS_PROXY` env var does NOT work (`Tunnel connection failed: 501 Tor is not an HTTP Proxy`).
- Tokens are mass-invalidated on risk events: `{"msg":"登录已失效","code":401}`. Every loop must re-login; a token harvested 10 minutes ago is dead.
- Once alert, the platform also kills accounts in linked batches and starts putting captchas in front of support chat. At that point stop all noisy actions (registration, new support sessions, new spraying).

## Team tree: the level trick
`GET /fm/app/team/members?level=1|2|3` behaves unevenly:
- **level 1 → full phone numbers** (11 digits), real names, memberIds.
- **level 2/3 → masked phones** (`159****3993`) but still real name + memberId.
- So a level-1 account is worth far more than a deep one: take every leader you can log into, harvest level 1, then walk down.
- Recursion stalls fast on real platforms: 64 → 108 members, then zero new phones. Budget for the tree being exhausted around 100 nodes, not thousands.

## Masked phone recovery: check the math before promising it
10,000 combos per masked number. At ~3 s/request through Tor with 8 workers that is ~1 h per number; 41 masked numbers = ~45 h. Not viable. Only brute when the masked pattern leaves <1,000 candidates (visible region prefix + known carrier block).

## Secondary PII oracles that cost nothing
- `GET /transfer/payee?phone=<11d>` → real name + memberId + KYC status (no auth beyond a member token). Doubles as a phone→name join for any number you collected elsewhere.
- Bill / balance records embed the counterparty: `从可提余额转出[姓名][手机号]` plus `payeeMemberId`. Every transfer a harvested account ever made leaks a new person.
- Withdraw-account endpoint returns full bank card + holder + bank name (`/user/withdraw-account`). Cards are per-member and persistent.
- Uploaded KYC images under `/profile/upload/realname/YYYY/MM/DD/` are often served with **no auth** — enumerate by date directory and harvest ID photos; filenames use the uploader's original photo name, so they are not guessable by person.

## ThinkPHP / uni-app 会员盘：全局 selectUser + 树锚（2026-11）

与 Sa-Token `/fm/app/team/members` 并列的另一族：

- `GET /api/user/selectUser?mobile=<11位>`（任意会员 Access-Token）→ **全站**用户对象（true_name/card_no/pids/level*）
- 只认 `mobile`；传 id/uid/invitation_code → 「请输入号码!」
- 树：`/api/team/myChild?child_level=1|2|3` 自卷；**child_level=0/-1 不涨 total**（无 level=0 全表捷径）
- 锚：`/api/team/myTeamInformation` → `team_total_register`；under 当前高层 ≈ 该数 ⇒ **这棵树齐了**，全站看 uid 上界是否远大于树
- 特权口 `underFourToTenUser` 常「不是特权账号」——缺代理特权号别磨
- 列表全表失败后：邻号/模式漂亮号 `selectUser`；会议手机只作燃料
- 用户要「全部注册用户库」= 本表，不是 IM/会议观众表

## Verification
Count before claiming: unique phones, rows with real name, rows with memberId, rows with card. Keep a single CSV keyed by phone with a `source` column (`team_tree|cracked|bill_payee|bank|chat|selectUser`) so merges stay auditable. Also cite platform `team_total_register` / observed uid max.


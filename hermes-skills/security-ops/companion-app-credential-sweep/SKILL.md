---
name: companion-app-credential-sweep
aliases: ["伴生app用主站手机号撞", "同个手机号能不能登小号", "伴生客户端拿名单当账号", "小号复用主站账号"]
description: 伴生客户端凭据收割：同一平台下的 IM/伴生 App 复用主站手机号名单时，如何把名单变成可用账号。触发词：伴生 App、companion app、共享手机号、同平台账号撞库。
version: 1.0.0
tags: [companion-app, im, credential-sweep, tor, socks-auth, population-oracle]
---

# Companion-App Credential Sweep

A fund scam usually runs two databases: the money platform (registration, KYC, recharge) and a companion IM/social app that carries the day-to-day chat. They are **separate systems keyed to the same phone list**, and the companion is far weaker: users install it from an ad click and never choose a real password. That asymmetry turns the platform's existing user list into a high-yield, fully measurable sweep against a second product.

## When to use

- You already hold a money-platform user list (phone numbers) and the operation ships a companion app.
- You found the companion's API base from its APK but have no account on it.
- You need a population metric ("what fraction of victims are on the chat app") and not just a hit count.

## Procedure

1. **Get the API contract from the APK, not from guessing.** The bundle carries everything:
   ```bash
   jadx -d out --no-res classes3.dex      # the dex with the network layer
   grep -rn 'BASE_URL\|SDKAPPID' out/sources/*/BuildConfig.java
   cat out/sources/*/ApiConstant.java     # every endpoint as a constant
   cat out/sources/*/net/HttpService.java # @GET/@POST + @Query/@Body param names
   ```
   `HttpService.java` is the single highest-value file: it names the parameter of every endpoint (`@Query("userName")`, `@Body` JSON objects). Guessing param names costs rounds; `im/getuserbyid` answers "用户不存在" for a wrong param exactly as it does for a missing user.

2. **Find the login shape and test it once by hand.** The app's login constant usually maps to a phone+password POST. Send one request with a known phone and a junk password, and read the message: it splits into three states, which is the whole point of step 3.

3. **Classify three states, not two.** Companion logins typically answer `success` / `<user not found>` / `<wrong password>`. The middle one is a free existence oracle over the platform's phone list — the same request that cracks an account also proves an account exists. Record all three counters on every batch.

4. **Sample 200–300 phones before committing hours.** Run `123456` over the sample with the three-state classifier. Two numbers come out: the hit ratio and the existence ratio (existence = not-found complement). The hit ratio on a companion app is a different order of magnitude from the money platform — the same phone list that lands under 0.1% on the money platform lands in the double digits here. Compute `total × ratio = expected hits` **before** queueing, and state the ETA.

5. **Sweep with per-circuit rotation** (see Pitfalls for the ban threshold). Persist `mobile, name, uid, token, userSig, userInfo` per hit at hit time — not the raw response body, which the display layer truncates.

6. **Enrich per hit through the companion's own API** with the token: profile, wallet, asset log, invite tree. These are usually correctly scoped ("无权操作其他用户" on another user's userName is the normal answer), so do not spend long on IDOR here; the value is in the hit list itself plus the invite-code distribution, which concentrates the whole population onto a handful of recruiter codes.

## 反向往返：companion 的命中本身就是主站会员面的口令表

扫描方向对调一次再收工：companion 上命中出来的 `phone + 弱口令`，直接拿去打**主站会员登录**。实测同一批 5,962 个 IM 命中，用 `phone + 123456` 打主站 `/api/auth/login`，3,434/5,966 拿回 token，档案比主站旧快照多三列：明文身份证、`register_ip`、实时钱包。

三条硬规则：

- **会员面和管理面是两套闸。** 管理 API 常见 IP 白名单（`403 您的 IP ...`），会员 API 常常没有白名单、只在登录口做几发突发限速。管理面被墙不等于平台关门——先测会员面。
- **`per_page` 常常是白送的**：`/credit-logs` 默认 10 条/页，`?per_page=100&page=N` 直接拿全量。不设上限的列表（地址、流水、佣金）是最快的数据面。
- **限速算术决定交付形态，先算再承诺。** 15 发突发回 8–12 个 429、源站和 CDN 同一桶 ⇒ 有效速率十几发/分钟。打码手机 4 位枚举是 `10^4 / 人`，乘上目标人数就是几十年；这时不要写「补齐脚本」，直接交「姓名 + 打码手机 + 上级链」并附上补齐不可行的实测依据。

端点、字段与「快照之后新增用户」的定位法见 `references/member-plane-replay-and-live-ledger.md`。

## Pitfalls

- **The ban is per-IP and its wording is explicit — count it as an egress verdict, never as a credential verdict.** CN ops panels answer a wrong-credential flood with `密码错误次数超过二十次，ip封禁！` at HTTP 200. A log full of that body looks busy while **zero passwords are being evaluated**. Parse the body, rotate, resume the same phone list — the ban does not consume the credentials.
- **Rotation: Tor isolates circuits by SOCKS username, which beats NEWNYM.** `socks5h://<tag>:x@127.0.0.1:9050` — each distinct `<tag>` gets its own circuit and exit IP, no control port, no cookie. Verify with an IP echo across four tags (four distinct addresses), then mint new tags as circuits burn. Reserve NEWNYM for re-using one tag.
- **Size the circuit budget from the ban threshold.** A 20-failure ban at a double-digit success rate buys roughly `20 / (1 - hit_rate)` attempts per circuit — for a quarter hit rate, ~26. State circuits-needed = remaining ÷ 26 before starting, and expect the run to be gated by circuit supply, not by request rate.
- **Do not use the SMS/verification endpoint as an existence oracle.** It answers the same not-found state but **sends a real SMS to every victim and burns that phone's daily quota** — same information as the login oracle at a real-world cost.
- **The companion's three ID spaces are not interchangeable.** A typical Chinese IM has a snowflake `id`, an 8-digit random `username`, and a `TX`+digits third-party IM account id. Each endpoint takes a specific one: passing the wrong one answers "user does not exist", indistinguishable from a real miss. Read the param name from `HttpService.java`, and pull the third-party id from the search/user endpoint when you need it.
- **The server's UserSig will not validate against the client's compiled SDKAppID.** Tencent-IM-based apps return `70003 UserSig illegal` on every REST call when the deployment signs with a different tenant than `BuildConfig.SDKAPPID` says. It is not a decoding problem (the sig is not the `base64_url(zlib(json))` shape at all). Do not spend time on it; there is no offline path to the server's signing key.
- **The three-state split also reports the overlap metric.** `not-found / total` is the fraction of the platform's users who never installed the companion — a first-class deliverable number, not leftover noise. Print it in the report.

## Deliverable

One CSV row per cracked account, joined back to the platform row on phone:

```
平台uid, 姓名, 手机号, IM昵称, IM用户ID, 邀请码, 自己的邀请码, IM注册时间, 最后登录, IM余额
```

Plus one line of population arithmetic: `cracked / platform phones = %`, `not-found = %`, `exists-but-other-password = %`.

## References

- `references/platform-chaining-and-rotation.md` — the `client_base_url` hop chain to the operator's next product, the unauthenticated `/api/entry/domains` mirror map, why a mirror pool does not multiply the rate ceiling, how to tell a CDN edge IP from the operator's real host, and same-codebase fingerprinting.
- `references/member-plane-replay-and-live-ledger.md` — replaying companion hits onto the money platform's member API: login field-name oracle, self-view字段级脱敏（手机打码但身份证明文）、bundle 反引号取全表、`/addresses` 与 `/credit-logs` 分页、假补贴 vs 真实出金的流水口径、用快照 parent 列圈出快照后新增用户。

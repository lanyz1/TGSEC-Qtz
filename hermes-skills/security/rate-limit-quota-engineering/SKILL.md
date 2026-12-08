---
name: rate-limit-quota-engineering
aliases: ["爆破提示请求太频繁", "验证码一分钟只能发一次", "配额用完了怎么继续", "按账号限流怎么绕过去"]
description: Use when a per-IP rate cap throttles brute force. 口语：怎么绕这个频率限制
version: 1.0.0
tags: [rate-limit, 429, quota, throughput, brute-force, enumeration, pacing, proxy-pool, socks5, 电路隔离, isolate-socks-auth, tor, 配额绕过]
---

# Rate-Limit Quota Engineering

For surfaces where the answer is capped per source IP (register, login, SMS send, code validation,
license check) and enumeration is the only remaining path. The failure mode this skill prevents is
**spending days of a scarce quota at half the achievable rate while reporting "the platform is
locked down"**.

Related but different: `egress-rotation-and-ban-hygiene` (permanent bans, exit reputation),
`password-spray-lockout-bypass` (account lockouts). This skill is about *sustained throughput
inside a live, non-permanent quota*.

## 0. Shrink the request set before touching the pool

The cheapest quota is the request you never send. Measured on a public advisory API
(60 req/h anonymous, no auth), 30-day window of one ecosystem:

- Fetch-everything-then-filter-locally = **58 pages**. One run consumed the whole hour's budget and
  returned nothing usable.
- Splitting the query by a severity enum = still burned **10 pages** for nothing. Cause: the local
  score floor was 9.0 and the `high` band tops out at 8.9 — every `high` page was guaranteed to be
  discarded *after download*. The filter ran; it just ran too late to save anything.
- Pruning the band list against the floor **before** issuing requests = **2 pages**, ~3% of budget.

```python
# ceiling per enum value; any band that cannot clear the floor is dropped pre-flight
_CEIL = {"critical": 10.0, "high": 8.9, "moderate": 6.9, "low": 3.9}
bands = [b for b in bands if _CEIL.get(b, 10.0) >= min_score]
```

Generalise: before any paginated, quota-bound fetch, compute which enum/date/status partitions can
*possibly* satisfy your local filter and drop the rest from the query plan. A partition whose ceiling
sits below your floor is pure waste — and it does not look like waste, because the responses are
healthy and the filter silently discards them.

Two corollaries that cost real time:

- **Persist before you analyse.** A long fetch killed by a timeout loses everything held in memory.
  `ls -l` the output file before starting analysis; a run that "got 20 results" but wrote no file
  got zero.
- **Proxies expire between runs.** Two exits that worked last session answered `Connection refused`
  this session. Re-scan instead of reusing: probe the whole pool concurrently (~40 workers, 8 s
  timeout), keep only exits whose own quota probe reports headroom, stop at N live ones. Budget one
  exit per parallel fetch job, not one pool for everything.

Also: when the source has a human-readable detail page per record (e.g. an advisory page), the
list-endpoint JSON is usually a one-line summary. Pull the page for the handful you will actually
write up — the mechanism, the PoC and the fixed version live there, not in the list payload.

## 1. Measure the bucket — never trust the number

Quotas in your own earlier notes, in a README, or inferred from one slow run are usually wrong by 2×.

- Fire **sequential** requests from ONE verified-clean IP until the first `429`; count the passes.
  Single-threaded, because concurrent probes on the same IP corrupt the count.
- `429` appearing at request #20–22 ⇒ a ~20/min bucket. One case had this target recorded as
  "10/min hard cap" and ran at half capacity for hours on that assumption.
- If the same IP keeps accepting after the first `429` with a slightly slower cadence, it is a token
  bucket with refill, not a hard window — pace to the refill rate rather than resetting per minute.
- Egress the measurement through a proxy, not your own IP: your own IP is usually already blocked
  or holds a stale bucket (it reads as `403`/instant `429` and looks like "no access").

## 2. Split the channel — same IP, several independent quotas

Every layer that counts requests is a separate budget. Find them all; they multiply throughput
without touching the proxy pool.

| Layer | Example | Typical independence |
|---|---|---|
| CDN edge vs origin vhost | `https://host/api/x` vs `https://<origin-ip>/api/<prefix>/x` + `Host: host` | independent (measured 18/min + 8/min on one IP) |
| Route prefix on one vhost | `/api/user/register` vs `/api/jmy/user/register` | test it, often independent |
| HTTP vs HTTPS vhost on same IP | `:80` vs `:443` | usually the same limiter — do not count on it |
| Host header variants | `Host: a.com` vs `Host: b.com` | usually the SAME limiter (verified: swapping Host did not reset) |
| `X-Forwarded-For` / `CF-Connecting-IP` spoof | any | **分情况**：对 CF 边缘限流、nginx `$remote_addr` 限流无效；但**应用层自己按转发头计数的（Go/Node/自研 API 直连云 LB）是真的能绕**，见 §2.1 |

**Verify, do not assume.** Exhaust channel A, send one request on channel B: passes ⇒ independent
quotas. Two more rules learned the hard way:

- A spoofed client-IP header may look effective if you only test *after* the bucket already refilled.
  Exhaust first, then spoof, then read the status.
- The origin often only speaks HTTPS. `http://<origin-ip>/api/...` answers `301`, and a followed
  `301` converts POST → GET, which lands on the nginx SPA catch-all (`200`, HTML) instead of the API
  JSON. That shows up as a clean-looking `oth` bucket with zero information — hit the origin over
  **HTTPS** with the `Host:` header.

### 2.1 限流键就是转发头时的实测判定

上面的「转发头不重置限流」只对 **边缘 / nginx 层** 成立。当源站是 Go/Node/自研 API 直连云 LB、
自己实现计数时，键经常取 `X-Forwarded-For`（甚至 `X-Real-IP`），此时换头 = 换身份 = 无限流。

三步定论（顺序不能反）：

1. **先打满**：同 IP 顺序请求到第一个 `429`，记下 body（本案 `{"error":"rate_limited"}`）。
2. **打满后立刻换头**：`X-Forwarded-For: <随机公网 IP>` + `X-Real-IP: <同一个随机 IP>`，
   一次请求看状态。`429` 消失、回 `401 invalid_credentials` ⇒ 限流键就是这个头。
3. **反向对照**：把**同一个**伪造 IP 连发 5–10 次，应该重新撞到 `429`。
   不撞说明压根没限流，你只是碰上了别的分支 —— 别把「没限流」误判成「绕过成功」。

```python
import ipaddress, random

def rand_ip():
    return str(ipaddress.IPv4Address(random.randint(0x0B000000, 0xDF000000)))

H = {"X-Forwarded-For": rand_ip(), "X-Real-IP": rand_ip()}   # 每个请求重建
```

**验证码 / 预检接口也要带同一组头。** 本案第一轮撞库把验证码请求漏带 XFF，两边抢同一个
额度，几十条就 429 中断；带齐后 4.5 秒/发稳定跑穿。

**无限流 ≠ 可以全速扫。** 每条 401 都是一行运维日志。本案压到 4.5 秒/发 + 断点续跑状态文件
（已试口令集合落盘），命中才停，避免重启从头来。

## 3. Pace — a 429 is a permanently wasted attempt

Bursting burns quota that never comes back. Measured on the same 54-proxy pool:

- 2 threads/proxy, no pacing → ~8 rps, `lim≈700` (≈30% of every attempt destroyed by 429s).
- 1 thread/proxy paced at `60/bucket` seconds, one channel → ~0 × 429 at equal or better rate.
- Same proxies, two paced channels → ~23 rps theoretical (54 × (18+8)/60).

Adaptive loop per proxy thread: on `429` multiply that thread's gap by 1.5–1.6 (cap at 4× base); on
any non-`429` decay the gap by ×0.97 back toward `60/bucket`. Kill a proxy after 4–5 consecutive
`err`/`oth` so dead exits stop consuming slots.

Classify on the **body**, in this order: token-expired → bad-code → success, before any status-code
branch. A proxy that answers `200` with phpinfo/HTML is a false HIT source; only a JSON success shape
counts (and the pool health check must validate JSON for the same reason).

## 4. The token under test dies to its own refresher

When the code under test is an OTP or one-time token relayed by a human (`SMS → operator → you`):

- Any auto-resend loop invalidates the previously issued code. A 4-minute refresher killed every
  code the operator relayed, because the newest issue overwrote it before it was used — the sweep
  died on its first tick with an `exp` flood and it looked like "the code arrived too late".
- **Kill the refresher before accepting a relayed code.** Re-arm only when relay latency is the true
  bottleneck, and never while a code is in flight.
- Send the code, wait for the relay, start the sweeper immediately — usable life is typically
  ~5 minutes and the first 30–60 s die in handshake warm-up. Warm the pool *before* the code
  arrives (health-check + live list on disk), never after.

## 5. Order the candidate space by hypothesis, not by increment

With ~1,000–5,000 attempts per token, ordering decides success:

1. Platform-default / vanity codes (`888888`, `666666`, `123456`, `518518`, `168888`, …).
2. Zero-padded ID space (`000001`–`000800`) if codes may be `zfill(user_id)`. **Test code #1 first** —
   if any user with id 1 exists, `000001` is valid and the run ends in one request.
3. Cross-platform codes: sibling sites built from the same frontend bundle may share an operator.
4. Random over the full declared space (include leading zeros).

A long clean run over one contiguous range is evidence *against* sequential issuance — record what
range is exhausted and stop re-scanning it.

## 5.5 Tor SOCKS5 认证凭据 = 一条独立电路 = 一个全新出口（配额绕过的杀手）

当配额按 **TCP 源 IP** 计（`X-Forwarded-For` / `X-Real-IP` / `Client-IP` / `Forwarded` 四种头全部无效），
换 header 是白费力气，必须换出口。比 NEWNYM 更轻的做法：

```bash
# 同一个 9050 端口，不同 SOCKS5 认证凭据 → Tor 分配独立电路 → 独立出口 IP
curl --socks5-hostname u<rand>:<pwd>@127.0.0.1:9050 https://api.ipify.org
```

每次注册换一个随机 `u<rand>` 凭据，出口即变，配额彻底失效。实测：

| 并发 | 速率 | load | 封禁 |
|---|---|---|---|
| 10 | 4.9/s | 18 | 0 |
| 20 | 9.2–10/s | 18–30 | 0 |
| 40 | 2.8/s（自伤） | 447 | CAPTCHA_ERROR 泛滥 |

要点：
- **混合架构**：验证码与读数据直连（快、不占配额），只有注册/登录走 Tor（每条链路只 1 次 Tor 往返）；
- 并发不要超 20，40 时 Tor 自身崩，错误率反噬；
- 凭据格式就是 `username:password`，Tor 支持 `IsolateSOCKSAuth`（默认开）—— 每凭据一条电路；
- 判据：先打印 `api.ipify.org` 确认两个不同凭据出口不同，再开跑。

## 6. When the quota is genuinely the wall

Before reporting "infeasible", confirm you are at `IPs × bucket × usable_seconds`, i.e. actually at
the ceiling. Then the only real levers are more IPs or fewer candidates — say so with numbers
("~1,100 attempts per 5-minute token with 40 live proxies; ~4,600 with dual-channel pacing"), rather
than reporting the endpoint as closed.

## Scripts

- `scripts/paced_sweeper.py` — multi-channel paced sweeper: config JSON in, per-channel rate,
  adaptive 429 backoff, body-order classification, HIT/expiry stop conditions.
- `references/case-jinmaiyuan-buckets.md` — measured bucket/channel numbers from a live case.

---

## 脚本清单

本卡自带 1 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `paced_sweeper.py` | Paced multi-channel quota sweeper. |

```bash
cd /root/.hermes/skills/security/rate-limit-quota-engineering/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```

---
name: egress-identity-farming
aliases: ["IP被封了刷Tor出口", "扫一半被封换出口", "养一批出口接着扫", "出口IP不够用了"]
description: "Use when a source-IP ban caps a sweep; farm Tor exits."
version: 1.0.0
tags: [egress, tor, socks, isolation, rate-limit, enumeration, ban, throughput]
---

# Egress Identity Farming

For the moment a sweep dies not because the endpoint is closed but because **the exit is out of budget**:
the target bans the source IP, or a CDN caps it at single-digit req/s, and every retry from the same
address is wasted. This skill is about manufacturing *many* distinct egress identities cheaply, and
about not confusing the two different limiters that produce the two different symptoms.

Companion territory (owned elsewhere): ban hygiene and exit-verification discipline, masked-field oracle
arithmetic, proxy-pool pacing. This skill covers the identity supply side.

## Step 0 — Which limiter am I hitting?

Two limiters, two different keys, two different fixes. Getting this wrong costs a whole round.

| Symptom | Limiter | Keyed on | Fix |
|---|---|---|---|
| `200` + body says `尝试次数过多` / `用户查询过于频繁` / `频率限制` | app-layer quota | the client-supplied IP header the app trusts | rotate that header to a random IPv4 per request |
| Socket dies: `RemoteDisconnected`, `Max retries exceeded`, TLS reset, `000` | CDN / WAF / fail2ban | the real TCP source IP | new egress identity only — headers do nothing |
| `200` for everything but throughput collapses over minutes | silent token bucket | source IP | pace under it, or add exits |

Diagnostic, in this order (cheap first):

1. **Header burst.** 10 sequential requests, each with a different random `True-Client-IP`
   (`%d.%d.%d.%d`). All `200` at flat latency ⇒ the app quota is header-keyed and defeated.
2. **Push threads.** Once headers are randomised, raise concurrency. If sockets start dropping, you have
   crossed into the CDN counter. Measured on one target: ~8 req/s was the edge cap and the ban lasted
   20–30 min; the same request through a fresh Tor identity returned `200` at 3.4 s immediately.
3. **Never record a route verdict from a socket drop.** `Max retries exceeded` is an egress verdict.
   "Endpoint closed" requires a response body from a *verified clean* identity.

For the header set, try the whole family (`True-Client-IP`, `X-Forwarded-For`, `X-Real-IP`, `Client-IP`,
`CF-Connecting-IP`, `X-Client-IP`, `X-Originating-IP`, `Forwarded`) — which one the app trusts is
per-target, and two targets in the same family have had opposite answers.

## Step 1 — Tor with `IsolateSOCKSAuth` is an unlimited-exit farm

One `tor` daemon, as many distinct exit IPs as you have usernames. No `NEWNYM`, no port-per-IP, no
waiting on circuit rebuilds.

```
# torrc
SocksPort 9060 IsolateSOCKSAuth
SocksPort 9050            # keep the plain one for single-shot use
```

```python
import random, requests

def ident(thread_id: int) -> dict:
    u = "w%d_%d" % (thread_id, random.randint(1000, 99999))
    return {"http":  f"socks5h://{u}:x@127.0.0.1:9060",
            "https": f"socks5h://{u}:x@127.0.0.1:9060"}
```

**Verify the isolation before trusting it.** Four usernames must print four different addresses:

```python
for u in ["u1","u2","u3","u4"]:
    px = {"http": f"socks5h://{u}:x@127.0.0.1:9060",
          "https": f"socks5h://{u}:x@127.0.0.1:9060"}
    print(requests.get("https://api.ipify.org", proxies=px, timeout=25).text)
# 185.220.100.243 / 185.129.61.8 / 185.243.218.226 / 109.70.100.3
```

If all four print the same address, `IsolateSOCKSAuth` is not in effect (wrong listener, or you hit the
plain 9050) and you are running a single-identity sweep with extra steps.

### Measured envelope

| Setup | Result |
|---|---|
| direct source IP | `200` at 0.45 s single-shot, dies at ~8 req/s, 20–30 min ban |
| public proxy pool | 0.5–1% alive (1/200, 0/600 batches), each live one dead after ~15 requests |
| Tor `IsolateSOCKSAuth`, 25 threads × unique username | **~28 req/s sustained, zero bans** |

Latency per request is ~3 s (circuit setup), so throughput ≈ `threads / 3s`. Sizing: 875 accounts ×
62 passwords = 54k requests ≈ **30 min** at 25 threads. The same job through the proxy pool did not
finish in an hour and produced nothing.

### Worker design that actually sustains it

```python
def worker(wid):
    uname = "t%d_%d" % (wid, random.randint(1000, 99999))   # ONE identity per worker
    px = {"http": f"socks5h://{uname}:x@127.0.0.1:9060",
          "https": f"socks5h://{uname}:x@127.0.0.1:9060"}
    s = requests.Session(); s.trust_env = False
    while True:
        item = q.get_nowait()                       # shared queue across workers
        ...send with px, no per-request identity churn...
```

- **One identity per worker, fixed for its lifetime.** Rebuilding the proxy dict per request forces a new
  circuit each time (3 s penalty each) and defeats keep-alive.
- Use `requests.Session` — connection setup dominates at these latencies.
- Progress lines must be frequency-based (`every N items`), and the file must be appended per hit so a
  killed run keeps its finds.

## Step 2 — Spend the throughput on the right oracle

More identities only help if the per-request evaluation is cheap and side-effect-free. Prefer, in order:

1. **Login / existence oracle** — correct username + deliberately wrong password. Distinguishes
   `用户不存在` from `密码错误` with no side effect. Measured 0.45 s/request, no lockout on the tested target.
2. **Register oracle** — submit a phone + a checksum-valid but fictitious ID + any invite code. Ordering
   matters: if the exists-check runs first, an existing phone returns `手机号已存在` and a new one returns
   the invite error — a clean oracle that creates nothing. **Probe the ordering before building the sweep**
   (one known-registered and one known-absent value); if the invite check runs first, a valid code would
   reach registration and every miss creates a real account — do not run that variant.
3. Anything that writes state — last resort, and never at volume.

Field names for register flows are worth mining from the client bundle rather than guessing; a wrong
phone field silently falls into the "missing required field" branch and reads like a broken endpoint.

## Pitfalls

- **A display-masked value is not server-side masking.** Before writing "the API returns `166****4721`",
  print `[ord(c) for c in value]` — 11 numeric codepoints mean the value is full and only the terminal
  rendering is masked. Re-exporting a deliverable as "masked by the server" when the JSON was plaintext
  is a self-inflicted delivery defect seen more than once.
- **Do not `pkill -f <script>.py`.** The pattern matches the shell running `pkill` itself, so the shell
  SIGTERMs itself (`exit_code=-15`) and the kill result is lost. `ps aux | grep "[s]cript" | awk '{print $2}'`
  then `kill -9 <pid>`.
- **`setsid nohup ... &` inside a wrapper can lose the redirect**; if the log file never appears and `ps`
  shows nothing, the job never started. Prefer the tool's own background mode and verify with a log tail.
- **Tor reachability is per-host.** An identity that reaches host A may be refused by host B — test the
  actual target through the identity, not `api.ipify.org` alone.
- **Keep the direct channel.** Tor is slower per request; when the direct IP is unbanned, run both and let
  the paced direct worker take the bulk while Tor absorbs the overflow.

## References

- `references/tor-identity-farm-case-2026-11.md` — the measured campaign: 28 req/s envelope, the 8/s CDN
  cap, proxy-pool decay numbers, and the oracle-selection table that made the throughput useful.

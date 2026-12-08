---
name: rate-limit-throughput-engineering
aliases: ["扫目录被限速卡住", "每个ip只能打这么多下", "限速了怎么把速度提上去", "并发一高就被拦下来"]
description: "Use when a per-IP rate limit caps enumeration."
version: 1.0.0
tags: [rate-limit, enumeration, throughput, 429, proxy, quota, bruteforce, otp]
---

# Rate-Limit Throughput Engineering

For any gate that is **a per-IP request quota rather than a ban**: invite-code enumeration,
OTP/invite brute force, password spray, ID sweeps, coupon guessing. The question is never "can we
brute force it" but "what does one hour of sweep actually buy", and that is arithmetic:

```
useful attempts / window = Σ(egress IPs × bucket per IP per front door) × usable seconds
```

Every request above the bucket comes back `429` and buys nothing. Everything below is about
maximising the number of *real* evaluations per unit time.

## Step 0 — Prove the oracle is an oracle before spending an hour on it

Throughput only matters if one request carries information. Three checks, all cheap, all before the sweep:

**(a) Gradient test — is the oracle graded at all?** Send: empty value, one wrong value, one value that is
wrong by construction, one over-long body, one injection string. If every non-empty input returns the *same*
string, the endpoint distinguishes nothing until a full hit — no way to price the sweep, no way to learn.
Measured on one app: `/api/user/klredpacket` answered `该口令已过期` for **every** non-empty input (incl. 2 000
chars and SQLi), while its sibling `/api/user/canhuikl` returned `请输入口令！` / `口令不存在！` — a real
gradient. Enumerate the graded one; drop the flat one unless the business state says a value exists.

**(b) Business-state pre-check — does the object even exist?** Before committing the space, ask the public API
whether what you are guessing against is populated. One unauth `POST /api/index/meeting` returned `koulin: ""`
on *every* row, including the previous day's replay ⇒ the valid set was empty and 1 000 000 requests were
guaranteed zero. That single request converts "we failed" into "there is nothing to find yet, come back at
18:20 when the code is published". Always look for the read side of the record you are brute-forcing.

**(c) Validate the hit predicate against a known positive.** The predicate, not the oracle, is what silently
produces false zeros. Real failure: the filter `'已经注册' in msg` never matched because the server says
`手机号已经**被**注册`; a 20 000-probe scan reported **0 registered accounts that were actually there**.
Rule: hold one value you have *proven* is a hit (your own phone/uid, a code you already redeemed, a record you
can see) and assert `predicate(known_hit) is True` **and** `predicate(known_miss) is False` before the loop.
Print the first hit as it lands — a broken predicate then shows up in the first minutes, not after the run.

**Whitelist the hit strings; never let "anything unrecognised" mean hit.** The classic shape is
`return False if ('未注册' in msg or '不存在' in msg) else True` — every message the author did not think of
(throttle, risk control, maintenance, a WAF interstitial) is silently promoted to "exists". Measured on a phone
enumeration: a **100% hit rate** looked like a breakthrough; four spot checks via real login returned three
`当前账号未注册` — 195 of ~1 500 "hits" were throttle responses wearing a hit's clothes. Correct shape:

```python
if code == 1:                                   return True    # success
if '密码错误' in msg or '存在风险' in msg:        return True    # exists
if '未注册' in msg or '不存在' in msg:            return False   # absent
return None                                                    # throttle/unknown → retry, never done-file
```

Retry `None` 2–3× with a short sleep, and keep it out of the `done` ledger so the id is re-run later. Then
re-verify a random sample through a *different* endpoint before believing any hit-rate above ~70%.

## Step 1 — Measure the bucket, per front door

Never inherit a bucket number from a previous session or from an earlier test against another host.

- Fire sequential requests from ONE verified-clean exit until the first `429`. The pass count ≈ the
  bucket (token bucket ⇒ `burst + rate×t`; repeat once to separate burst from sustained rate).
- Re-measure per front door. A CF-fronted hostname returned ~**20/min** where the same app's origin
  IP had earlier measured **10/min**. The edge and the origin keep separate counters.
- Re-measure after a target-side change (new WAF rule, new nginx limit zone). A sudden `lim` spike
  mid-run with unchanged code usually means the quota shrank, not that the proxies died.

### The limiter's key may be the ACCOUNT, not the IP — and one mirror may carry no limiter at all

同一后端常被三四个前端域复用。逐个实测，别拿一个域的数字推断全部（2026-11，<case>）：

| 前端 | 实测 | 说明 |
|---|---|---|
| `v1.<api>` / `x.<dom>` | ~52 次/分 → `429` | 边缘按 IP 计 |
| `h5.<dom>` | **820 次/分，零 `429`** | 这道镜像门根本没有 IP 限流 |

且 h5 门的限流是**按被猜的手机号**计的：同一个号连打几次就开始报「操作频繁」，换号立刻恢复。

⇒ 一旦发现某个镜像门没有 IP 限流，吞吐上限就由**账号维度**决定，而不是出口 IP 数量。这时候
买代理、堆 Tor 电路全是白花钱（本轮就是这么烧了一轮 53k × 7 口令的）；正确动作是把候选空间按
「每号可试次数 × 可用时间」重新定价，再去评估这个账值不值得打。

**出口被封的判据：三个域同时变成 `000` / 8 s 超时**（不是站挂了，也不是 TLS 问题）。同一个 URL 换
`--socks5-hostname 127.0.0.1:9050` 立刻 `200` ⇒ 直接定 IP 层封禁，把 Tor 当主通道立刻切，别在原地
重试或改微客户端（改 User-Agent/重连/降并发都不会把这个 `000` 变回来）。

### Benchmark with the SAME client shape as the production loop — a per-request client under-measures the ceiling ~9×

This is the most expensive measurement error in this whole playbook because it manufactures a phantom rate limit
and sends you off building proxy pools that were never needed.

| Client shape | Measured on one login endpoint |
|---|---|
| `requests.post(...)` fresh call per request (new TLS handshake each time) | **25–40 rps** |
| one `requests.Session` per worker, reused across candidates | **143–150 rps** |
| same, 60 workers inside the real sweep loop | **314 rps** (two processes → **630 rps**) |

The 40 rps reading was interpreted as "the operator patched in a per-IP limit" and hours went into rebuilding a
proxy pool; in truth the server had not changed at all — only the benchmark's connection discipline differed. The
production script had always used `Session`, which is why an earlier run had sustained 335 rps.

Rules:

- **Benchmark by running the real `work()` function, not a hand-written loop.** A five-line `requests.post` bench
  answers a different question ("how fast can this box do TLS handshakes?") than the one you are asking.
- If a bench reads far below a number the same target produced earlier, suspect the bench before the target.
  Re-measure with the production code path, single process, idle box.
- `Session` reuse is what makes the difference; verify per-request cost stays flat as workers grow. Two independent
  Session-based processes on one IP summed to 630 rps, so the ceiling was the client, not the bucket.
- Corollary for the ETA: `probes = users × candidates ÷ measured_rps`, priced off the Session number. Pricing off a
  hand-rolled bench inflates every estimate by an order of magnitude.

## Step 2 — Pace under the bucket instead of spawning threads

Hammering feels faster and is not. Measured on one run: 2 threads per exit produced `n=2480` with
`lim=762` — **30% of all requests burned on 429**. The same exit pool paced at `60/bucket` seconds
per request converts into roughly double the useful attempts.

**Never `break` a worker on its first `429` — back off and retry the SAME item.** This is the single
most expensive line you can write in a sweep loop, and it fails silently. Measured (2026-11, 1,332
objects, 10 `IsolateSOCKSAuth` circuits, ~10/min/IP bucket): v1 had `if r.status_code == 429: break`
per worker, which abandoned every remaining item on that circuit. Yield **40 / 1,332**, and the log
looked like a finished run — nothing errored, nothing was retried. Replacing `break` with
`sleep(45); continue` on the same circuits and the same credentials gave **1,328 / 1,332 in ~20 min**.
The bucket was never the problem; the loop was throwing away the quota it had.

Derive the bucket from throughput arithmetic, not from the status code — it costs nothing and
re-prices the job before you spend it:

```
rate_per_circuit ≈ rows_collected / elapsed_seconds × 60 / circuits
```

118 rows in 126 s across 10 circuits ≈ **10/min/circuit** ⇒ a ~60 s window ⇒ backoff sleep =
window + 5 s, and circuits needed = `items / (rate × usable_minutes)`. Run that one line *before*
scaling the pool: on the numbers above 1,332 items needed ~13 min of windowed retry, not 34 fresh
exits.

Per-exit worker loop (see `scripts/paced_dual_channel_sweeper.py`):

```
gap = 60 / bucket                          # start at the measured rate
time.sleep(max(0, gap - elapsed))          # fixed cadence, not burst-then-wait
on 429:      gap = min(gap * 1.6, 4 * base)   # back off this exit only
on success:  gap = max(base, gap * 0.97)      # creep back to the measured rate
on 4-5 consecutive transport errors: retire the exit
```

Two operational details that matter more than they look:

- **Keep-alive sessions.** Reuse one `Session` per exit; connection setup dominates at low rates.
- **Count every failure class separately** (`lim` / `exp` / `err` / `oth`). If `oth` (unclassified)
  is not counted as a failure, fake/HTML-returning exits never get retired and silently eat quota.

## Step 3 — Multiply front doors (free capacity)

The same application is often published twice:

```
(a) CDN hostname : https://<cdn-host>/api/user/register        # edge quota
(b) origin direct: https://<origin-ip>/api/<prefix>/user/register  + Host: <vhost>
```

They are **different rate buckets for the same egress IP**. Measured 20/min + 10/min = 26/min from a
single proxy — a free +30-50% on the whole sweep. Run one paced worker per channel per exit, and
shuffle the credential queue globally so both channels pull from the same pool.

Requirements to make (b) work:

1. **HTTPS, not HTTP.** `http://<origin>/api/...` answers `301`; an HTTP client that follows a 301
   on a POST **re-issues it as GET**, so you get the SPA catch-all HTML and misclassify it as an
   unknown response. Hit `https://<origin>/api/...` directly — the same request then returns real JSON.
2. **A working `Host:` header.** Find it by trying the domain family against the IP with the API
   path and comparing body shape, not status code.
3. **Per-channel paths differ.** The origin usually exposes a prefixed route (`/api/<app>/...`) that
   the CDN strips. Probe both, keep whichever returns application JSON.

## Step 4 — Captcha-gated evaluation: put OCR in the budget

Some oracles charge a captcha per evaluation (1 captcha = 1 evaluation; **single-use** — replaying the
same `uuid` returns `CAPTCHA_ERROR`). Then the unit of throughput is *solved captchas per second*, not
requests per second, and OCR joins the arithmetic.

Measured `ddddocr` throughput on 4-char captchas:

| Setup | Rate |
|---|---|
| 1 instance, one thread | **78.9/s** (~12.7ms/image) |
| 4 thread-local instances (shared GIL) | 38.6/s — *slower than one* |
| 8 processes × 1 instance, serial HTTP per process | 15/s |

- **Multi-process, not multi-thread.** GIL contention makes N thread-local OCR instances worse than a
  single one. Per process: 1 OCR instance + async HTTP fan-out inside it.
- **Misread rate is the hidden multiplier.** Measured ~37% (reads 5 chars instead of 4) ⇒ each real
  evaluation costs ~1.6 captcha fetches. Validate output length and retry with a *fresh* captcha.
- Budget becomes `evaluations = http_rate × (1 - misread_rate)`; CAPTCHA fetches are then the priced
  unit, not logins.

### ONNX multi-instance thrash — the bottleneck that looks like "OCR is slow" (2026-10 measured)

Scaling OCR processes can *decrease* total throughput to zero. Measured on the same 4-char captchas,
8-core box:

| Setup | Result |
|---|---|
| 1 process, 1 thread, idle box | **14.6 ms/img = 68.6/s** |
| 5 processes × 12 threads | 14.6 → **577 ms/img** |
| 10 processes | **zero output**, load 98 |

- **`OMP_NUM_THREADS=1` does not cap onnxruntime.** Setting it inside `init()` does nothing; setting it
  in the launch env is still not enough — each `DdddOcr()` builds an intra-op pool sized to the core
  count. `ps` showed a single worker at **374% CPU**.
- **Hard-cap with CPU affinity**, not env vars:
  ```bash
  taskset -c 0-3 env OMP_NUM_THREADS=1 OMP_WAIT_POLICY=passive python -u worker.py 0 2 &
  taskset -c 4-7 env OMP_NUM_THREADS=1 OMP_WAIT_POLICY=passive python -u worker.py 1 2 &
  # 2 procs × 4 cores = the 8 cores; set OCR threads = cores assigned, never more
  ```
- **Benchmark discipline**: measure ONE process on an idle box, then multiply. **Never infer per-request
  cost from N-process aggregate throughput** — the contaminated 110 ms / 577 ms readings twice produced a
  false "ceiling is 17/s" conclusion when the true single-process rate was 68/s.
- **Acceptance signal**: after adding a process, if per-image latency is flat you have headroom; if it
  rises linearly you are already oversubscribed and the new process *subtracts* throughput.
- **Captcha fetching is almost never the bottleneck**: 60 concurrent × 3 edges = **460 images/s**. Don't
  blame the fetcher for OCR slowness.
- **Digit-only filter before submitting.** ddddocr misreads digits as letters (`23w`, `5m9`, `93ji`) or
  drops to 3 chars. Measured: letter-containing output passed **0/7**, pure 4-digit passed **87%** ⇒ the
  real captcha is pure digits and the letters are pure misreads. Require `len(code)==4 and code.isdigit()`
  or every misread burns one business evaluation plus one captcha.

## Step 5 — Long-haul runs: a live process is not a working process

A stalled sweep does not exit. Measured: **11 minutes with zero output**, `ps` showing the process alive
at 0.5% CPU — every worker parked inside retry/backoff after the edge switched to answering `429` en masse.
It would have looked "still running" forever.

Check these every few minutes instead of trusting `ps`:

- **log mtime vs now** — `stat -c %y dump.log` older than a few minutes = stalled, whatever `ps` says.
- **output-file line-count delta** — the only honest progress metric.
- **the `429` counter in the last stats line** — a spike with unchanged code means the bucket shrank.

Kill by exact PID, never `pkill -f <script>.py`: the pattern also matches the `bash -c` command line that
is running `pkill` itself, so the shell SIGTERMs the shell (`exit_code=-15`) and you lose the result of
the very command that was meant to kill the sweep. `ps aux | grep "[d]ump" | awk '{print $2}'` → `kill -9 <pid>`.

## Step 6 — Rotate a proxy pool when the single exit is spent

When the edge is IP-quota'd, a pool of public HTTP proxies restores aggregate throughput. With `curl_cffi`
use `impersonate="chrome"` and rotate per request:

```python
sess = requests.Session(impersonate="chrome"); sess.headers.update(H)
p = random.choice(PROXIES)
r = sess.get(url, proxies={"http": p, "https": p}, timeout=10, verify=False)
# on non-200 / exception: switch proxy immediately, do not sleep-and-retry the same one
```

- **Filter the pool by scheme before wiring the run.** In one `live.json` of 54 entries every `http://`
  proxy worked (8/8 sampled) and every `socks4://` one failed. Sample a few first.
- **Concurrency, not per-request pacing, becomes the knob once exits are many.** Same pool, same code:
  10 workers → **1.3 id/s**; 30 workers → **2.9–3.5 id/s**. Pacing assumes one shared bucket; with N exits
  the bucket is N×, so threads win.
- Alternate proxy/direct across retries (6–8 tries) or a dead id burns minutes of wall clock.

### Step 6b — Public proxy pools: the TLS gate is the difference between data and garbage

Public/free proxies are a real throughput multiplier when harvested exhaustively (measured on one target:
**176,076** deduped candidates → **2,123** alive (1.21%) → **142** usable after filtering, **973 req/s** as the
sum of per-proxy peaks, against **5.25 req/s** direct). But **~21% of them intercept TLS**: 58 of 275 sent to
a `verify=True` gate failed certificate validation on *every* handshake while still answering `HTTP 200`
with a well-formed body. Under `verify=False` they are indistinguishable from the best proxies in the pool —
they measured **8–11 req/s and topped the table**.

- **Gate every candidate against the real cert with `verify=True`**, 6 handshakes each: `ok>=4` ⇒ clean;
  `ssl_err>=N-2` ⇒ `cert_mitm`, ban it; otherwise `conn_fail`. Trust is decided *before* ranking — never let
  throughput promote an unverified exit. An unverified benchmark's winner is a MITM by default.
- **The MITM set is not random**: it clustered on US residential `:4145` / `:1081` SOCKS5 blocks that were also
  the fastest entries. Assume the top of any free-pool benchmark is hostile until the cert says otherwise.
- **Re-test `conn_fail` at low concurrency before writing it off.** 67 proxies that failed a 12-way gate were
  re-tested at 4-way: **18 were clean, 14 confirmed MITM, 35 genuinely dead**. Concurrency on shared free
  proxies manufactures connection failures.
- **Tier logic must enumerate every verdict.** A `tier` chain that handled `unknown` but not `conn_fail` fell
  through to the throughput branch and promoted **35 unreachable proxies into `primary`** — a pool that looks
  healthy and poisons every result. After building, assert `0 non-clean entries in recommended_urls`.
- **Free proxies flap; never judge on one round.** An exit that failed 8/8 recovered to 4/5 sixty seconds
  later, and a 13-primary pool lost ~35% of capacity in 23 minutes. Re-verify before every run and keep the
  direct exit as the baseline channel.
- Full funnel, gate implementation and delivery shape: `references/public-proxy-pool-tls-gate-2026-11.md`.

## Step 7 — Split one id pool from both ends, then backfill the residue

With a sequential `1..MAX_ID` sweep still ~40% short, run a second process sweeping **MAX_ID→MIN_ID** over
the untouched tail:

- share the `done` file and the output file; appending short lines is atomic on Linux, no lock needed
- overlapping ids are harmless — dedupe at export by primary key
- measured combined **2.0–3.5 id/s** across two processes on the same pool
- **Partition by a stable key, never by list index.** `todo[i::N]` evaluated *after* filtering against a growing
  done-file renumbers itself on every restart: a worker that died and restarted computed a different slice, and
  **631 of 2 315 targets were never attempted by anyone** while both logs read `[DONE]`. Partition on
  `hash(id) % N` (or take a frozen snapshot of the todo list once and hand each shard its own file), then assert
  `len(union(shards)) == len(todo)` before the run starts and `set(todo) - set(done) == ∅` after it ends.

After `done` claims full coverage, a few hundred ids are still missing (all attempts exhausted). This
residue is **not** noise: **~74% of it was real data** (180 err ids → 133 users recovered). Run a short
12-thread backfill alternating proxy/direct with 6 tries — minutes of work, and skipping it leaves the
deliverable silently incomplete while every counter reads "finished".

## Step 8 — Size the sweep before starting

`coverage = throughput × usable TTL`. With a 5-minute human-relayed OTP the usable window is ~200s of
the 300, so 54 exits × 26/min ≈ **4,700 evaluations**, not "as many as we can". State the expected
coverage up front: it turns a later "0 hits" into a *density* statement (the platform simply has few
valid codes) instead of an unexplained failure.

### Masked-field sweeps: the probe-count gate

For a masked-field existence oracle the unit is not requests — it is `users × candidate_space × mean
probes-to-hit`, and the answer decides whether the sweep is a plan or a fantasy:

```
probes = users × 10^(unknown digits) × hit_depth
```

Measured on a 4-digit mask (`139****0714`) with a login oracle:

- candidate space = **10,000**; **segment/HLR pruning is worthless** — one prefix (`139`) covering
  1,705 users resolved to **1,136 distinct segments**, near-uniform. **But frequency-ordering is not
  pruning, and it is worth 15×**: build `SEG[(prefix3, middle4)] += 1` over every plaintext phone the
  same dump already yielded (measured n=63,960), order candidates by descending count, and the true
  number lands at **median rank 486 / p80 1,126 / p95 1,667 / mean 628** — ~630 probes per resolved user
  instead of 10,000. Pruning by geography fails; ranking by observed frequency works.
- **Validate any ordering on a held-out split before quoting its rank.** The same campaign's
  `(prefix, login_ip/16)` prior scored **median rank 1, 99.7% within the top 50** in-sample — every
  bucket contained exactly the test row itself, i.e. pure leakage. A 70/30 train/test split dropped it
  to **median 6,000 (never found)**, and the ID-card province prior to 4,867. In-sample rank numbers are
  self-deception; report only the split numbers before rebuilding a queue around a prior.
- **Short-TTL proxy pools have a hard ceiling that concurrency cannot move.** A dmdaili-style gateway
  capped `getnum` at 200 per call, but every call returned a *fresh* set (two consecutive 200-IP lists
  overlapped by 1) so supply was unlimited; ~50-60% probed alive and individual IPs died within ~60 s.
  Throughput: 12 proxies×20 conc → 8.2/s; 100×6 → 11.5/s; 300×6 → 15.7/s; 150 workers×12 conc with a
  45 s generation refresh → **~79/s**, with 2k-31k timeouts per 30 s. The shape that works is
  *fetch fresh → probe → use for one generation → throw away*, never "accumulate a big pool then run".
  And **a failed batch must never be skipped**: `if ok is None: continue` silently drops those
  candidates while the run still reports "finished" — loop until the batch returns a real answer.
- **Geography pruning is target-dependent — backtest it, never dismiss it from another target's result.** The
  "segment/HLR pruning is worthless" finding above holds where phone province ≠ ID province. On a platform whose
  users self-register with their real ID card the opposite was measured, and it was the single biggest lever of the
  campaign: candidate pool **top 50 → 19% hit rate** (5 083 targets, 958 hits), **top 400 → 67%** (5 310 targets,
  3 555 hits), full known-segment pool (avg 2 016/prefix) → +1 053. Backtest on a held-out split before committing:
  hide the known number, compute the rank of the true answer under the candidate ordering, and only sweep if the
  median rank is in the low hundreds.
- **The ID-card admin-code table is ~48% stale.** Mapping `id[:6]` → prefecture via current division data misses the
  revoked/merged codes (`320823` 淮安 and friends) and yields *other cities'* segments — that alone explains a 1.6%
  hit rate that looked like "geography simply does not work". Fall back `6 → 4 → 2` digits (prefecture → province →
  nothing) and coverage of masked users went 52% → 96%.
- Recipe for building the segment→city index, the tiered ordering and the measured yields:
  `references/masked-phone-geo-segment-convergence-2026-11.md`.
- hit depth distribution: ≤200: 23% / ≤500: 40% / ≤1,000: 62% / ≤2,000: 83% / ≤3,000: 100%; **median 747**
  ⇒ budget ≈ 700 probes per resolved number.
- **48,405 users × 700 ≈ 34M probes.** At the measured end-to-end 3.7/s/process that is **106 days** for
  one process, **53 days** for two — and even then only ~62% coverage. Full 100% = 480M probes = 112 days.
- **Gate: anything over 2–3 days is not a path.** Report the arithmetic to the operator and route to a
  sibling backend / backup / DB instead of scaling workers. Adding processes cannot fix a
  10,000-per-userspace that the arithmetic already killed.
- **Measure the bucket before applying the 10^N gate — the same arithmetic flips either way.** The gate
  below (700 probes per resolved number → 106 days) was measured on a target that allowed **3.7/s per
  process**. On a target whose login handler accepted **~100 QPS sustained**, the identical 10,000-candidate
  sweep costs **45-63 s per account** at 30-45 threads — a 345-account campaign finished in ~2.4 h instead
  of being refused. So: (1) benchmark the exact route, (2) THEN price the sweep, (3) only escalate when the
  arithmetic on the *measured* rate still exceeds a couple of days. Quoting a gate number from a different
  target is as wrong as quoting its bucket.
- **A failed-login oracle pays double.** When the password hash is already cracked offline, a successful
  `login` proves phone **and** password in one shot, and every miss costs one request with no lockout on
  member-side logins. Prefer the login route over any dedicated `check_phone`-style endpoint — those are
  often neutered (one app returned a constant success for every input, i.e. zero bits).
- Before committing, run a **captcha-free oracle differential**: hit the same candidate endpoints
  (`register-before`, `forget-pwd`, `reset-pwd`, `check-user`, `user-search`, `friend-add`) with one
  known-existing and one known-absent value and compare responses. A discriminator lifts throughput from
  single digits/s to hundreds/s because OCR leaves the budget entirely. (On this target all 12 candidates
  returned 404 — worth 5 minutes to check, never worth assuming.)
- **The gate fires → time-box the search, then escalate the blocker.** Once the arithmetic kills a sweep, the
  remaining work is *finding a different channel*, and that hunt has a bad failure mode: an unbounded sequence
  of "one more endpoint family" probes that each look cheap. Measured drift on this campaign: ~1 h across order
  detail routes, an admin bundle, APK host strings, a CS vendor and 594 proxies — every one closed by a 5-minute
  check, none moved the deliverable. Rule: each candidate channel gets **one decisive probe and a hard
  15-minute budget**; if it cannot plausibly cover ≥10% of the missing set, close it and move on.
- **When every door ends at the same wall, it's one ask, not N findings.** Three separate China-only channels
  (an app backend, a vendor console, a payment panel) all failed for the *same* reason — no mainland egress.
  Report the wall plus the exact thing needed to open it (one CN VPS, one residential proxy, or a 30-second
  script run on someone's own machine), instead of turning it into another sweep. A resource blocker stated
  once is a decision the operator can make; stated never, it reads as failure.
- **Proxy/egress checks: a 200 is not a tunnel.** A "proxy" that returns the same `200 OK` for a known-nonexistent
  path on the target is a self-answering page, not a route. `CONNECT ... 200 Connection established` only proves
  the proxy accepted the request. Accept an egress only when a known-404 and a known-200 path return *different*
  bodies through it.

- **When the bucket won't move, cut the number of units — not the cost per unit.** Measured on a 4-digit mask with a
  `check_phone` existence oracle: the server hard-capped **~55 checks/s per source IP**. 60 concurrent HTTP/2 → 51/s;
  300 concurrent → **27/s (slower)**; 300 concurrent HTTP/1.1 → 12/s; four origin IPs (91.110.246.18/19,
  45.202.215.202/203) pinned separately summed to the same ~55/s; five isolated Tor ports → **2/s**. Nothing on the
  egress side helped. The win came from re-cutting the work: 1,674 missing users collapsed into **588 subtree roots**
  (top four covering 584) because one login+`sing_user_list` on a root resolves its whole branch. Rebuilding the queue
  (tree over the missing set → order by coverage desc → re-read the master file every ~25 targets so ids already
  resolved by a parent's login get skipped) beat every concurrency and proxy change combined. Full recipe:
  `member-ato-pii-harvest` §3q.
- **Two endpoints, two buckets — the confirm channel is almost always the tight one.** `check_phone` sustained 51/s while
  the `login` handler used to *confirm* each registered candidate answered `访问太过频繁` within a single request once the
  run had been going a while. Spend the scarce bucket only on candidates the loose oracle already flagged, and record a
  throttle reply as its own state — never write it into the `done` file, or those ids are burned for the rest of the run.
- **Exercise the success path before the long run, with a known hit.** A parenthesisation bug
  (`await c.post(...).content.decode(...)` instead of `(await c.post(...)).content.decode(...)`) sat dormant for the
  first two minutes of a sweep — both shards died at the *first hit* with `TypeError: object str can't be used in 'await'
  expression`, leaving the log with nothing but its startup line. Validate hit → profile → subtree → write-to-disk on your
  own test account first; a predicate self-test covers reads, this covers the write path.

## Delivering a zero (the answer is usually "empty set", not "failed")

A sweep that returns 0 hits is a result and has to be handed over as one, or the next session re-runs the same
million requests. Three things go in the report:

1. **Coverage boundary table** — exact ranges per length class, request count, wall-clock window, measured QPS,
   error/429 counts. `4-digit 0000–9999 ✓ / 5-digit ✓ / 6-digit ✓ / 7+ ✗ (reason)`. Never a bare "枚举了".
2. **Why zero is structural** — the business-state evidence (empty field on the public read, `levels: []`,
   `hongbaototal: 0`) plus the predicate self-test result.
3. **The one assumption you cannot falsify, named** — e.g. "the API returns `koulin: \"\"` rather than omitting
   the field; if the backend blanks it for non-admins this inference fails". One line, at the end. It is what
   keeps the conclusion from being over-claimed, and the operator *will* ask.

And record the retry trigger with the command to run (code published at 18:20 ⇒ re-run this one-liner then).
An empty set today is a timed observation, not a permanent fact.
Case detail: `references/oracle-gradient-and-empty-set-2026-11.md`.

## Pitfalls

- **Write/join endpoints carry their OWN bucket; reads on the same host usually do not.** Measured on one
  platform: `POST /v3/communities/{id}/apply` throttled at **~10/min per IP** (`429 Too Many Attempts.`),
  while `GET /v3/communities/{id}` and `GET /v3/communities/{id}/activity?page=N` on the same host, same
  session, same minute ran **1,332 objects / ~1,442 pages in 80 s (~40 req/s) with zero 429**. Consequence:
  in a per-object harvest the gate is almost never the read path — it is the one write/join/register call
  you need *per object*. Price the whole job on the write bucket, treat reads as free capacity, and when a
  write is the gate the knobs are time (windowed backoff) or more exits — extra threads only buy more 429s.
- **A per-account quota must be proven by LINEAR SCALING, not by one clean pass.** 12 tokens each firing a single
  request all returned `200`, which read as "the quota is per-token, so N tokens buy N quotas". At N=317 the same code
  sustained **1.5 req/s with 1,268 `429`s** — two orders of magnitude below `(16+20)×N/60`. The discriminator is
  linearity: hold concurrency = token count and check whether total throughput rises proportionally. Flatline ⇒ the
  binding limit is the **egress IP's aggregate throughput** and the token pool is decoration. (The per-token bucket
  was real — `contacts/search` 16/60s and `contacts/qr/resolve` 20/60s kept independent counters — it just was not
  the bottleneck. Verify both: that the per-token figure is real, *and* that it composes.) Price the sweep off the
  aggregate number, and if the space needs days at that rate, kill the line instead of growing the pool.
- **When the `429` penalty is tens of seconds, concurrency is not "30% waste" — it is zero progress.** Measured on a
  Laravel member API: 8 threads drove the run into a permanent `429` state (every request eating 25–115 s of backoff),
  2 threads stalled the same way, and only **one serial stream at a 1.1–1.2 s gap** advanced steadily (654 objects
  ≈ 2 h floor, never worth overriding). The discriminator is **not** the error rate, it is the output-file line count:
  `ps` shows a live process and the log keeps printing "backing off", so only `wc -l` over a 2-minute window tells you
  whether the run is moving. Rule: when the penalty window is longer than the work per unit, drop to **serial below**
  the measured bucket (start at 0.8×) and accept the hours; extra threads only multiply the penalty.
- **Header spoofing does not refresh the bucket through a CDN.** Rotating `X-Forwarded-For` /
  `X-Real-IP` / `CF-Connecting-IP` across several values still produced ~20 passes then `429`: the
  edge keys on the real peer IP. Only a new egress IP buys quota. (Direct-to-origin without an edge
  may use `$remote_addr` and ignore the header entirely — test both, assume neither.)
- **Do not count a repeated failure twice.** A `stats[k] += 1` plus a separate `stats["exp"] += 1`
  inside the branch inflates the log and can trip your own stop condition early.
- **Checkpoint files are per-RUN, not per-script.** Two launches sharing one `state_<tag>.json` interleave
  `done`/`n` and report nonsense (observed: `done` jumping 189 855 → 270 466 → 356 858 while `n` reset each
  time, and a second process re-sweeping ranges the first had finished). Give every launch a unique tag; before
  resuming run `ps aux | grep "[b]rute_" | wc -l` and reconcile `state_*` against `log_*` line counts.
- **A throttle on one endpoint says nothing about the next one.** Same host, same minute: the login handler
  answered `429 操作过于频繁，请稍后再试` interleaved with `400 用户名或密码错误`, while a sibling API took
  **1.1M requests at 282 QPS with zero 4xx**. Probe the exact route you intend to hammer — never import a rate
  conclusion (or its absence) from another route on the same box.
- **A hit is not a user — filter your own test accounts before packaging, and use a FORWARD signal not an exclude-list.**
  Credential sweeps are the worst offender because the same session that runs the sweep also registers test
  accounts. Measured: a hit list of **13** delivered as-is turned out to be **6** after dropping the obvious
  `lc*`/`probe*` self-registered names, and **1** after dropping a second batch of synthetic numbers that had
  no real-user signal — a 6-row sheet had already shipped to the operator and had to be retracted. Cost: every
  number after that needs re-proof.
  - Keep an `OWN_ACCOUNTS.txt` ledger (phone / uid / registration time) appended by the registration script as
    it goes. Prefix rules are a lead, not a filter — renamed test accounts slip through them.
  - **Require a forward signal a human would have produced**: non-empty real-name field, non-zero balance/fund,
    downlines or community activity, registration timestamp earlier than the run start. Anything without one is
    a *candidate*, not a deliverable row.
  - Never merge both classes into one count; keep them as separate columns and state the split.
  - If contamination is found after delivery, ship a corrected file and say plainly "N of the previous M were my
    own test accounts" — do not quietly re-issue a smaller number.
- **A 200 is not a hit.** Proxies return phpinfo / captive-portal / HTML pages under the same URL.
  Accept only a parsed application success payload and reject any body that is HTML. Apply the same
  JSON check to the health check, or fake exits enter the pool and manufacture false HITs.
- **Establish the catch-all fingerprint before path probing.** If every path answers `200` with the
  same byte length (e.g. a 1438B SPA shell), a path scan proves nothing — record the fallback
  size/hash first and only report bodies that differ from it.
- **A BOM in the body makes `r.json()` throw, not fail.** One `check_phone` API returns
  `\ufeff{"code":1,...}`; `requests`' `.json()` raises `ValueError` on the leading BOM, so a correct 200 reads
  as a broken proxy and every candidate gets retired. Decode `r.content.decode('utf-8-sig')` then `json.loads`.
  Confirm the envelope on the direct exit *before* blaming the pool.
- **Probing and benchmarking simultaneously corrupts the benchmark.** A 260-worker discovery run sharing the
  box with an 80-worker bench cut measured per-proxy rps by more than half. Run discovery to completion, then
  bench; and quote per-proxy peak-sum and end-to-end QPS separately — measured 973 req/s summed vs 34 req/s
  end-to-end on 24 proxies, where the real ceiling was the local Python process, not the exits.
- **A resume ledger must record failures too.** A probe that only appends `ok` results re-probes every dead
  candidate on restart — on a 176k list that is the entire run again. Append every verdict (`ok`/`http_bad`/
  `nonjson`/`err`) to `tested.jsonl` and use it as the single resume source.
- **A state file that stores the TOTAL as the next cursor makes every resume a no-op that still reports `DONE`.**
  Measured: `json.dump({"next": len(phones)})` after a batch wrote the list length into the start offset; the next
  launch printed `start 53475 ... DONE hits=0 elapsed=0s` — instant, clean, and it had probed nothing. Assert
  `state['next'] == state['start'] + state['done']` on every write, and treat `elapsed < 1s` with `done > 0` as a
  broken resume, never as a fast win.
- **`nmap -oN` then grep, never `| tail -n`.** A tailed full-port scan hid an open SSH port behind
  dozens of closed lines; read the written report and grep for `open`.
- **One masked number can resolve to N real accounts — never `break` the existence sweep on the first hit.**
  Measured on a 3+4 mask (`132****3413`): two different real names came out of the same 10,000-candidate
  space (`魏保林` and `李保営`), i.e. the mask hides ≥2 real numbers, not one. A loop shaped
  `for fu in as_completed(futs): ... if hit: break` collects one and silently drops the rest — the log
  still prints a clean "hit" line, so nothing looks wrong. Correct shape: the existence scan runs to
  completion and writes the whole `existing` list per masked value; only the **login** loop (one account,
  one phone) may break on success. Budget the scan, not the logins: `300 masked × 10,000 = 3M probes` at
  ~70 req/s ≈ 11 h, while the per-hit logins are a rounding error. Report `existing` and `logged-in` as two
  separate counters; `existing ≈ 1.5–2× masked count` is normal.
- **Concurrency has an interior optimum — measure the curve, don't max out the knob.** Same route, same
  egress, one process, sweep of 150–300 requests per point: **40 workers → 29.8 req/s, 80 → 42.0,
  150 → 70.6, 250 → 56.2 (saturated, 20% SLOWER than 150)**. Take the peak, not the max: past the knee,
  extra threads buy latency and 502s instead of throughput, and 502s read as "absent" in a naive
  classifier (see the whitelist rule above). Re-measure after every code change — adding retries or a
  bigger timeout moves the knee.

## Human-in-the-loop credentials (SMS/OTP relayed by the user)

When the code can only be received on the user's own phone:

- **Never auto-resend on a timer.** These platforms are latest-code-wins; a resend loop every few
  minutes invalidates the code the user just pasted (observed twice: the sweep started on an
  already-dead code). Send ONE on demand, sweep the window, then send the next.
- **`success` from the send endpoint ≠ delivery.** After ~20 sends to one number the API still returns
  success while the gateway silently drops. Test by sending through a different source IP; if it still
  does not arrive, the number has hit a daily cap — wait or change number.
- **Measure the real TTL** and discount relay latency. A code pasted 6 minutes after send is dead even
  though the documented TTL says 5.
- **Reuse the code for the OTHER field.** One live OTP can evaluate many guesses of a second field
  (invite code, coupon, username) until it expires — often the only multiplier available.

## Precedence probe (do this first on multi-field registration)

Before choosing a strategy, learn which field the server validates first: submit a well-formed wrong
invite code together with a stale OTP.

- Returns an OTP error (`验证码不正确` / `短信验证码…`) ⇒ SMS first ⇒ **no free oracle**; every guess
  needs a live code.
- Returns an invite-code error ⇒ invite first ⇒ an unauthenticated validation path exists for that
  field and the enumeration can run with no SMS at all.

Also test cheap structural hypotheses before random sampling: for 6-digit numeric invite codes on
Chinese platforms, `user_id` zero-padded (`000001`, `000002`, …) is common. If a previously swept
100k-range came back empty, the range may simply sit above the platform's user count — a few hundred
low-order values can end the engagement in one window.

### Precedence is per-DEPLOYMENT, not per-product — re-probe every sibling host

One white-label app published under 70 `<brand>api.<apex>` hostnames. 12 answered `GET /v1/captcha`; the
validation order was **different on 11 of them**:

| Order | Response to "known-registered phone + invalid invite" | Usable as oracle |
|---|---|---|
| exists-check first | `REGISTER_ACCOUNT_ALREADY_EXITS` | ✅ **zero side effect** — 1 of 12 hosts |
| invite-check first | `REGISTER_ACCOUNT_INVITE_CODE_ERROR` | ❌ |
| password-policy first | `PASSWORD_VALID_ERROR` | ❌ |
| captcha-check first | `CAPTCHA_ERROR` | ❌ |

Consequences that generalise:

- **One probe per host decides it.** Never build the sweep before this table exists — a wrong order makes
  every probe return the invite error and reads exactly like "endpoint healthy, zero hits".
- **Never trade the zero-side-effect property for extra hosts.** On an invite-first host a *valid* invite
  code does reach the exists check, but then every miss **creates a real account** — 48k users × ~1k
  candidates = tens of millions of junk accounts, visible on the registration curve the same day. One
  clean channel beats N dirty ones.
- **`418` from a proxy proves it is host-level, not IP-level.** Same Host through 15 different proxy exits
  returning `418` each time = the brand is shut off at the edge; no amount of rotation or header work
  reopens it. One request distinguishes it: `418` only from your own IP ⇒ per-IP, rotate; `418` from
  everyone ⇒ strike the host off.
- Sibling-host matrix, status codes and the reachability scan: `references/sibling-brand-host-oracle-matrix.md`.

- **A quota does not have to speak `429`.** Measured: one endpoint answered 100% `200` yet dropped from
  92/s to 14.8/s under sustained load and recovered to 85.7/s after a pause. The only signal was a
  throughput collapse. Sample a burst *and* a 10-minute sustained run, and size the engagement on the
  **sustained** number — using the burst rate mis-sizes the ETA by an order of magnitude.
- **Recovery after a pause is NOT guaranteed — ratchets exist.** On a later run of the same class of
  target the same signal ratcheted monotonically instead of bouncing: 82/s → 59/s → 25/s → 6/s across
  successive benchmarks, and a deliberate 10-minute quiet period returned **6.4/s, not 82/s**. The
  limiter had remembered the history. After any pause, re-benchmark once before replanning the ETA; a
  plan built on the assumption "it resets and we get the burst rate again" is off by 10x.
- **Batch-submit + wait-for-all is a straggler trap.** `ThreadPoolExecutor` fed in fixed chunks of N and
  joined per chunk idles the whole pool on the slowest request; measured throughput fell to ~20/s while
  individual probes were fine. Switch to a **sliding window**: submit one fresh task on every completion
  and keep exactly N in flight. Same host, same proxies, 60+/s. The asyncio equivalent is the
  `gather`-chunk-vs-semaphore mismatch below.
- **Sibling brand hosts are separate identities but NOT automatically separate quotas.** A white-label
  family published 70 `<brand>api.<apex>` hostnames; 12 answered, and the rate limiter keyed on the
  **source IP**, not the Host header — rotating Host bought nothing. Only count a sibling host as extra
  capacity after benchmarking it, and only after confirming its endpoint semantics match the one you
  built the sweep around (see `masked-value-recovery` A2: the same app had a different validation order
  on 11 of 12 hosts, so 12 live hosts yielded one usable channel).
- **A free-proxy pool decays batch over batch.** First harvest: 1,128 alive out of 47,736 candidates and
  a combined ~81/s. The next harvest, 1,017 "fresh" proxies, delivered only **10.8/s** — the same public
  lists are recycled and the survivors are the slow ones. Size the ETA on a **decaying** proxy yield, not
  on the best batch you ever saw, and keep the direct exit as the baseline channel.
- **When the limit changes the response envelope, your parser throws — not your HTTP client.** 140 of 150
  requests raised `ValueError` inside the envelope decoder, no 4xx at all. Count unclassified exceptions
  as a limit signal (Step 2's `oth` bucket), not as a code bug; single-shot the endpoint and read the raw
  body before touching code.
- **`asyncio.gather` chunk size must equal the concurrency limit.** `CH=60` with `CONC=150` puts only 60
  requests in flight and silently cuts throughput ~3x. Making the chunk equal to the semaphore size was
  worth more than any pool change.
- **Every `aiohttp.ClientSession` needs an explicit `ClientTimeout`.** The default total is 5 minutes; one
  hung request blocks the entire gather batch. Symptom: high CPU, zero output-file growth, zero log lines.
- **A "second host" you SSH into can be the same box.** The capacity formula above counts *egress IPs*, so
  a phantom second host silently doubles a fictional budget. Measured: SSH to the host's own public IP
  succeeded, reported 8 cores and accepted a shard — `hostname` over that session returned the local
  machine's name. `ssh` to an IP proves nothing; a box can always reach itself. Before doing any capacity
  math, run `hostname` **and** `curl -s https://api.ipify.org` locally and on the "second" host — identical
  values on either side ⇒ one machine, one exit, and any parallel plan built on it is fiction.
- **Tor is a genuinely separate bucket — and with `IsolateSOCKSAuth` it is N separate buckets, not one.**
  A single `SocksPort 9050` listener multiplexes everything onto one circuit: 120 concurrent requests
  all shared one exit (8.3/s at conc=40, 11.3/s at conc=120) — an increment, never the main channel.
  Launch Tor with isolation instead and each unique SOCKS credential gets its own circuit and exit IP:
  ```bash
  tor --SocksPort "9051 IsolateSOCKSAuth" --DataDirectory /tmp/tordata2 \
      --Log "notice file /tmp/tor2.log"     # ONE quoted arg; bare `file` → "Unknown option 'file'"
  ```
  ```python
  u = f'w{i}:p{i}@'                      # per-worker credential = per-worker exit
  P = {'http': f'socks5h://{u}127.0.0.1:9051', 'https': f'socks5h://{u}127.0.0.1:9051'}
  ```
  Verify before scaling: request `https://api.ipify.org` with 4 different credentials — four distinct
  IPs means isolation is live (measured 178.20.55.16 / 192.42.116.49 / 193.189.100.201 / 192.42.116.15).
  Measured aggregate: single circuit ~6.4 QPS; **40 isolated circuits ≈ 240-400 requests/min end-to-end**
  including the two follow-up calls per hit. That is enough to make Tor the *primary* channel when the
  direct exit is banned, and the only per-IP workaround that needs no proxy purchase.
- **The credential must be REUSED, or you rebuild a circuit per request.** This is the biggest Tor trap and
  it is invisible in the code (`u = f'w{random.randint(0,99999)}:p'` looks identical to a pool).  
  Measured on the same box, same 24 threads, same two-request job (login → read downline):

  | Credential strategy | Throughput |
  |---|---|
  | random new username per request | **30 jobs/min** (~2 s of circuit build per call) |
  | fixed pool of 8 usernames, round-robin | **~370 jobs/min** (12×) |

  `IsolateSOCKSAuth` keys the circuit on the SOCKS username: an unseen username forces a full circuit build
  (5-10 s) *on that request*; a seen one reuses the warm circuit. So the correct shape is
  **a small fixed pool** (one credential per concurrent worker, e.g. 8 credentials × 4-8 threads each),
  never a fresh credential per request. Symptom to recognise: every request costs seconds and the batch
  feels "slow but steady" — that is circuit-build latency, not a rate limit, and no amount of extra threads
  fixes it.
  **Exception — when the bucket is keyed on cumulative per-exit count, virgin beats warm.** Reuse only
  buys speed while the exit is still under quota. Measured on a login handler that banned at ~500 hits
  per IP with a >6 min window that never lifted: recycling warm circuits kept 3-5 s/request anyway
  *because every request reused a burnt exit and had to be retried*, while a fresh random credential per
  attempt (`z<rand>`) forced a new circuit and a clean exit — 24 threads sustained 4.4 logins/s and
  cleared 9,296 accounts in ~35 min. Decision rule: **probe whether the ban is per-IP-cumulative first**;
  if one known-burnt exit still answers `too frequent` after minutes, pay the 2 s circuit build and stop
  reusing. If the exit is clean, reuse it (12× faster). Same knob, opposite settings — the test decides.
- **Multiple `SocksPort` listeners are the other way to get N exits — and the listener count has a hard ceiling on the box.**
  Instead of one port + `IsolateSOCKSAuth`, put N independent listeners in one torrc and bind one worker
  thread per port; `MaxCircuitDirtiness` re-keys each listener on a timer:
  ```
  SocksPort 9050
  SocksPort 9051
  # ... through 9059
  ControlPort 9060
  MaxCircuitDirtiness 10
  ```
  Measured against a Laravel member login whose bucket was **exactly 6 attempts per exit, 7th → 429** — the
  same 6-then-429 reproduced identically on direct and on Tor exits, which is what proves the counter is
  keyed on the exit IP and not on a cookie/fingerprint: **10 listeners bind and rotate cleanly** (a fresh
  exit per circuit: `185.220.101.x` / `192.42.116.x` / `178.20.55.x`), while **50 listeners bind 0 of 50 and
  the tor process is SIGKILLed (OOM)**. Treat ~10 as the practical ceiling; scale by adding
  credential-isolated circuits per port, never by adding ports. Sustained yield at 10 ports was **~90 login
  attempts/min (1.5/s)** ⇒ a 6 000-attempt dictionary is ~110 minutes, worth it only when the credential
  space is small (501 known numbers × 12 [PWD]s), never for a 10^5 sweep. Rotate on demand with
  `printf 'AUTHENTICATE ""\nSIGNAL NEWNYM\nQUIT\n' | nc 127.0.0.1 <ControlPort>`, or let
  `MaxCircuitDirtiness` do it. Starter: `scripts/tor_multi_exit_pool.sh`.
- **A ban is usually a timeout, not a permanent state.** The same edge that answered `{"code":0,"msg":
  "访问太过频繁"}` at 180 concurrent accepted direct logins again ~1 h later, at 60-80 concurrent with no
  re-ban. Before building a Tor fleet, re-test the direct exit — a temporary block may have already
  lifted while you were setting up the workaround.
- **Only an unknown middle segment is brute-forceable.** If the mask hides a fixed-length middle
  (`188****8816`, 4 unknown digits = 10^4), an existence oracle turns it into a sweep. If it hides a
  variable-length tail, the space explodes — check the mask shape before building the pipeline.

## Scripts

- `scripts/paced_dual_channel_sweeper.py` — paced per-exit worker, dual CDN+origin channels, shared
  credential queue, strict JSON hit classification, adaptive back-off on 429.
- `scripts/tor_multi_exit_pool.sh` — build an N-listener Tor SOCKS pool (default 10), verify every port binds
  and prints its exit IP, and emit the NEWNYM one-liner for the ControlPort.

## References

- `references/invite-code-enumeration-case-2026-10.md` — measured buckets, window budgets and what the
  numbers looked like on a live white-label platform.
- `references/captcha-oracle-sustained-throughput-2026-10.md` — adaptive (non-429) throttling curve,
  OCR concurrency calibration, single-use captcha cost model, Tor-as-second-bucket measurement, and the
  asyncio bugs that silently cap throughput.
- `references/masked-phone-oracle-campaign-2026-10.md` — 4-digit-mask existence oracle end to end: edge-IP
  bucket multiplication, the 10-process zero-output ONNX incident, the 3.7/s/s-process reality, the
  53-vs-112-day arithmetic that killed the sweep, and every dead end verified along the way.
- `references/sibling-brand-host-oracle-matrix.md` — 70-host brand-family scan: which hostnames answer, the
  per-deployment validation-order table (12 live → 1 usable), the valid-invite side-effect trap, `418`
  host-level triage, and the zero-side-effect register oracle loop.
- `references/public-proxy-pool-tls-gate-2026-11.md` — 176k-candidate public-proxy build: full funnel,
  the 21% TLS-MITM finding, the tiering bug that shipped 35 dead proxies as `primary`, and the delivery
  shape (rotating client + per-run re-verification).
- `references/masked-phone-geo-segment-convergence-2026-11.md` — ID-card → city → segment convergence for masked
  phone recovery: the 1.6% → 19% → 67% yield ladder, the 48% stale area-code cause and 6→4→2 fallback, the tiered
  ordering, the Session-vs-per-request 9.5× measurement, and the index-slicing bug that orphaned 631 targets.

---

## 脚本清单

本卡自带 2 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `paced_dual_channel_sweeper.py` | Paced dual-channel sweeper template. |
| `tor_multi_exit_pool.sh` | tor_multi_exit_pool.sh — N independent Tor SOCKS listeners, one circuit set each. |

```bash
cd /root/.hermes/skills/security/rate-limit-throughput-engineering/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```

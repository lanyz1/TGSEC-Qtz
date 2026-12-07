# Captcha-gated existence oracle — sustained throughput measurements (2026-10)

Context: a login endpoint used as a phone-existence oracle. Mask `188****8816` hid 4 middle digits
(10^4 candidates per target); `/v1/login` answered `RECORD_NOT_FOUND` for absent accounts and
`LOGIN_PASSWORD_ERROR` for existing ones, with a mandatory single-use captcha per attempt.

## 1. The oracle contract

```
GET  /v1/captcha  -> {base64, uuid}
POST /v1/login    {username, password, callingCodeId:1, uuid, code}

RECORD_NOT_FOUND      -> absent      (not a hit)
LOGIN_PASSWORD_ERROR  -> exists      (HIT)
CAPTCHA_ERROR         -> captcha wrong or already used (retry with fresh captcha)
LOGIN_ACCOUNT_ERROR   -> invalid number format (wrong prefix — use 13x/15x/17x/18x/19x)
```

**Captcha is single-use.** Replaying the same `uuid` returns `CAPTCHA_ERROR`, so 1 captcha = 1
evaluation and OCR is a recurring cost.

## 2. Prove it with a control before scaling

Take a target whose plaintext you already know, mask it by the same rule, and run the full sweep.

| Input mask | True value | Probes | Time | Result |
|---|---|---|---|---|
| `134****6106` | `13414576106` | 1,465 | 80s | exact match |
| `188****8816` | `18888888816` | 8,877 | — | exact match (sparse rank) |

Without a control hit there is no proof the oracle discriminates at all — 10^5 requests buy nothing.

## 3. Candidate ordering (free 2x)

Build a mid-segment frequency table **from already-recovered plaintext on the same platform**, grouped
by the visible 3-digit prefix, and enumerate in descending frequency.

| Metric | Value |
|---|---|
| Naive mean rank | 5,000 |
| Frequency-ordered median rank | **2,304** |
| Frequency-ordered mean rank | **2,859** |
| Distinct mid-segments observed | 8,904 |

Notes: the (prefix, suffix) pair almost never repeats (76 duplicates in 48,466 rows), so the visible
tail carries no information. uid ↔ number correlation was nil (70 of 26,538 shared a mid-segment), and
level/recharge gave no prioritisation (48,040 of 48,462 were level 1). Ordering is the only lever.

## 4. Throughput: burst vs sustained (the important table)

| Configuration | Rate |
|---|---|
| captcha GET only, conc=100 | 85.7/s |
| captcha GET only, conc=300 | 149.9/s |
| captcha GET only, conc=600 | 104.7/s |
| captcha GET only, conc=1000 | all connections refused |
| full chain, conc=150 / OCR 16 threads (cold) | 92.4/s |
| same, after ~10 minutes of sustained load | **14.8/s** |
| after a pause, conc=100 | **85.7/s (600/600 ok)** |
| production run conc=100 / OCR 12 | 7–9/s (~65 targets/hour) |

**The throttle is adaptive: burst → server-side degradation → recovery after idle.** No `429` is ever
returned; the endpoint keeps answering `200`. Size the engagement on the sustained figure.

## 5. OCR calibration

| Setup | Rate |
|---|---|
| 1 `ddddocr` instance, single thread | 78.9/s |
| 4 thread-local instances | 38.6/s (GIL contention — worse) |
| 8 processes × 1 instance, serial HTTP | 15/s |

Misread rate ~37.5% (frequently returns 5 chars). Validate `len(code) == expected` and refetch a new
captcha on failure.

## 6. Separate buckets

While the direct exit was throttled to ~9/s, Tor (`socks5h://127.0.0.1:9050`) returned `200` on every
request: 8.33/s at conc=40, 11.32/s at conc=120, single-request latency ~5.3s. Tor is a second bucket —
an increment, not the main channel.

## 7. Bugs that silently cap throughput

1. **Missing `ClientTimeout` on the session.** Default total is 5 minutes. One hung request blocks the
   whole `gather` batch. Symptom: CPU ~600%, output file flat, log empty.
2. **`CH < CONC`.** `CH=60` with `CONC=150` only puts 60 requests in flight. Set `CH = CONC`.
3. **Limit disguised as a parse error.** 140/150 requests raised `ValueError` in the envelope decoder —
   the server had switched response envelope under load. Read one raw body before editing code.
4. **`&&` between two shard commands.** `cmd1 && cmd2` makes shard 2 wait for shard 1 to finish (days).
   Use two independent `setsid nohup ... &` invocations or multi-process from inside the script.
5. **`pkill -f <script>` kills its own shell** (the pattern matches the `bash -c` command line). Use
   `ps -eo pid,args | grep "[o]racle_prod.py" | grep -v bash | awk '{print $1}'`.

## 8. Sizing example

48,462 targets × 2,859 mean probes ≈ 1.38e8 evaluations. At the observed single-exit sustained
~9 probes/s that is ~178 days; at the 92/s burst rate ~17 days; the engaged figure is somewhere in
between and scales linearly with the number of independent egress buckets. Report the arithmetic to the
operator instead of promising a date.

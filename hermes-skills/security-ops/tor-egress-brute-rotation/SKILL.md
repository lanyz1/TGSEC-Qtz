---
name: tor-egress-brute-rotation
aliases: ["登录爆破被IP封了", "换tor出口接着撞库", "每IP限制怎么绕过去", "tor线路一直换着打"]
description: "Use when a per-IP login lock needs Tor exit rotation."
version: 1.0.0
tags: [tor, newnym, egress, brute, rate-limit, lockout, verification]
---

# Tor per-request rotation for rate-limited logins

Class of task: a login (or any credential check) allows only a few attempts per source IP per window, and the only way to keep a real budget is a fresh exit before every attempt. The failure this skill prevents: a rotation setup that silently stops rotating, so a multi-thousand "attempt" sweep is almost entirely lock responses and **zero credentials were actually checked**.

## Always-on rules

1. **A lock/rate-limit answer means the credential was NOT checked.** `操作太频繁`, `too many attempts`, `429`, `当前IP已被临时锁定` and equivalents are pre-check rejections. Never count one as an attempt, never advance the dictionary past it.
2. **Retry the same credential on a new exit, not the next credential.** On a lock answer: rotate, wait for the new circuit, resend the SAME credential. 3–4 rounds. Only a non-lock answer (wrong-password or success) is a tested credential.
3. **Prove the exit changed before trusting the run.** Sample the exit IP through the same SOCKS port twice with a NEWNYM in between. Two identical IPs = rotation is broken; every later attempt is hitting one burned exit.
4. **Report `tested=N`, never `requests=N`.** The only number that goes to the user is the count of non-locked, actually-checked credentials. Lock counts are infrastructure noise.
5. **Lock scope first.** One locked username retried from a different exit: still locked ⇒ account-scoped lock (rotation will not help; stop and re-plan). Clears ⇒ per-IP lock, rotation is the right tool. Do this before spending a dictionary.

## Procedure

### 1. Know which Tor you have

- System service (`tor@default`, ports 9050/9051): often allows a null `AUTHENTICATE`. Do not stop or kill it — it is preinstalled infrastructure.
- Isolated instances started with `CookieAuthentication 1`: the control port **rejects a bare `AUTHENTICATE`**. The `SIGNAL NEWNYM` is then silently ignored and the exit never changes. This is the single most common rotation bug.

### 2. Cookie-authenticated NEWNYM

Read `<DataDirectory>/control_auth_cookie` and send its hex form on one control connection per attempt:

```
AUTHENTICATE <hex cookie>
SIGNAL NEWNYM
QUIT
```

With a per-instance rc (`SocksPort 9070`, `ControlPort 9170`, `DataDirectory /tmp/torinst10`, `CookieAuthentication 1`) the cookie is `/tmp/torinst10/control_auth_cookie`. A correct NEWNYM returns `250 OK` twice; anything else means no rotation happened.

### 3. Verify the exit actually changed

```
curl --socks5-hostname 127.0.0.1:<socks> https://api.ipify.org   # before
# NEWNYM, wait 4–6 s for the new circuit
curl --socks5-hostname 127.0.0.1:<socks> https://api.ipify.org   # after
```

Different IPs ⇒ rotation works. Same IP ⇒ fix the control auth before sending another credential request. `scripts/rotate_verify.py` does the whole cycle and returns a non-zero exit when the IP did not change.

**A live `requests.Session` pins its SOCKS connection — build it AFTER the NEWNYM.** Rotating the circuit while an open Session keeps the old socket means every later request still leaves through the burned exit: the responses are all lock/ban noise while the progress counter climbs. Create (or close and rebuild) the Session per circuit, and treat a same-exit observation as a bug in the loop, not as a stubborn target.

### 4. The send loop

For each credential: rotate → wait (≈4 s; new circuits need time to establish) → send → classify the answer as `LOCK` / `WRONG` / `HIT`. On `LOCK`, retry the same credential up to 3–4 times; on exhaust, leave it untested and move on. Count only `WRONG`/`HIT` in the tested counter.

Parallelism multiplies the budget only if every worker has its own instance and its own cookie. N workers all sharing one SOCKS port share one exit — that is a single IP budget with N× the noise.

**Batch shape that matches a 5-per-IP gate:** one worker = one instance; take 5 credentials from a shared queue, NEWNYM, wait ~6 s, send the 5, rotate again. Measured with 5 isolated instances against a Laravel admin login: ~70 real checks/min sustained, ~930 checks in 11 min. Size dictionaries against that figure and against the app's per-IP budget, not against the instance count.

### 5. When a run is dominated by locks

Treat it as a rotation bug, not a hard limit: check (a) control-port auth, (b) exit-IP change, (c) instances actually bound to the ports the workers use, (d) sleep long enough for circuit establishment. Re-run with a 10-credential probe and confirm 10/10 non-lock answers before restarting the full sweep.

## Sweep end: clean up in the right order

Before deleting the case directory (scripts, tokens, harvested PII), **revert every trace the sweep left on the target**: stored XSS/HTML in profile or payout fields, pending withdrawal/recharge requests, test accounts, KYC submissions. Once the case credentials are deleted, the target-side changes cannot be reverted from this box — that is an irreversible trace. Revert first, then purge the case.

## Pitfalls

- Bare `AUTHENTICATE` on a cookie-auth control port fails silently; NEWNYM is ignored and the run is all lock noise.
- **Two-tier rejection: soft limiter then hard ban.** `登录失败次数过多` is the per-window limiter; after it comes a hard block (`您的 IP … 已被禁止访问`) that 403s the whole admin area for tens of minutes. Once an exit returns the hard block it is done — rotate, never retry that exit, and do not read the hard block as a wrong credential.
- Two identical exit IPs after NEWNYM = rotation broken; do not start a sweep on that signal.
- A lock answer is not a wrong password; advancing the dictionary on it silently skips every credential behind the lock.
- A `HIT` counter that increments on any non-empty response is a false-positive machine — parse the app envelope, not the HTTP status.
- Do not stop or mask the system `tor@default.service` during teardown; it is preinstalled infra, not part of the sweep (isolated instances are the sweep's own and must be killed by PID).

## Scripts

- `scripts/rotate_verify.py` — cookie-authenticated NEWNYM plus before/after exit-IP check; exits non-zero when the exit did not change.

---

## 脚本清单

本卡自带 1 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `rotate_verify.py` | Cookie-authenticated Tor NEWNYM + exit-IP change verification. |

```bash
cd /root/.hermes/skills/security-ops/tor-egress-brute-rotation/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```

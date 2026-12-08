---
name: domain-owner-credential-recon
aliases: ["查域名注册人邮箱", "域名whois邮箱能进吗", "找站长邮箱撞密码", "域名持有人邮箱翻一遍"]
description: "Use when hunting a domain owner's mailbox or registrar."
version: 1.0.0
license: MIT
platforms: [linux]
tags: [pentest, whois, registrar, mailbox, recovery, imap, smtp, dsn]
category: security
---

# Domain-Owner Credential Recon

For engagements where the objective is not the web app but the **person behind a domain**: get their mailbox, or find a reset path into their registrar/DNS account. Typical shape: an operator registers domains with a privacy-friendly registrar and a WHOIS-isolated mail domain, and every account-recovery path on earth terminates in that one mailbox.

This skill is the chain: map ownership → read every recovery flow → **prove** the mailbox is the choke point → probe the mail surface → stop honestly.

## When to use

- WHOIS/RDAP gives a registrant email (often a throwaway domain) and the client asks for "the password or a reset path".
- A mail domain resolves to a self-hosted server and every registrar/DNS recovery email lands on it.
- You need to decide whether to spend on mailbox brute force, social engineering, or host compromise.

## Phase 0 — Map the ownership surface (all of it, per TLD)

Do not trust the registrar name in the brief; read it from WHOIS/RDAP per domain, because one operator will mix registrars across TLDs.

```bash
whois <domain> | grep -Ei 'registrar|registrant|email|name server|creation|expir|status'
curl -s https://rdap.org/domain/<domain> | jq '.entities[]?.vcardArray'
dig +short MX <domain>; dig +short NS <domain>; dig +short TXT <domain>; dig +short TXT _dmarc.<domain>
```

Record four things per domain: **sponsoring registrar**, **DNS provider** (NS may be a different company), **MX**, and **registrant email**. The registrant email is usually the whole objective.

Pitfalls that change the plan:
- `Registrar:` is the *sponsoring* registrar. A `.cn` can be sponsored by a wholesale registrar (WebNIC / WCCL and similar) while the end user actually holds an account at some downstream reseller — the reseller, not the ICANN registrar, is where the password reset happens.
- DNS NS often belongs to a third company (e.g. a registrar-adjacent DNS brand). That is a second account with its own recovery flow — enumerate it, do not assume it is the same login.
- Check domain status flags (`clientTransferProhibited`, `clientDeleteProhibited`). If both are set, transfer/delete attacks are off the table; do not spend time on EPP code paths.

## Phase 1 — Read every recovery flow, then prove circularity

For each account layer (registrar, wholesale registrar/reseller, DNS provider), fetch the provider's own KB/FAQ and write down the exact recovery action. Typical outcomes:

| Layer | Recovery action | Lands on |
|---|---|---|
| Retail registrar | email code to account primary address (+ optional SMS/2FA), then support ticket | account email |
| Wholesale registrar | partner clicks "Retrieve Registrant Login Info" → system emails the **domain registrant** | registrant email |
| DNS provider | account email reset | account email |
| Mail server itself | admin panel reset (usually gated), no self-service | admin |

Then state the finding explicitly: **all paths terminate at the registrant mailbox ⇒ the mailbox is the single choke point**. That is a real deliverable even when no credential is obtained, and it stops the team wasting days on transfer/EPP/support angles.

Sanity checks before believing it is circular: is the WHOIS email actually the account email? Registrar forgot-password forms sometimes reveal account existence by message text — test the target address against a random one; a uniform "if an account exists…" answer means the question is unanswerable from outside, not that the email is correct.

## Phase 2 — Characterise the mail surface

1. **Resolve the MX and scan all TCP ports.** Note which are reachable *from your egress*.
2. **Verify suspicious ports from outside before calling them closed.** A per-IP ban on 22/25 while 443/465/993 answer makes a port scan report `filtered` for an open service. Use a multi-node probe (check-host.net `check-tcp` JSON API: request_id → check-result; `{"time":…}` = connected, `{"error":"Connection timed out"}` = blocked) — every node connecting while you are refused ⇒ per-port IP ban, not a closed port.
3. **Authentication-required submission is not an enumeration surface.** On 465/submission, `VRFY`/`RCPT` return `530 Authentication required` before any address is checked; unauthenticated enumeration only exists on 25.
4. **Test catch-all before any RCPT-based enumeration.** Send `RCPT TO` for a known address, a random local part, and an obviously fake one. All `250 2.1.5 Ok` ⇒ catch-all domain, recipient enumeration is dead — stop, do not build a user list.
5. **Use a sender domain with a valid MX.** A nullMX sender (`example.com`) makes every `RCPT` fail `550 5.7.27 … does not accept mail (nullMX)`; that is sender verification, not "no such user".
6. **DSN probe to tell a local alias from an external forward.** RCPT with `NOTIFY=SUCCESS,FAILURE,DELAY`, a random local part, and an envelope sender you can read. The target's `Successful Mail Delivery Report`:
   - `<probe@dom>: alias expanded`, no `relayed to` ⇒ alias expanded **locally**; the mailbox lives on this host (so the WHOIS address is probably the real account — brute force is aimed correctly);
   - `relayed to <host>` or an external MTA's DSN ⇒ real forward; the `Received` chain names the landing domain, which becomes the new target.
   - A **success** DSN never discloses the alias target; only a failure DSN (`Final-Recipient`) or host access does.
7. **Delivery obstacles are policy, not dead ends.** `451 4.7.1 Try again later` = greylist: retry from the **same IP** after ~200 s with the same (IP, MAIL FROM, RCPT) triple. `554 5.7.1 Spam message rejected` = IP reputation/DNSBL; change exit, not body. Sender domains with SPF `-all` are rejected outright, `~all` usually pass — check `dig txt <sender-domain>` before using a disposable mailbox as the envelope sender.

## Phase 3 — Credential material, in cost order

1. **Reuse from adjacent assets** (highest value): platform admin/member passwords, config files, git repos, S3 objects. A password that works anywhere the operator owns is worth more than any dictionary.
2. **Leak sources with a control query.** Always run a second, known-breached address through the same API in the same run. An API that answers `Not found` for everything is broken, not a negative. Free/keyless sources worth trying: LeakCheck public API (metadata only, but the control makes the negative real), Proxynova COMB (`api.proxynova.com/comb?query=`), Hudson Rock Cavalier (infostealer infections by email/domain/username). Cloudflare-fronted search sites (Dehashed, BreachDirectory) need a real browser and usually an account — record them as "not accessed", never as "no records".
3. **Name-keyed combolists** (`query=<local part>`) return same-handle accounts from unrelated people. Treat them as candidates to test, never as attribution; a `laozhou@163.com` hit says nothing about `laozhou@target.lat`.
4. **Username existence before dictionaries.** If IMAP/SMTP errors are uniform (`AUTHENTICATIONFAILED` for existing and non-existent users alike) and timing is flattened by `auth_failure_delay`, you cannot tell whether the account name is right. A catch-all domain and an unknown login name both make a big dictionary return zero while looking like "strong password". Enumerate names elsewhere (panel username oracle, WHOIS derivations, staff patterns) before spending on a 100k+ list.
5. **Webmail is often not the path.** A gate that 302s everything to a login route which itself 404s (nginx 404 but the path prefix reaches the app, e.g. a Flask/Werkzeug 404) means the login page is *broken*, not protected — there is nothing to brute there. Confirm with path-normalisation, traversal and trust-header variants, then drop it.

## Phase 4 — Honest stop conditions

Write the negative with its evidence, and name what was **not** tested rather than implying exclusion:

- mailbox: catch-all confirmed / auth errors uniform / N attempts without lockout / DSN says local alias;
- registrar: every recovery flow lands on the mailbox, locks prevent transfer;
- leaks: control query proved the API works, target absent;
- not tested: paid leak APIs, social engineering, host compromise.

Never present a reset path as available when it still requires receiving mail at the target mailbox — that is the same as no path.

## Pitfalls

- **Registrar name from the brief is often wrong.** Read WHOIS per domain; the operator mixes registrars and DNS providers.
- **Wholesale registrar ≠ user account.** Recovery is triggered by the reseller/partner, and the email goes to the registrant. There is no self-service portal for the end user.
- **A `filtered` port from one vantage is not a closed port.** Per-IP, per-port bans are the norm on mail hosts.
- **Catch-all kills RCPT enumeration.** Verify with three recipients before building any user list.
- **nullMX sender fakes "user does not exist".** Use a real-MX sender domain.
- **Greylist looks like a policy rejection.** Retry the same IP after ~200 s.
- **Dirty proxy IPs get 554 on DATA.** Rotate the exit; do not rewrite the message.
- **Proxy banner false positive.** When probing 25 through SOCKS/HTTP proxies, require the target hostname in the `220` banner — otherwise you are reading the proxy's own Postfix.
- **Success DSN hides the alias target.** Do not claim you learned the forwarding address from it.
- **Uniform IMAP errors + flat timing = no username oracle.** Do not infer existence from them.
- **Do not brute before enumerating names.** A million-password run against the wrong account reads exactly like a hardened one.

## Scripts

- `scripts/smtp_catchall_dsn.py` — one-shot unauthenticated SMTP probe: banner + EHLO, sender check, catch-all verdict across N recipients, optional `--dsn` request; supports `--socks host:port` for ports your own egress cannot reach and TLS on 465. Prints the verdict per step so the transcript can be pasted into evidence.

## Related

- `smtp-pentesting` — SMTP mechanics, open-relay and spoofing detail.
- `egress-rotation-and-ban-hygiene` — exit rotation and per-IP ban triage.
- `password-spray-methodology` — dictionary/pattern generation once a valid user list exists.

---

## 脚本清单

本卡自带 1 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `smtp_catchall_dsn.py` | Unauthenticated SMTP probe: catch-all detection + optional DSN request. |

```bash
cd /root/.hermes/skills/security/domain-owner-credential-recon/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```

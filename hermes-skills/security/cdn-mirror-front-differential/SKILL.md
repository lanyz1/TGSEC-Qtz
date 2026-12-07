---
name: cdn-mirror-front-differential
aliases: ["同一个站两个镜像不一样", "镜像站POST能过这边不行", "镜像前端封我不封他", "两边镜像策略对不上"]
description: "Use when CDN mirror fronts differ on POST policy or IP ban."
version: 1.0.0
tags: [pentest, cdn, mirror, brute, ban, egress, admin]
---

# CDN Mirror Front Differential

A platform that fails over between mirrors publishes the same backend behind several CDN fronts. The fronts differ in ways that decide the engagement: one blocks POST, another forwards it; one shows the app your banned IP, another shows its own edge pool; one is the only path to 25+ checks/s, another NATs every client into a blacklisted /24. The two failure modes this skill prevents are concluding "login closed / brute infeasible" after testing a single front, and burning a dictionary against an account whose lock counter was already hot.

## Always-on rules

1. **A new hostname is not a new asset until one authenticated GET proves what is behind it.** Replay a token you already hold against the host and compare the payload. Identical `id`/data = the same backend behind another front (a new path, no new data); a different payload = a separate deployment worth testing for vendor-default admin credentials.
2. **Method policy is per-front — probe the method you actually need.** The same backend answered 502 to every POST on one CDN and 200 on another. One GET to the public config path plus one POST to the login prefix classifies the front; testing only GET files a usable front as dead.
3. **The CDN edge may itself be the ban surface.** An origin published as `IP:port` in a domain pool can present every client to the app through one NAT range; that range can already be blacklisted, and then that front is dead for everyone. Read the app's own IP echo or ban text before trusting a front — do not infer from your own egress IP.
4. **The origin's hash rate is the ceiling; fronts only widen the pipe up to it.** A permissive front delivered 25–40 auth checks/s from one host where a rotating proxy pool delivered ~2/s. Two fronts at ~30/s each produced ~60/s total and then flattened — that flat point is the origin's bcrypt limit, so more fronts past it buy nothing.
5. **Profile lock behaviour per candidate account before buying dictionary time.** Send 3–5 wrong credentials at each username and record the exact message. On one panel the super-admin auto-locked at ~10 failures with a counter that survived the lock expiry (a single wrong password after expiry re-locked it), while staff accounts absorbed 10k–80k failures each with no lock at all. Locking accounts allow about one check per window and are closed to a dictionary; the non-locking accounts are the real dimension.
6. **The weakest staff account beats the super admin; the first token goes to the role-escalation probe.** A role carrying `admins.create` / `admins.edit` can create a role-1 super admin, reset the admin password, and unlock accounts. Validate on a friendly or replica instance first; after a hit, escalate before any data pull.
7. **Report real checks, rate, and per-account state.** `front / real checks / total / rate/s / hit|no-hit`, and name which accounts were skipped for locks. A total that includes lock responses is fabricated.

## Procedure

### 1. Map the front estate

Pull the operator's own client artifacts — the app ships the mirror list so it can fail over. Full recipe: `references/front-enumeration-from-client-artifacts.md` (hot-update `.wgt` → bucket URLs → public-read `<brand>-domain.json` / `<brand>.json` manifests).

### 2. Classify each front — one request per cell

```bash
# GET: is the app behind this host at all?
curl -s -o /dev/null -w '%{http_code}\n' "https://$H/api/admin/public-config"
# POST: does this front forward the method?
curl -s -o /dev/null -w '%{http_code}\n' -X POST "https://$H/api/admin/auth/login" \
  -H 'Content-Type: application/json' -d '{"username":"probe_nouser","password":"x"}'
# same-DB: replay a token you already hold
curl -s "https://$H/api/auth/userinfo" -H "Authorization: Bearer $MEMBER_TOKEN"
```

Keep a table in the case file: `host | CDN | GET | POST | same-DB | ban state`.

### 3. Pick the front and measure it

POST=forward + ban=clean + same-DB=yes. Before queueing any list, measure the login flow at a fixed worker count and record checks/s — the ETA comes from that number, not from thread count.

### 4. Profile accounts, then spend dictionary

3–5 wrong passwords per candidate username, log the literal message, split never-lock vs count-lock vs manual-lock (see `references/account-lock-and-role-escalation.md`). Run the dictionary only on never-lock accounts. Name variants + local-language top-10k + global top-30k + local top-40k all missing across ten staff accounts means the [PWD] is not dictionary-shaped — stop and state it rather than queueing the 1M variant.

### 5. First hit → escalate, then dump

With a staff token, read its role's permission list. If the role has `admins.create`/`admins.edit`: create a role-1 admin, then either reset the locked admin's password or unlock it. Then dump with the super-admin token, not the staff token.

## Pitfalls

- A front that serves GET fine can still 502/403 every POST — classify by method, not by uptime.
- Wildcard DNS makes any guessed subdomain resolve; a 404 from the origin means "no vhost", not "wildcard absent".
- A bucket root at 403 does not mean its config objects are private — the app fetches them unauthenticated from end-user devices, so those keys are readable by design.
- `IllegalLocationConstraintException` on an S3 root means the bucket exists in another region; it is not "no bucket".
- A freshly created admin-panel DB backup can be deleted before the download request lands — do not plan offline hash cracking around it. Confirm the file is actually retrievable right after creation, not just that the API record says completed.
- A packed APK shows `classes.dex` / `classes2.dex` as directories with obfuscated names and the app package absent from plain strings — detect that before spending cycles on jadx; the real dex needs a runtime memory dump.

## References

- `references/front-enumeration-from-client-artifacts.md` — hot-update bundle and public bucket manifests → full mirror list.
- `references/account-lock-and-role-escalation.md` — lock mechanisms, per-account profiling, and the role-tier escalation payload.

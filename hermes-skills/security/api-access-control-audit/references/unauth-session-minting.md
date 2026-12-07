# Unauthorized session minting, hidden-route differential, and harmless credential verification

Depth for rule 2 (404 as a hidden-route class), rule 16 (assigned sessions from `/authorize/<provider>`) and rule 11 (send-capable endpoints). Measured on a white-label casino/payment family where the H5 front-end was a soft-404 SPA and the API gateway hid its authenticated surface.

## 1. `/authorize/<provider>` branch matrix

- Enumerate the provider branches from the client bundle (`google` / `facebook` / `wechat` / `apple` / `mobile` / `virtual`), then POST each one with a **garbage body**: `{"userinfo":{"grant":"authorize","code":"x"}}`, then `{}`, then a body naming another uid.
- Record per branch: status, whether a token came back, and the uid inside it. A branch that answers `200 + JWT` to all three is missing verification entirely.
- **The control is the sibling branch.** `403 accesstoken error` from the provider that still verifies is what converts "the API is permissive" into "this one branch lost its check".
- **`payload ignored + identical uid on every call and every host` = hardcoded fallback account.** Map it: one uid per environment (prod and dev differ) — that map is the fix requirement (`verification failure must not fall back to a fixed identity`) and it tells you which environment's data you are about to read.
- Then **consume** the token (rule 3): `access-token` / `Authorization` / `X-Token` header against account, order and record endpoints. A `200` with the user's own data = the server treats it as a real session. `scope:login` tokens still get `403` from agent/promoter endpoints — record the ceiling instead of claiming escalation.
- Also replay it against **every backend of the family**, dev and prod both directions (rule 5). Same key ⇒ accepted on the production backend ⇒ real account ⇒ payout/PII fields. Use the two-token shape diff to prove the account is not yours, and stop at a single-record PoC.

## 2. Hidden-route differential (the 404 class)

- Baseline: with **no** credential the path answers `404` with a tiny body (`9B Not Found`). With a valid token: `200`. The route was never absent — it is hidden from unauthenticated callers.
- Therefore run the path list **twice**, and only the "non-404 with credential" set is the attack surface. Keep `403` separate: it means the route exists but wants a higher scope.
- **Sweep with read-flavored leaf names only** — `info list detail records logs history stats config rank commission total count export announcement service …` — and exclude write verbs (`bind set claim apply send create buy transfer`) so an empty body cannot mutate anything (rule 11's sweep trap).
- Cap and quote it: on one gateway, 21 parent paths × 137 names = **2877 probes, 5 hits, all already known** — that number is what entitles the report to say "the authenticated surface is fully enumerated". Without the sweep count it is an opinion.
- The same run kills false negatives: a route list built from the *front-end* bundle is a superset in the wrong direction (it lists SPA routes, not API routes), so always finish with a credential-carrying sweep rather than a name-based guess.

## 3. Soft-404 SPA → the real bundle

- Signature: **every** path returns the same byte length of HTML → soft 404; every "JS file" you download is the identical `index.html`. Stop and pivot.
- Real assets live on the host the page `preconnect`/`dns-prefetch`/`modulepreload`s: `https://static.<brand>meta.com/assets/js/index-<hash>.js`.
- Mine from the bundle, in this order: global URL table (every backend host, dev included), request body field names per action, the sign function, hardcoded crypto (`key`/`iv`, any `VITE_*` secret written at build time), then the SPA route table.
- Hardcoded client crypto means the request-encryption layer is public: note it, but the session/authorization findings usually outrank it.

## 4. Verifying leaked push / SMS credentials without delivering

- A console that echoes its own upstream error is a credential leak: the FCM registration token or server key appears inside the message.
- Verify against the **provider**, with a dummy target: `InvalidRegistration` / `MismatchSenderId` / `410 Gone` = the credential is well-formed and **nothing was delivered**. Never verify by calling the platform's send endpoint with a real recipient.
- SMS: only formats the API itself rejects (`00000000000` → `手机号不正确`, `+` prefix, empty). One call to a send-capable endpoint is one real send attempt — decide once, then stop.
- Report the capability (mass push / smishing surface), the credential's state (valid vs already revoked), and explicitly that no human received anything.

## 5. Offline HS256 crack (and how to report the failure)

```
python3 -c "import json;print(json.load(open('tokens.json'))['base'])" > jwt.txt
hashcat -m 16500 -a 0 jwt.txt <wordlist> -r /usr/share/hashcat/rules/best64.rule --potfile-path hc.pot --force
tr '\r' '\n' < hc.log | grep -aE "Recovered|Status|Exhausted|Speed"
```

- `hashcat` writes progress onto a single `\r`-overwritten line; a plain `grep` of the log looks empty even while it runs. `tr` first.
- No `rockyou.txt`? SecLists ships it compressed: `Leaked-Databases/rockyou.txt.tar.gz` unpacks to the full 14.3M list; the `rockyou-<NN>.txt` files are nested samples, not the full set.
- A hit = forge a token for any uid (full account takeover). No hit after a full rules pass = say "exhausted N candidates, 0 hits" and note that the chain does not depend on the key.

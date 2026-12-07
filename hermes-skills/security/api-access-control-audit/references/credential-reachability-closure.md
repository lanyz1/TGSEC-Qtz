# Credential reachability: locate the carrier, then close the face

Use when the objective is "every user's password / security answer" and rounds of endpoint work have not produced one. The answer depends on **where the credential is physically stored**, not on how many more mint/reset/inject endpoints get tried. Do this in order; each step either finds the carrier or produces a falsification line for the report.

## 1. Split the readable stores from the authenticating store
The auth check almost never runs against the analytics/archive store you can read. Prove it instead of assuming:
- Fire one request that writes a uniquely identifiable event (a send with a marker, a login attempt on a test account) and immediately query the store you can read for that marker.
- Zero hits = different cluster. Stop planning anything that depends on reading live events (OTP codes, fresh sessions) out of that store, and stop re-sending the trigger.

## 2. The field sweep must cover short aliases, and must eyeball raw documents
A regex of `password|pwd|md5|密保` misses `pw`, `pass`, `p`, `psw`, `cred`, `auth`, `secret`, `hash`, `salt`, `login`.
- Expand **every** index's mapping into full field paths, not top-level keys only.
- Then pull 2–3 raw documents from the most user-shaped index and read every key by eye. An aggregated field list built from a sample will hide keys that appear in a minority of documents.
- Treat a 0-row index as *no data*, not as *present but unreadable*; check counts before drawing either conclusion.

## 3. Claims decode is the gate for every "token for arbitrary identity" claim
```python
p = tok.split(".")[1]; p += "=" * (-len(p) % 4)
claims = json.loads(base64.urlsafe_b64decode(p))
```
Compare `claims["uid"]` with the uid supplied. Same uid across every call, or the caller's own uid, means the endpoint mints a fixed/guest identity and ignores the input — **not** account takeover. This is the single most common false positive on `/authorize/*` surfaces; do not write the finding before the decode.

## 4. Self-scope vs real IDOR, three checks
1. Same route with own uid / third-party uid / no uid — byte-compare. Identical means the parameter is ignored.
2. Read your own object before and after a write that returned 200 for a foreign id. Changed = the write landed on **you**, disclose that, do not report a victim-side effect.
3. Send an object where a scalar is expected (`{"match_all":{}}`). A parser error naming that field proves the value reached the query body; an unchanged response proves it was dropped.

## 5. Batch route dispatch: allowlist + dry-run
The dangerous sweep is not the injection payload, it is a write route in a list of 250 reads. Filter by an explicit read-only allowlist of route names, print the final list before dispatch, and dump each response to disk for later field analysis instead of re-calling.

## 6. Third-party login branches verify provider tokens server-side
`403 accesstoken error` from `/authorize/facebook|google|telegram` means the server exchanged the token with the provider. A provider user id scraped from an avatar URL (`graph.facebook.com/<id>`) is **not** a credential and cannot be substituted for `unionid`/`openid`. Probe each branch once with a garbage token; the branch that answers 200 is the finding, siblings answering 403 are the control.

## 7. OTP flows: what is actually testable
- Send-code endpoints frequently answer `{"code":200}` for numbers that do not exist and never echo the code. That is expected behaviour, not a bug to report.
- The code can only be obtained if you control the receiving number or can read the live store (step 1 disproves the second). Without either, the flow is closed: do not brute 6-digit codes.
- A `grant` / envelope parameter that answers `invalid grant` to every candidate string is not a naming puzzle — it means the body must be the app's encrypted envelope. Read the app's own call site for the envelope before spending more guesses.

## 8. Default-credential testing has a hard stop
≤3 attempts per account within the engagement's stated cap; where the response carries a remaining-attempt counter (`left`), that counter is authoritative — the moment it decrements, freeze the account and record the spend. A default-password hit rate is not a deliverable unless you also hold a large account→login-identifier mapping.

## 9. Writing the closure
Three parts, all numeric, no process narration:
1. **Face exhausted** — read-only routes swept `N`, credential-field hits `M` (name each and its scope), archive indices `K` with recursive field sweep results, hosts `L` with real TCP handshakes on 27017/6379/3306/5432.
2. **Nature of the result** — not "we did not find it" but "it is not in the API response by design"; name the store that holds it.
3. **Remaining paths** — code execution on the API host, a leaked DB connection string / SSH key, or a real operator credential. Say plainly that the interface layer cannot open it.

Every dead end gets one line: endpoint → evidence (`status`, error text, decoded claims) → "do not retry". That list is what stops the next round from re-walking the same 11 surfaces.

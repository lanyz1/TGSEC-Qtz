# BOLA Parameter Sweep

Finding list/detail endpoints whose owner filter is unbound, by replaying one candidate object identifier across the whole route list. Complements the per-endpoint identity tests in SKILL.md rule 3 — this is the *discovery* pass.

## Inputs

1. Route list: every GET path mined from the front-end bundles (plus the `endpoints.txt` you accumulate). Dedupe on path, strip query strings.
2. Three to five **real foreign identifiers** of different types, taken from an earlier leak — e.g. a tenant/seat id (`csId`, `chargeId`), a user id (`userId`, `createId`), a phone/JID (`login`, `username`), a task id (`taskId`), a group id (`groupId`). Real values only: fuzzing with `1`/`999999` produces type errors that read like enforcement.
3. A low-privilege token for the same host.

## Procedure

1. For each route × each identifier, GET `path?<param>=<foreign>&pageNum=1&pageSize=3` with the low-priv token, 3–4 threads, per-request timeout ~25 s.
2. Print one line per non-empty answer: `HIT <path> [<param>=<id>] total=<n> len=<n> <first 300 bytes of body>`. Keep the raw hits in a file; do not judge inside the loop.
3. Classify outside the loop, in three buckets:
   - **foreign** — a returned row carries the foreign id in any owner field, or the row's owner is a third tenant.
   - **own** — every row's owner equals your uid; the parameter was ignored, or the query re-applies token scope.
   - **global** — the table is platform-wide by design (send/retry/scan logs); these are data-exposure findings, not authorization findings, so tag them separately.
4. **Own-id control, mandatory:** re-send each `foreign` hit with your own id. Byte-identical body ⇒ the parameter is inert; record "filter not bound" and move it to the falsification list.
5. Confirm each surviving hit by hand once, printing `total` and two full rows, so the report shows the foreign owner and not just a `total`.

## Coverage proof for a full-space sweep

A sweep whose whole point is "every tenant / every id was covered" needs three proofs before its numbers can be reported. Skipping any one of them turns a bug into a confident zero.

1. **Positive control through the real parser.** Pick an id you already know returns rows, run the *exact* sweep function on it, and require a non-zero hit. Print the raw response body of that one probe. Enumeration APIs do not standardise their envelope: one returned `{"accountList":{"rows":[],"total":N}}` while the sweep read `data` — 88,000 ids scanned, every one scored 0, and the "platform has no rows above X" conclusion was manufactured entirely by the parser. One control call would have caught it.
2. **Probe above the ceiling you think you have.** The largest id in your own dump is a property of your dump, not of the id space. After the scan looked complete at 88,452, a range above it surfaced three tenants never seen before (and the next 20,000 above that confirmed the true ceiling). Report the ceiling only after a range above it returns empty.
3. **Distinguish "no data" from "no permission".** When a module's routes exist in the bundle but every call returns empty, read the token's permission list (`getInfo`-style) before writing "tenant-isolated": a permission array containing `counter: []` means the module was never granted, which is a different report line from "no records exist". Empty list + empty detail (`...Vo?id=1..N` all blank) + absent permission = "interface exists, not granted", not a data finding.

## Sibling routes: one erroring handler does not close the table

- When a route answers an app/build mismatch (`当前前端应用版本不一致`), that is a legacy or deprecated handler, not a closed surface. Find the sibling the current front-end actually calls for the same data and test that one; the working sibling may hand you the whole table.
- A sibling that ignores the tenant parameter and returns the same `total` for every value is a **full-table dump** — confirm by sending an empty value and a nonexistent one and diffing `total`, then treat the size as the platform-wide population.



## Dumping a confirmed endpoint

- Read `total` first; the page size cap is frequently 500 and the UI default (100) silently truncates. Loop `while len(rows) < total and page < ceil(total/pageSize) + margin` — a fixed `page < 20` cap costs 80% of a large table.
- Append one JSON object per line to `<name>.jsonl`, then gzip. On resume, keep the last `page`/id cursor in a sidecar file rather than re-reading the gzip.
- A killed writer corrupts the gzip trailer: recover by splitting `backup.gz` on the `\x1f\x8b\x08` member magic and gunzipping each member, rather than discarding the file.
- For phone-number counts, `gzip -dc f.jsonl.gz | grep -o '"login": [0-9]\+\?' | cut -d' ' -f2 | sort -u` is far faster than JSON-parsing 20M rows in Python; merge per-table uniques with `cat uniq/*.txt | sort -u`.

## Field semantics before you claim a format

- Map columns by dumping two **raw** rows before answering a "is it this format?" question. In this family (`chats` / `getAccountChat`) the mapping is: `csUsername` = sending seat's username (`login` + 4-digit device suffix), `login` = the sending seat's **own** number, `username` = the **customer/contact** number, `createDate` = event time. Both number fields arrive as JSON integers — cast to `str` before any prefix test.
- **Verify the roles mechanically before any group-by:** `str(r['csUsername']).startswith(str(r['login']))` must hold and `str(r['username'])` must differ from `str(r['login'])`. Treating `login` as the customer inverts every per-tenant country profile — and the output still looks plausible (counts add up, percentages sum to 100), so the error never announces itself. A row where the two are equal is a test/self-chat seat: drop it before deriving country distributions.
- A seat whose `csUsername` has a device suffix proves nothing about the contact: strip the suffix by matching the `login` prefix, never by `[:-4]` on arbitrary length.
- **Counters are not records.** A table keyed `(userId, stDate, addCount)` is a per-day statistic; the per-event detail (main account, fan, country, task no) lives in a different endpoint that may be role-gated (`403 没有权限`). Say which you hold; offer a reconstructed export from the event tables only after naming the missing columns (ticket no, country, definition) instead of presenting a counter table as the requested export.
- Derive country from the dialling prefix with longest-prefix match (~60 codes covers most of a global list), and label it as derived in the deliverable.

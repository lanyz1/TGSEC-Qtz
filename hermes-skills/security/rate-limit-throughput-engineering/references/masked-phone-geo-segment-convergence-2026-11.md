# Masked-phone recovery by ID-card → city → segment convergence (2026-11, measured)

Target class: a member platform dump with 116 397 unique accounts, of which 21 106 phones stored masked as
`133****8888` (prefix 3 + suffix 4 known, middle 4 unknown). Goal: restore plaintext. Everything below is a
measured yield, not a proposal.

## Yield ladder (cumulative)

| Path | Result |
|---|---|
| `phone_plain` field present in the same dump | **13 713 free** — check the schema before anything else |
| Multi-binding: ids with >1 phone in the phone→id master | 16 014 extra candidates, login-verified → **9 459 real (59%)** |
| Masked→plain via any other plaintext pool / team subtree / password-token field residue | ~1 600 real; the field-residue route was 1 real out of 225 candidates |
| ID `[:6]` → area-code segment sweep | **1.6%** (9 488 targets) → abandoned |
| ID → city, top 50 segments/prefix | **19%** (5 083 targets → 958 hits) |
| ID → city, top 400 (city → province → global freq) | **67%** (5 310 targets → 3 555 hits) |
| Full known-segment pool (avg 2 016/prefix) | +1 053 |
| Full allocated space (~6 357/prefix) | final long pass |

Final state at 98.9% main-number plaintext: 115 117 / 116 397; remaining 1 280 masked, 1 216 of them with an ID.

## Why the first-6-digit attempt failed

`id[:6]` → prefecture through the *current* administrative-division table resolves only ~52% of users, and a large
share of the misses are **revoked codes** (`320823` is pre-merger 淮安). Misses fell through to an empty candidate
list or, worse, to another city's segments — which is why the hit rate sat at 1.6% and looked like a dead end.

Fix that took resolvable coverage from 52% → 96%:

```python
def id_city(card6):                 # 6 → 4 → 2 fallback
    return areas.get(card6) or areas.get(card6[:4]) or provname.get(card6[:2])
```

## Building the segment → city index

```bash
/root/venv/bin/python3 -m pip install phonenumbers        # venv has no `pip` binary, use -m pip
# division data: github modood/Administrative-divisions-of-China
curl -s -o /tmp/areas.json     .../areas.json
curl -s -o /tmp/cities.json    .../cities.json
curl -s -o /tmp/provinces.json .../provinces.json
```

Iterate 51 prefixes × 10 000 (prefix+4) values through `phonenumbers` → `seg_city.json`: **510 000 entries, 344
cities, 175 820 unresolved (`中国`)** — unresolved ≈ not an allocated block, exclude from the pool. Runtime is
long enough that this must be a background job (`tee segcity.out`), not a foreground call.

## Candidate ordering (the whole trick)

Per masked user, build the candidate list in tiers and sort each tier by **observed segment frequency in the
already-plaintext population** (`Counter(phone[:7])` over the dump):

1. segments belonging to the ID card's **city**
2. segments belonging to the ID card's **province**
3. all segments observed anywhere in the platform (global frequency)
4. all allocated segments for that prefix (full space, ~6 357)

Cut at `TOPN`. The same list at TOPN=50 / 400 / full produced 19% / 67% / — hit rates, so TOPN is the throttle
for yield vs time; price it as `users × TOPN ÷ rps`.

## Oracle and classification

The login endpoint is the oracle (no separate existence endpoint needed; it also confirms the password when the
hash is cracked):

```
密码错误 / 登录成功 / 您的账号当前存在风险  → exists
当前账号未注册                              → absent
其他(访问太过频繁…)                          → None → retry, never write to done-file
```

The `else → True` bug produced a 100% hit rate and 195 fake rows; four spot checks via real login exposed it
(three `当前账号未注册`). Always re-verify a random sample through the live login before rebuilding the deliverable.

## Throughput

- `requests.Session` per worker, 60 workers, two processes: **314 rps each, 630 rps combined**.
- Per-request connections (no Session) read 25–40 rps on the same host — that is TLS handshake cost, not a bucket.
- 1.04M probes finished in 51.6 min; 22.0M probes across 2 837 targets finished in ~1.5 h.

## Pitfalls that cost real coverage

- **Index slicing against a mutating done-file silently orphans targets.** `todo[i::2]` recomputed after a restart
  left 631 of 2 315 users unscanned while both shards logged `[DONE]`. Hash-partition or freeze the todo snapshot.
- **Proxies are a trap once Session already gives 300 rps.** 260 TLS-clean candidates summed to ~62 rps and one
  slow proxy can hold a single 2 016-candidate user for hours. Direct + Session beat the pool outright.
- **The team/subordinate route is bounded by password recovery, not by the API.** `sing_user_list` does return
  full subordinate phones, but only ~26% of parent password hashes were cracked, and accounts without direct
  subordinates return `{"list": [], "cc": …}`. Worth one probe, not a campaign.
- **Some "plaintext" rows are wrong.** A phone marked plaintext logged in as `当前账号未注册` — multi-binding
  candidates inherited from a shared number can be the *other* party's. Verify a sample before treating a source
  as authoritative.

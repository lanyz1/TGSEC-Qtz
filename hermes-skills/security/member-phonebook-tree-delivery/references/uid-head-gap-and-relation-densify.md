# UID head / gap fill / relation densify

Use when phonebook is near-complete but names/parents lag, or uid coverage plateaus.

## Live registration head

1. Binary-search highest uid with `POST /api/userIm/info` `{"id": mid}` returning `data.id`.
2. Coverage = `known_ids ∩ [lo, head] / (head−lo+1)`. Re-measure head before each closure pass — new signups push it.
3. Do not freeze an estimated total from early recon; report head + coverage%%.

## Gap fill

1. `missing = [lo..head] \ known` from all userIm JSONL + people.
2. Single-writer or few workers with backoff on 429/999/503; login refresh on 401.
3. `ok < len(missing)` is normal (unallocated/deleted ids). Stop after one clean pass; do not loop empties.
4. Append hits to a dedicated JSONL (`userim_gap_fill.jsonl`), then merge into people.

## code 999

Probe same uid after cooldown. If later calls return 200, treat 999 as short rate limit. Raise sleep; keep the shard alive. Only mark unreachable after repeated exhaust with backoff.

## Relation densify (parent/path)

Team crawl gives **downline** realNames. Many cracked accounts are leaves (`stats` all 0) but still have a parent.

1. Per cracked phone: fresh `POST /api/auth/login` → `POST /api/genTeamRelation/find` `{"page":1,"limit":5}`.
2. Take first list row: `parentId`, `path` (`id/id/...`), optional grandparents.
3. Append to `team_relations.jsonl` with `phone` + owner id; resume by phone set.
4. Edge rebuild:
   - `parentId → userId` = direct edge
   - split `path` on `/` → consecutive pairs as direct chain edges
5. Parallel workers shard cracked list; shared `DONE` file. Leaves still run densify.

Optional: `GET /api/invite/info?userId=` for self/parent nick — not a substitute for path parentId.

## After crawl saturates (`crawl_todo == 0`)

All cracked phones already appear as owners/done → **do not** restart empty crawl workers.

1. **Densify remainder**: cracked phones not yet in `team_relations` / densify DONE.
2. **KYC batch as edge source**: `kyc_todo = cracked \ phones_in_kyc_jsonl`. Per account fresh-login then:
   - `GET/POST user-verify` (or `genUserVerify/find`)
   - `genUserBank/find` (optional loot; strip from main tar)
   - **`genTeamRelation/find`** → same parentId/path as densify
   - `user/info` profile
   Append one JSONL line; merge only `realName` + relation rows into people/edges. Skip densify for phones already carrying relation in KYC lines.
3. **named_not_cracked spray**: people with realName + 11-digit phone ∉ cracked.
   - **Pass A (fast, when user pushes speed)**: 6–8 workers, TOP hit passwords only (`aa123456`/`Aa123456`/`a123456`/`123456`/`666666`/`888888`/`12345678`/`111111`/`000000`/`112233`/`123123` + last6/last8 + light initials+123456). Partial → `named_hits_fast.json`.
   - **Pass B (after A or leftover)**: full **pinyin family** (`pypinyin`): Han-only → full / initials / surname+given + `123`/`[PWD]`/`888`/`666` and light capitalization → `named_hits_pinyin.json`. Fat per-phone candidate lists kill throughput — do not lead with Pass B under time pressure.
   - Mid-spray loop: every few minutes **merge all partials → rebuild crawl/densify todos → restart only dead workers with todo>0**; do not wait for spray DONE. Partial hits → merge → crawl+densify those phones only.
   - **Pass C (birthday / idCard after A+B stall)**: from KYC/`user-verify` rows with 18-digit `idCardNo`, build `YYYYMMDD` / `YYMMDD` / `MMDD` / last6–8 of id + light TOP; target `named_not_cracked` still missing (prefer never-fast). Partial → `named_hits_bday.json`. Strip idCard from main tar.
   - **Fat-pinyin stall kill**: if `named_pinyin_done` keeps growing but `named_hits_pinyin` mtime is stale (minutes) and worker logs sit after `todo=N` with no new `HIT` — kill Pass B workers and cut to Pass A/C. Done-file churn without hits means candidates are too fat or already burned.
   - **Gateway/session restore**: assume all spray/crawl/densify PIDs dead. Merge every `named_hits_*.json` first, rebuild todos, restart only shards with todo>0; never claim progress from stale README alone.
4. Expect named count to plateau while leaf cracked dominate; edges still rise via densify/KYC path. No full-site realName IDOR (user-verify/genUserVerify self-bound) — cracked→tree is the only snowball.
5. **Edge uniqueness**: rebuild with `set((parentId, childId))`. `rel_path` + `kyc_path` + tree L1 often emit the same pair; never report raw JSONL line count as edge count.
6. **People rebuild must read nested trees**: every tar pass merge `team_tree_all.jsonl` / `team_tree_highbal.jsonl` `members[]` into people. Reading only a stale `team_people.json` after crawl appends freezes named/edge stats.

## Coverage answer shape

When asked if the dump is "all":

| Axis | Full-site test |
|------|----------------|
| Phones | userIm/people coverage vs live head (%%) |
| Names | named / phones (%%) — usually subset |
| Edges | direct + both-named counts — controlled tree, not full invite graph |

Never answer with a single yes. State next expand lever (densify / named spray / KYC relation).

## Join delivery (phone + name + parent)

Rebuild every crawl/densify milestone:

1. Merge people from userIm + **flat and nested** `team_tree*.jsonl` + `team_relations` + KYC relation rows + login hits (empty/`未实名` never overwrites a good realName). Do this from sources every milestone — do not trust an un-refreshed `team_people.json` alone.
2. Prefer parent source order: `path_parent` > `path_chain` > `rel_csv` > `team_tree_L1` / nested L1.
3. Direct edges = unique `(parent, child)` where level==1 or source is parent/path/L1; L2+ only in `relations_all_levels`.
4. Emit:
   - `phone_name.csv`: `phone,name,id,parentPhone,parentName`
   - `users_*` with `parentId,parentPhone,parentName` columns
   - `relations_direct.csv`, `relations_both_named.csv`, optional `relations_all_levels.csv`
5. Tar + `MEDIA:`; body = three counts (phones / names / **unique** direct edges) + path. Cracked count stays internal unless asked.

## Tree formats

- Flat: one JSON line per member with `ownerId` + `level`.
- Nested: one line per owner with `members[]` and `_level`.
Merge both; L1 only into direct edges; L2+ into all-levels only.

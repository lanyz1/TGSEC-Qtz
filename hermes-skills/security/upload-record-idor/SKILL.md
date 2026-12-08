---
name: upload-record-idor
aliases: ["绑头像接口传的是文件编号", "上传记录id能改成别人的", "换个文件编号就绑上了"]
description: Use when a bind endpoint takes an upload record id. 口语：绑头像的接口传的是文件编号
---

# Upload-record IDOR → arbitrary file read

An endpoint that takes an opaque upload-record id and attaches it to a profile field is the single most common place a file-storage app forgets an ownership check. When it does, the endpoint becomes an **arbitrary file read oracle**: one request per id returns the real URL of a file that belongs to someone else.

## Where to look

- Params: `cor_id`, `file_id`, `media_id`, `attachment_id`, `image_id`, `upload_id`, `photo_id`.
- Endpoints: `onUpdateAvatarDone`, `setAvatar`, `bindCover`, `updatePhoto`, `attachFile`, `saveAttachment`, `submitProof`, `bindMaterial`.
- Pair it with the upload-token API: `getUploadToken`-style calls return `{record_id, key, host}`. **The bind endpoint reuses that same id space across all users**, which is what makes it enumerable.
- Front end obfuscated and the rule table incomplete? Recover the real XHR list from a chromium NetLog dump — `references/api-surface-capture.md`.

## Probe (five requests, before anything else)

1. Log in once with a low-privilege test account; note its `uid` and token.
2. Find your own record id from the upload-token response, then try `own_id ± 1..10` — ids are autoincrement and global.
3. Call the bind endpoint with **your** uid/token and the **foreign** id.
4. **Read the whole response body, not just the status code.** Many implementations resolve and echo the public URL (`data.info.avatar = https://cdn/u_id/2026.../x.jpg`). That echo is the entire primitive — no second request needed.
5. Download the returned URL and look at the file. Confirm with a second id far away in the space.

Contrast check that separates a real finding from a permissive design: call `updateBankCard` / `updateAddress` / `deleteX` with a foreign object id. If those return a "not exist" code, the app *does* do ownership checks elsewhere and the bind endpoint is genuinely broken.

## Enumerate

Sample first, then commit:

- Probe ~1,000 ids spread across the space (step = span/1000).
- 85% alive → full sweep is worth it. Below ~10% → stop; the records were purged.
- Liveness correlates with recency: latest ids ~52% alive, mid-history ~85%, and the earliest ranges may be operator-uploaded marketing assets rather than user data.

Scale:

- `requests.Session` keep-alive per worker.
- 20 threads ≈ 85 ids/s single process; **4 processes × 25 threads ≈ 200–245 ids/s**. Watch for rate-limit/auth codes before widening further.
- Persist **URLs only** — one JSONL per process (`{"cor_id":..,"url":..}`), no shared lock. Never download during the sweep: the URL list is the asset, the files come later.
- Run `scripts/upload_record_sweep.py` instead of rewriting the loop.
- **Unique upload count ÷ 3–5 is the user-count estimate** — it beats any single roster. A "team tree" export covers one agent's downline, not the platform; quoting it as the platform total understates a breach by an order of magnitude. Corroborate against an independent counter (fund-flow rows, registrations per wave) before writing a number in a report.

## Pitfalls

- **One active token per account.** Logging in from a second script revokes the first token; every worker then returns the auth-error code (700 / 1008) while the sweep keeps "running" and collecting nothing. Log in once, write the token to a file, pass the file path to workers, never re-login mid-run.
- **Kill by PID.** `pkill -f <script>.py` matches the invoking shell's own command line and can SIGTERM/SIGKILL your session. Use `pgrep -f` → `kill <pid>`, and pattern on the full `python3 -u <script>` invocation.
- **Geometry alone misfires.** ID cards are landscape 3:2, but so are operator marketing posters and conference photos. Geometry cuts volume; OCR then vision decide.
- **Classify in batches; a full-file decode pass gets OOM-killed.** Read `Image.open().size` before `.convert("RGB")`, cap pixel count, keep ~16 threads and 2,000-row batches — a 500k sweep with 40 decode threads exits 137 and loses everything it had collected.
- **Candidate rate, candidate precision and direct hit rate are three different denominators.** Never multiply or substitute them; derive the reported document count from a direct OCR/vision rate on a random *unfiltered* sample (`references/file-read-oracle-enumeration.md` §3.5).
- **Dead records return 404 with a ~150-byte HTML body.** Filter on `Content-Length` (> 30–40 KB), not on status alone.
- **tesseract on a full-size phone photo is ~30 s and unreliable.** Resize to ~900 px wide and crop the top ~35% where 「中华人民共和国」 sits. That title is a far better keyword than `公民身份号码` (large print vs small). OCR is a *filter*, never proof — confirm every reported hit with vision.
- **Local OCR/download jobs starve the API sweep** for CPU and bandwidth and can halve throughput. Finish the URL sweep first, classify afterwards.
- **Never quote OCR-derived place names** in a report (`扶余` came back as `扶休`); quote what vision shows.
- **A business precondition can short-circuit before the object check.** "Assets already collected", "real-name required", "not in review" — such responses mean the handler never looked the foreign object up; they are not evidence the ownership check passed. Re-test with an account/object that satisfies the precondition. Reading "no IDOR" out of a precondition error is how the biggest hole gets missed.
- **Object-mutation endpoints are the last layer tested and the highest yield.** When RCE, SQLi, SSRF, upload and framework paths all die, do not declare the app exhausted — walk every `update*/delete*/bind*/set*` method with a second account first.
- **A seeded stored XSS is a waiting game, not a plan B.** It needs a human to open the review queue; keep a no-human-trigger path (an enumerable read oracle) running alongside instead of idling on callbacks.

## Evidence standard

Per confirmed hit: `cor_id`, resolved URL, file size, pixel dimensions, the visible name + document number, and the file kept locally untouched. The API response (code 0 plus the foreign URL) is the reproduction; a screenshot of the bind call alone is not enough.

## Related: upload gateway as a phishing host

When the same target lets you PUT files to its upload host, test `.htm`, `.shtml`, `.svg` — blacklists often block only `.html`/`.php` while `.htm`/`.shtml` are still served as `text/html`. Verify with `curl -X PUT`, then fetch the file and check `Content-Type`. A page served from the operator's own CDN domain is far more credible than any external phishing domain.

## Files

- `scripts/upload_record_sweep.py` — parameterised multiprocess sweep (token-file based, resumable, URL-only output).
- `references/file-read-oracle-enumeration.md` — classification pipeline: geometry, fast OCR, vision confirmation, disk-safe download.
- `references/api-surface-capture.md` — recovering hidden API paths from obfuscated bundles (chromium NetLog / dump-dom) and reading third-party chat-SaaS tenant config for operator attribution.

---

## 脚本清单

本卡自带 1 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `upload_record_sweep.py` | Sweep an upload-record id space through a bind endpoint, recording resolved URLs only. |

```bash
cd /root/.hermes/skills/security/upload-record-idor/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```

---
name: upload-service-and-bucket-mining
aliases: ["扫到一个裸奔的上传服务", "对象存储桶能列目录", "找到个上传接口没鉴权", "桶里全是别人的文件"]
description: "Use when an exposed upload service or bucket is found."
version: 1.0.0
tags: [pentest, upload, swagger, object-storage, s3, minio, bucket, ocr, credentials, pii, 上传服务, 对象存储, 桶]
---

# Exposed upload service + bucket: end-to-end

A standalone uploader (own port, JSON envelope `{"success":false,"error":"..."}`), a bucket host
(`file.*`, `oss.*`, `s3.*`), or both, is a first-class asset. The uploader is often the only way to
stat or sign keys in a bucket that refuses anonymous listing; the bucket is often where user
screenshots with plaintext credentials live. Work both sides in one pass.

Treat **list / read / write / delete** as four separate verdicts and report them separately.

## 1. Fingerprint the uploader and pull its spec

- Root often 404s. POST-fuzz a wordlist: routes that exist but are GET-only answer **405**, not 404 —
  that is the signal. Retry every non-404 with GET before discarding it.
- Docs usually live at `/docs` and `/swagger/` (301 to `index.html`). `curl -sSL` to follow, then read
  the Swagger UI's inline `config = {...}` and take its `"url"` — the spec is one level off
  (`/swagger/doc.json`), not `/swagger/v1/swagger.json`.
- Parse `paths` + `definitions`; the response schemas (`FileAttributes`, `TempURLResponse`,
  `PresignedUploadResponse`) tell you the fields before you probe. Full sequence in
  `references/swagger-discovery.md`.

## 2. Abuse the file-manager endpoints

- `POST /api/v1/presigned-upload` — unauth presigned PUT. The response leaks the cloud AK inside
  `X-Amz-Credential`. The server normally randomizes the key (`uploads/YYYY/MM/DD/<hex>`), so treat it
  as a write primitive, not arbitrary-key overwrite — send a custom `path`/`key` once to confirm the
  server ignores it.
- `GET /api/v1/info/{path}` — HeadObject oracle: existence, size, content_type, visibility for any key
  in the bucket. Use it to test backup/dump candidates (`backup.zip`, `db.sql`, `uploads.zip`, `.env`) that
  a refused listing will never show. Directory prefixes return `文件不存在` — no listing here.
- `GET /api/v1/temp-url/{path}` — signs a GET for any key, including objects outside the public prefix;
  needs a known key. Pair with the info oracle to confirm one first.
- `DELETE /api/v1/delete/{path}` — frequently disabled server-side (`删除操作已禁用`). Test once against a
  key you created, never against app data.
- Upload allowlists are usually images only; prove upload with a real jpg/png, not `text/plain`.

## 3. Enumerate the bucket

- Path-style beats query-string behind edges: `GET https://host/<bucket>/` returns `ListBucketResult`;
  `?list-type=2` is often reset. Paginate with `?marker=<last key>`.
- Close the loop on a write: PUT a unique marker, re-list to confirm the key count rose, DELETE it,
  re-list. A bare 200 is not a write primitive.
- Non-UUID keys are usually other testers' probes (`*_anon_*`, `*probe*`, `app_config`, `*_canary_*`).
  Read them — they show what was already tried — but do not mistake them for app data.
- Sample magic bytes of the biggest objects before claiming backups exist: `ftypisom` = MP4, `ffd8ff` =
  JPEG, `504b0304` = zip. All-video/all-image means no dump in the bucket.

## 4. Harvest credentials/PII from user uploads

- The same bucket usually holds registration/login screenshots with **plaintext phone + password**,
  KYC ID cards (name + 18-digit ID), and team-dashboard screenshots (real names). This is the cheapest
  account-takeover source on a member platform.
- Do **not** OCR hundreds of thousands of images blind. Filter first: portrait ratio `h/w >= 2.0`,
  width 900–1300, size 300–600KB is the phone-screenshot band. ID cards are landscape or ~1.67 ratio.
- `rapidocr_onnxruntime` reads phone screenshots reliably; regex the text for account/phone, password,
  real name, ID number, inviter ID. Pipeline and regexes: `references/screenshot-ocr-harvest.md`;
  runnable harvester: `scripts/bucket_screenshot_harvest.py`.
- Chain the hit: phone+password → member login → `account/info` → team/agent endpoints. Screenshot
  passwords are often still valid, and one harvested agent account beats a thousand OCR rows.

## 5. Pitfalls

- Uploader `delete` and anonymous bucket delete are different verdicts; test both, report separately,
  never remove keys you did not create.
- `info/{path}` with `../` is router-normalized by the HTTP framework (`Cannot GET /api/etc/passwd`) —
  no traversal there; do not spend time chasing LFI.
- Public write is a poisoning primitive, not data access. Prove it with a benign marker and leave it.
- Registration may validate name↔ID against a third-party real-name API (`姓名与身份证号不一致`).
  Generated IDs fail; do not build a registration chain on fake identities.
- The bucket's public-read listing and the uploader's signed URLs are separate permissions: a key that
  is invisible in the list can still be fetched via `temp-url` if you know its name.

## Deliverable

- Verb verdict line: `list OK / read OK / write OK (self-cleaned) / delete disabled`.
- Key inventory (`key`, size, mtime) and the harvested-PII CSV with one row per image.
- A short note on where the credential chain terminates (looted account / team view / blocked by level gate).

---

## 脚本清单

本卡自带 1 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `bucket_screenshot_harvest.py` | Harvest PII/credentials from user-uploaded screenshots in an anonymously |

```bash
cd /root/.hermes/skills/security/upload-service-and-bucket-mining/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```

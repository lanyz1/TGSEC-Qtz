---
name: public-bucket-credential-mining
aliases: ["公开桶里翻用户上传", "对象存储里挖密钥", "bucket里全是身份证", "公开bucket怎么翻凭证"]
description: Use when a public bucket holds user uploads; harvest creds.
---

# Public Bucket → Credential → Account Chain

## 参考文件

本卡内容在 `references/`，共 1 件：

- `references/cn-member-api-auth-surface.md`（3.1K）— CN member-app auth surface (hd / moviecra style kit)

## When to use
- A platform's file host (`file.*`, `img.*`, OSS/S3/MinIO) answers anonymously.
- A member API returns presigned upload URLs (`/api/getUrl`) that expose endpoint, bucket path, AK and region.
- Goal is real user PII (names/phones/hierarchy) or account takeover rather than a bucket-exposure report.

## 1. Enumerate
- Read the presigned URL: host, bucket prefix, `X-Amz-Credential` (AK ID), region.
- Anonymous list — **path-style beats query-string at the edge**:
  - `GET https://<host>/<bucket>/` → 200 `ListBucketResult`
  - `GET https://<host>/?prefix=` → commonly 403 even when the path form works.
- MinIO/S3 V1 listing: parse `<Key>`, `<Size>`, `<LastModified>`, `<NextMarker>`; paginate with `?marker=<NextMarker>` while `<IsTruncated>true</IsTruncated>`. Pass NextMarker verbatim — MinIO may append a cache suffix (`[minio_cache:v2,return:]`) and the marker still resolves. Keys are often UUIDs with no extension.
- Real buckets reach 300k+ objects. Paginate in a background job appending `key<TAB>size` to a file; never hold the listing in memory.

## 2. Write test
- `PUT /<bucket>/<unique>.txt` with a marker body. 200 means anonymous write.
- `DELETE` often returns 204 while the object persists — verify with a follow-up GET. Report "write confirmed, delete ineffective"; never claim cleanup that did not happen.

## 3. Classify before OCR
- Users upload ID cards, bank cards, avatars, payment proofs, and **screenshots of the registration/login pages**.
- Cheap dimension probe without full download: `GET` with `Range: bytes=0-8191`, then `PIL.Image.open(BytesIO(content)).size`. Range is honored (206).
- Phone screenshots are portrait: `h > 1.7*w`, `w < 1600`. ID cards are landscape or large (1–5MB). Registration/login screenshots cluster around 400–500KB.
- OCR only the portrait/size-filtered band. Full-bucket OCR over 300k images takes days and is not worth it.
- Set expectations from the band: ~0.1% credential hits (roughly 2 pairs per 2,000 images at 300–600KB). Run the OCR as a background trickle and keep other attack surfaces moving; the band is dominated by ID-card fronts, not screenshots.
- Files 10–66MB with `ftypisom` magic are user video uploads — skip them; they are not backups, databases or payloads.

## 4. OCR extraction (rapidocr / ddddocr)
- Names `姓名\s*([\u4e00-\u9fa5]{2,5})`; ID `(\d{17}[\dXx])`; phone `(?<!\d)(1[3-9]\d{9})(?!\d)`.
- **Registration/login screenshots carry plaintext credentials**: `账号|手机号码` + `密码|登录密码` + `真实姓名` + `身份证号码` + `推荐人ID`. Password pattern `(?:登录密码|密码)\s*([A-Za-z0-9!@#$%^&*._-]{4,24})`.
- Write every row to CSV immediately (`key,name,id_card,phone,account,password,raw`) and flush — OCR jobs get killed by call timeouts.
- Dedupe by ID number; one user may have front, back, bank card and screenshot keys.

## 5. Chain to accounts
- phone+password → member login (solve captcha) → `/api/account/info` (`user_id`, `real_name`, `pid`, `recommend_user`) → `/api/group/statistics` (`group_users`, `level`).
- The screenshot's `推荐人ID` and info's `pid`/`recommend_user` are hierarchy edges. Harvest accounts with `group_users > 0` (agents) — those yield team lists.
- Level-0 accounts return `超出查看限制` on team endpoints; treat team size as the qualification filter, not every harvested account as useful.

## Reference
- `references/cn-member-api-auth-surface.md` — endpoint/field/status-code contract for the hd/movie_cra member kit (login, register, findpassword, captcha, team gate).

## Pitfalls
- Registration validates required fields **before** the invite code: `实名字段不能为空` does not mean the recommend code was valid. Do not infer code validity from field-order errors.
- Captcha keys are single-use after the first successful validation and the consumption is atomic (no concurrent race), but there is no lockout and unlimited attempts while unvalidated.
- Admin/member login contracts differ per kit: read the SPA bundle for the exact JSON field name (one kit uses `user_name`, not form `name`). Map status codes before brute-forcing: captcha error vs password error vs session expired.
- Team screenshots (`我的团队` / `团队总注册 N人`) contain only team counts, no member rows — do not log them as harvested team data.
- Other testers' probe files (`app_secret`, `_probe_*`, `anon-test-*`) may sit in the bucket as 0-byte markers — do not mistake them for leaked config.
- Anonymous-read buckets often also allow write; test both but never overwrite existing user files.

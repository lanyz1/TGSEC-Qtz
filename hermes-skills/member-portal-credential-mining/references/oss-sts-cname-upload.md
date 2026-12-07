# Aliyun OSS STS upload via the CNAME publicHost

Applies when an app's `oss/sts` endpoint returns temporary STS credentials plus `{bucket, dir, publicHost}`.

## Endpoint selection

- `oss-accelerate.aliyuncs.com` and region endpoints (`oss-cn-hangzhou.aliyuncs.com`, `oss-cn-shanghai...`) may answer `400 PublicEndpointForbidden` or `403 AccessDenied` — the STS policy is scoped to the custom domain, not the raw OSS endpoint.
- Working form: `oss2.Bucket(auth, "<publicHost>", "<bucket>", is_cname=True)`. `publicHost` is the host from the STS response (for example `speedoss.example.com`).
- Plain `oss2.Bucket(auth, host, bucket)` prepends the bucket name and fails DNS (`<bucket>.<host>`); `is_cname=True` is required.

## What the policy usually allows

- `PutObject` under the STS `dir` prefix, and often the whole parent prefix.
- `ListObjects` denied: `AccessDenied by authorizer's policy`.
- Object keys are `<epoch_ms>-<8 random>.<ext>` — unguessable — but the bucket is public-read, so any key you already know is readable without auth.

## Content type controls rendering

Uploading a key ending `.png` with header `Content-Type: text/html` stores that content type; `curl -I` against the public host confirms `200` with `text/html`. The operator's own domain then serves your page. It does **not** execute inside an `<img>` tag — only top-level navigation or download renders it.

## Dependency fix

`pip install oss2` can pull a pyOpenSSL that errors with `module 'lib' has no attribute 'GEN_EMAIL'` on import. `pip install -U pyopenssl` resolves it.

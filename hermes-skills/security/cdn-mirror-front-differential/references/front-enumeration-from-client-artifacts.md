# Enumerating the Front Estate from the Operator's Own Client Artifacts

When the target is CDN-fronted with wildcard DNS, the operator's own client (APK, hot-update bundle, H5 build) ships the full list of API hosts and site mirrors so the app can fail over between them. Extract that list instead of guessing hostnames.

## 1. Pull the client distribution

- The APK / hot-update host is usually a sibling of the family domain (`app.<domain>`, `download.<domain>`) or a CloudFront / S3 / COS URL taken from the download page.
- uni-app hot-update packages are plain zip: `curl -o 101.wgt https://app.<domain>/101.wgt && unzip -o 101.wgt -d wgt_x`.
- `wgt_x/app-service.js` carries the whole frontend bundle.

## 2. Mine the bundle for hosts and manifest names

```bash
grep -ohE 'https?://[a-zA-Z0-9._/-]+' app-service.js | sort -u
```

That yields bucket endpoints and manifest names, e.g. `https://<brand>.oss-cn-beijing.aliyuncs.com`, `https://<bucket>.s3.<region>.amazonaws.com`, plus the app's API base.

## 3. Fetch the manifests — public-read by design

The app fetches them on end-user devices with no credentials, so the objects are readable even when the bucket root answers 403. Probe name shapes: `<brand>-domain.json` (array of API base URLs), `<brand>.json` (array of site/H5 URLs), `<brand>-api.json`. Both the S3 and the OSS copy often exist — try every bucket found in step 2.

A bucket root answering `IllegalLocationConstraintException` means the bucket exists in another region; its root listing stays 403. That is not the same as "no bucket".

## 4. Classify every host found

For each host: DNS → CDN vendor (`cloudflare` from NS/cname, `*.wcdnga.com` = WangSu, byteshield and friends) → GET on a public config path → one POST to the login prefix → same-DB check.

Same-DB check: replay one authenticated GET with a token you already hold. Identical `id`/payload = the same backend behind another front (new front, no new data). A different deployment = a separate DB, worth testing for vendor-default admin credentials.

## 5. Output table

`host | CDN | POST policy | same DB | ban state` — keep it in the case file; the campaign picks the row with POST=forward and ban=clean.

## Pitfalls

- A front that serves GET fine can still 502/403 every POST — test the method you need before counting the host as usable.
- Wildcard DNS makes any guessed subdomain resolve; a 404 from the origin means "no vhost", not "wildcard absent".
- A domestic origin published as `IP:port` in the pool can be unreachable through foreign proxies and may NAT every client into one range the app already banned — read the ban text before spending time on it.
- Private buckets still leak their config keys: the app's own unauthenticated fetch proves the key exists even when the bucket root is 403.

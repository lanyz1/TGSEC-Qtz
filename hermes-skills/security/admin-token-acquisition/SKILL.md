---
name: admin-token-acquisition
aliases: ["只有管理员token能拉全量", "搞到管理员那枚接口凭证", "管理员token怎么偷", "拿后台api的令牌", "没token拉不了数据"]
description: Use when an admin API token is the only path to full data. 口语：只有搞到管理员那枚接口凭证才能拉全量数据
---

# Admin token acquisition

Use when: every privileged route returns 401/403, the admin SPA is a JS bundle you can read, and the full user/records table sits behind that one token. The goal is an admin session — not a report.

## 参考文件

本卡内容在 `references/`，共 1 件：

- `references/admin-gate-matrices.md`（4.1K）— Admin gate matrices

## Order of operations

1. **Pin the auth contract before spending a single guess.** Submit the login with the exact JSON field names the bundle uses (`user_name` vs `name`, `mobile` vs `username`). A wrong field returns a field-validation error, not a credential error — reading it as "wrong password" wastes a whole dictionary. Map the response ladder first: field-empty → captcha-wrong → user-exists-wrong-password → success.
2. **Measure throughput with 200–500 tries at 8 and 16 workers before committing a large dictionary.** When the server generates the captcha image, throughput is server-bound: 8→13 workers moved 9.1→8.5/s, i.e. flat. If 8 and 16 give the same rate, workers are not the lever; budget wall-clock from the measured rate and pick dictionary size to fit.
3. **Exploit captcha-key semantics.** A captcha key stays valid across unlimited *failed* attempts and is consumed only by the first *successful* validation. Fetch one key, try candidate passwords against it until one passes the captcha check (the response stops saying "captcha wrong"), and only then fetch a new key. Rotating keys per attempt doubles request count for nothing.
4. **Run the path-normalization matrix once** on the one route you actually need (e.g. `account/list`). Cheap, and it either finds a middleware/router mismatch or rules out the class.
5. **If any object bucket is anonymously writable, test JWKS/JKU injection before assuming HS256.** Upload your own JWKS to a bucket path the target may trust, then forge RS256 tokens with `jku`, embedded `jwk`, and bare `kid` headers against several payload shapes (`user_id`, `sub`, `uid` as string and int). One 200 on `/api/info` ends the hunt; all-403 closes the class in minutes.
6. **In parallel, hand an XSS payload to the admin's browser** through member-writable fields that land in admin review queues (showcase/rich-text content, feedback, KYC links). Pair an international collector with a CN-reachable one: webhook.site may be unreachable from Chinese networks, dnslog.cn resolves everywhere and needs no CORS/HTTPS. Plant, verify raw storage, then wait.

## Pitfalls

- **Empty/null captcha is not a bypass.** `captcha:""`/`captcha_key:null` returns "captcha field required"; a value with no key returns "captcha wrong". Test the null/empty/omitted combinations once, record the messages, and stop probing them.
- **Captcha OCR needs multi-threshold voting.** Single-engine OCR on a 5-char 240×80 PNG fails intermittently; threshold the grayscale at 40/60/80, OCR each, dedupe, and try each answer against one key. Treat non-alnum chars as noise.
- **Never read a generic 403 as "no such route".** Case variants returning 403 while everything else returns 404 means the router matched and the auth middleware fired — the route exists and you are only missing the token.
- **Arbitrary-URL fields are not SSRF until you see a callback.** KYC/avatar/cover fields that accept any URL usually just store the string; if no request hits your listener, the server never fetches it. Pivot to browser-side vectors instead of building an SSRF chain on an unverified assumption.
- **Verify stored XSS by reading the record back through the member-facing endpoint.** If the API returns your `<img onerror=...>` byte-for-byte, storage is raw; that still only proves a plausible sink. React/Vite panels escape text nodes and attributes — aim at rich-text content rendered via `dangerouslySetInnerHTML` and at `href` sinks (`javascript:` URI) rather than nicknames or plain names.
- **Anonymous-writable bucket ≠ token forgery.** Overwriting a JWKS or host-metadata object only matters if the target actually verifies through `jku`/`x5u`. Forge a token and test before building anything on top.
- **Dimension-filtering a media bucket for "screenshots" catches portrait photos.** A `height > width` heuristic pulls in avatars and handheld-ID shots; OCR yield collapses. Sample 200, measure the text-bearing hit rate, and only then commit hours to bulk OCR.
- **A create-endpoint field ladder is an oracle, not a wall.** Send `{}`, read the first missing field, add it, repeat. Enum fields reject wrong values with a distinct message ("value invalid") after the required-field stage — bracket the enum with a handful of values instead of guessing field names.

## References

- `references/admin-gate-matrices.md` — path-normalization table, login response ladder, create-endpoint field probing, XSS payload set and collector setup.

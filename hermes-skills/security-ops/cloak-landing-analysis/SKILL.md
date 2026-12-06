---
name: cloak-landing-analysis
aliases: ["落地页按UA跳不同内容", "这页面在藏统计代码", "换手机UA看它变脸", "落地页给审核看另一套"]
description: Use when a landing page cloaks by UA or hides its tracker.
---

# Cloak landing page analysis

## Trigger
- A page with a fake government / charity / education theme, a "loading N%" bar, and one "click to enter" button.
- A short link (`.中国`, random TLD, or an object-store URL) 301s into `/<5-char>/<5-char>/<5-char>/<timestamp>?mini=<base64>`.
- The same URL renders differently by User-Agent (WeChat / Douyin / Weibo / QQ vs a plain browser).
- A footer with a plausible ICP number next to an obviously fake 公安备案 (`11000000000001`-style).

## Fetch the source first
- Fetch with a plain desktop UA and save the raw body BEFORE opening it in a browser. The browser executes the cloak and you lose the loader.
- Object-store-hosted pages are readable even when the bucket listing is 403. Keep the exact object path; `?mini=` / `?ck=` style params are payload, not noise.

## Deobfuscate the loader
- Inline `_0x`-style JS is a plaintext string array (`function _0x4fef(){const a=[...]; ...}`) plus an index decoder (`_0x175e`, usually `index - 0x15a`). Read the array literal directly, or run the whole script in Node with stubs for `document`/`window`/`navigator`/timers and call the decoder across the index range.
- Function names are often split-string concatenated (`'sendFe'+'tch'`). Grep the array constants, not the apparent words.
- Extract these five pieces:
  - visitor beacon: `fetch('<tracker>/api.php/bus/visit/<suffix>', {body: FormData(url=location.href)})` — suffix is the environment (`wx`/`douyin`/`weibo`/`qq`/`other`).
  - crawler filter: `checkRobot()` — UA blacklist (`mpcrawler`, `wechatcrawler`, `wx-spider`, `tencentbot`, `qqspider`, `tencentsec`, ...). A match serves the decoy.
  - environment branch: `getEnvironment()` returns `wechat|douyin|weibo|qq|other`; `other` is what a plain browser gets.
  - param rotation: a list such as `ck/to/gif/pop/kfc/nws/ken/ques` — one param name per ad channel; `getParams()` returns the first non-empty.
  - real URL builder: usually `https://<host>/<random7>/<path>/<epoch>.html`, where the `?payload=` value is base64 of `<host>/<path>[/<tail>]`.
- **Decode the page's own param before running anything**: `base64.b64decode(params['ken'])` (also `mini`/`ck`/`ques`) prints `<host>/<path>` directly — padding is optional, the value is standard base64. Only fall back to evaluating the loader when the param is empty or not base64.
- A payload host on a TLD that resolves nowhere (random two-letter, `.hs`, `.ju`, `.fq`) is a kill switch or an in-app-only short link. Record it; do not chase it. Before writing it off, try the resolver the App itself uses: the loader/APK often embeds `https://<random>.cloudfront.net/dns-query`. If those DoH hosts also fail on a known-good name (000/NXDOMAIN), the fleet's private resolver is gone — the new brand is unreachable from the outside and the correct finding is "migrated, resolver dead", not "new target found".

## Pivot on the tracker
- WHOIS the tracker domain. Cloak vendors register with real names / QQ emails far more often than the scam brand domains do; that registrant is a person to carry forward. Check same-NS and same-registrar siblings for the rest of the fleet.
- Probe the tracker root: `/api.php` often answers a JSON envelope. Enumerate modules with one request each — `user/login`, `bus/visit`, `common/init`, `common/captcha`.
- Account enumeration works by differential text (`账户不正确` vs `密码不正确`) with `account` + `password`, but one wrong password can lock the account for a day. Make ONE guess per account, never a list, and stop on the first "try again" message. A captcha endpoint means the login is captcha-gated too.
- Then stop pivoting here: the tracker panel is traffic control, not the user database. Its value is the domain/campaign inventory and the operator identity.

## Rules
- Do not evaluate the page in a real browser before reading its source.
- The page copy and "official" claims are decoys. The ICP number can be a rented real filing — worth an owner lookup; the 公安备案 next to it is usually fake.
- Always test at least one in-app UA (WeChat) and one plain UA: the real URL/params only render for the app the campaign targets.

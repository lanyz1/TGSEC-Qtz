---
name: hotupdate-artifact-recon
aliases: ["wgt包解出来看什么", "热更新包里挖接口", "App热更包怎么拆", "包里藏的后端地址"]
description: "Use when mining a mobile hot-update bundle (.wgt)."
---

# Hot-update artifact recon (mobile build bundles)

Hybrid apps ship their frontend twice: the installed APK/IPA and a downloadable hot-update bundle. The bundle is often newer than the store build, sits unauthenticated on the same CDN/bucket, and hardcodes the API base, feature flags, new domains — sometimes an entirely different (newer) backend. Check for it before declaring the frontend surface exhausted.

## 脚本清单

本卡的可执行件在 `scripts/`，直接调，不用自己拼：

- `scripts/wgt_mine.py`（2839B）— python3 wgt_mine.py <path-or-url> [--diff old_app-service.js] Prints manifest version, largest JS md5/size, AP
  `python3 scripts/wgt_mine.py` ｜ 参数 --diff

占位符 `<host>` / `<token>` 按现场替换；带 `-h` 的先跑一遍看全参。

## When to use

- Target is a uni-app / DCloud / H5-shell app, or any app with a remote JS bundle
- You have the APK but the backend looks WAF-hardened and you need another angle
- You found a CDN/CloudFront/S3/OSS host serving the APK

## Procedure

1. **Locate the current bundle.** Read the platform config endpoint (`get_setting`-style) for `hot_file`, `android_url`, `app_hot_update`, `invite_url` — these point at the build actually in use, which may differ from the APK you downloaded. Also resolve the APK host: `dig +short <apk-host> CNAME` → CloudFront/S3/OSS.
2. **Enumerate known keys on the distribution.** Directory listing is normally denied, but a known key returns 200. Fuzz sibling object names: `*.wgt`, `app.wgt`, `app220.wgt`, versioned `<name><code>.wgt`, `*.apk`, `backup.zip`, `www.zip`, `db.sql`. A 200 with a real `Content-Length` is a hit even when `/` is 403. Script: `scripts/wgt_mine.py`.
3. **Unpack and read the manifest.** `.wgt` is a ZIP. `unzip -o app.wgt -d wgt/`; read `manifest.json` (`version.name`/`version.code`) to see whether the bundle is older or newer than the APK.
4. **Extract the API base and all domains.** Grep `API_BASE_URL`, `baseUrl`, `baseURL`, `apiBase`, and every `https?://` literal. A build frequently carries a **new origin (raw IP + nonstandard port)** that the old build never had.
5. **Diff endpoint sets.** `grep -oE '/api/[A-Za-z0-9_/.-]+' app-service.js | sort -u` for both builds, then `comm -23 new old` / `comm -13`. New page groups can mean new unauthenticated endpoints on the live origin.
6. **Test the new origin.** Probe the exact host:port from the bundle, from both direct and in-country egress. If it answers, treat it as a fresh instance: re-run the auth / IDOR / SQLi matrix — new deployments usually have no accumulated WAF rules and often share the same database.
7. **Monitor if firewalled.** A 5-minute TCP probe that auto-pulls the config on open turns a dead end into an alert.

## Reporting findings

- New origin unreachable ≠ worthless: report it as the operator's migration target and keep a monitor. It may open later, and when it does it is the softest instance.
- Say plainly which is verified (bundle downloaded, API base extracted) vs assumed (same DB).

## Pitfalls

- A bundle can be a *migration* build pointing at an unreachable new origin. Grep `API_BASE_URL` first; don't discard a bundle because its domains NXDOMAIN.
- The CDN's current `hot_file` bundle may contain a byte-identical `app-service.js` to the APK (same size/md5, same endpoint count). Compare before auditing: a 44MB wgt often just carries more static assets, not new code.
- Chinese-PHP backends often prefix JSON with a UTF-8 BOM. `requests.json()` raises `Unexpected UTF-8 BOM`; use `json.loads(r.content.decode('utf-8-sig'))` everywhere.
- A mainland raw-IP origin may return an ISP "域名未备案 / 域名未过白" firewall page on 80 while the real service listens on a high port and only allows domestic mobile egress. Probe the exact port from the bundle, not 80/443; HTTP proxies and foreign SOCKS5 both die at the firewall.
- A mirror host showing a hosting default page ("站点创建成功") is a download relay, not the backend — don't spend time on its 888 panel (usually IP-ACL 403).
- Hot-update bundles are code, not config: if the new origin is unreachable, the bundle still gives domains, modules and new page names — mine those before giving up.

## References

- `references/uniapp-wgt.md` — uni-app wgt file layout, config keys, grep/diff commands, reachability rules
- `scripts/wgt_mine.py` — download/unpack a wgt, print manifest, API bases, domains, endpoints, optional diff

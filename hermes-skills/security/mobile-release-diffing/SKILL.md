---
name: mobile-release-diffing
aliases: ["出新包了看多了哪些接口", "两个版本apk对比一下", "升级包和旧包差在哪"]
description: Use when an app ships a new build; diff for new APIs.
tags: [ships]
---

# Mobile release diffing

An app that updates weekly is a free intel feed: every release advertises what the backend is
about to expose. Diff the JS bundle of two builds and you get tomorrow's attack surface today.

## 脚本清单

本卡的可执行件在 `scripts/`，直接调，不用自己拼：

- `scripts/diff_endpoints.py`（1112B）— diff_endpoints.py old_app-service.js new_app-service.js
  `python3 scripts/diff_endpoints.py` ｜ 位置参数，见上面用法

占位符 `<host>` / `<token>` 按现场替换；带 `-h` 的先跑一遍看全参。

## When this pays

- You hold an older APK/wgt from a previous round, and `get_setting` / `checkVersionUniapp`
  advertises a newer version.
- The server answers `controller not exists` for a controller named in the new client but absent
  from the old one — that is the signal a newer build exists upstream of your copy.

In one engagement the server had a `Lottery` controller the older APK never referenced; after
pulling the advertised 3.5.0 build, the bundle revealed 7 new lottery endpoints plus a whole
`forest` mini-game (energy balls, watering, milestone cash rewards) that no amount of API fuzzing
on the old build would ever have found.

## Steps (uni-app builds)

1. Download both builds. The new URL is usually in `app_download_url`, often disguised as `.db`
   with `responseContentDisposition=...filename=x.apk`. Always `file` the download and check the
   size — a 60-90MB "db" is an APK.
2. `unzip -o app.apk "assets/*"`, then locate `assets/apps/*/www/app-service.js` (uni-app bundle).
3. Extract endpoints: `re.findall(r'["\'](/api/[A-Za-z0-9_/]+)["\']', js)`.
4. Set-diff old vs new: new-only endpoints are untested surface. Script: `scripts/diff_endpoints.py`.
5. Also diff domain literals, key/secret constants, feature flags, `app_version`/`app_build` gates,
   and any crypto key string — new domains are often the weakest new assets.

## Hot-update packages (.wgt)

`checkVersionUniapp` returns `hot_update_url` pointing at a `.wgt`. Normally a zip, but it can be
wrapped: `file` may say "Zip archive" while `unzip` fails with "End-of-central-directory signature
not found". Check the first bytes and do not assume the URL is dead — a 200 with the right size is
still intel, and the host is a candidate for poisoning if it ever becomes writable (test it through
CN egress if the CDN geo-blocks you).

## Pitfalls

- Assuming the server version matches your APK. New controllers stay invisible until you diff.
- Diffing only endpoints. New domains in the bundle (H5, CDN, hot-update, admin) are frequently the
  weakest hosts — run a vhost/Host-header matrix on them.
- Forgetting an app may ship both a `.wgt` hot update and a full APK; diff both.
- Trusting the APK filename/extension; always verify magic bytes and size.

## Support file

- `scripts/diff_endpoints.py` — set-diff `/api/` endpoints and domain literals between two bundles.

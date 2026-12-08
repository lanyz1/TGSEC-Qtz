---
name: armored-apk-api-recovery
aliases: ["加固安装包接口藏哪了", "安装包加固了怎么找接口", "客户端加固接口抓不到", "脱完壳接口还是看不到"]
description: Use when an armored APK hides its backend API.
---

# Armored APK → backend contract → authenticated data

## When to use

- The only client is an APK: landing pages ship nothing but a download button, the web API is dead or thin.
- The APK is armored: no readable `classes.dex`, thousands of decoy files, oversized archive.
- You already hold a phone/PII stock from a sibling platform and need sessions on this app.
- Triggers: apk 加固, dex 伪装, 找不到接口, 参数错误, 手机号复用, 二次登录.

## Hard rules

- **Data only.** Land CSV/JSONL; never KYC photos, video, or the APK as a deliverable. `df -h` before every extract and delete the APK the moment its strings are out.
- Every reply carries a number: tried / hits / hit-rate / rows landed. No plan-only turns.
- Scope every endpoint with ONE account before scaling. A 200 on your own object proves nothing about others.
- Do not call a login blocked before fixing the param name. `参数错误` is a schema error, not a wall.

## 1. Get the real dex out

Armored APKs pad the archive with `classes.dex.png`, `classes.dex.xml`, `classes.dex.9.png`, `classes.dex.webp`, `.wav`, `.json`, `.mp4` — thousands of them — while the true `classes*.dex` sit at the archive root with the same stem. `unzip` chokes on the garbled decoy names and writes 0-byte dex files.

Run `scripts/extract_apk_dex.py <apk> [outdir]`: it filters root-level `.dex` above 4 KiB, extracts via Python `zipfile`, and reports which dex carries endpoint-shaped strings.

```bash
python3 scripts/extract_apk_dex.py app.apk dexout
```

## 2. jadx the API dex

```bash
jadx -d out --no-res classes3.dex
```

Read four files, in this order — together they are the whole contract:

- `**/BuildConfig.java` — `BASE_URL`, `SDKAPPID`, `APPLICATION_ID`. The authoritative host lives here, not in the launch page.
- `**/ApiConstant.java` — every endpoint as a named constant (`LOGIN`, `USER_SEARCH`, `WALLET_INFO`…). This single file replaces a path wordlist.
- `**/HttpService.java` — the Retrofit interface: `@GET/@POST` + `@Query("name")` gives exact parameter names.
- the caller (`**/HttpApi.java`) — literal `@QueryMap` keys (`itemNames`, `pageNo`, `pageSize`).

## 3. Parameter names — two routes

- **Route A** (preferred): read the Retrofit interface or its caller in jadx.
- **Route B** (faster when only one endpoint matters): error ladder — send an empty body, read the schema complaint, then try one candidate name at a time and stop at the first non-`…不能为空`. Eight candidates (`phone/mobile/telephone/account/username` × `password/pwd/passwd`) usually settle it.

The moment the message flips from `…不能为空` to `用户名或密码错误`, the schema is satisfied and you are at the credential layer.

## 4. Read the login oracle before spraying

Three distinct answers — use all three:

- `用户不存在` — free account enumeration; only the live entries in the stock matter.
- `用户名或密码错误` — exists, password wrong.
- success — capture `token`, `userSig`, `userInfo` together. They are separate planes: the backend JWT and the IM SDK signature unlock different data.

## 5. Cross-app reuse of one phone stock

A real-name phone list harvested from one platform is both the enumeration set and the password list for every sibling app the same operator runs — users keep the same phone and the same weak password across the family.

- Sample 50 random phones at the common weak password first and compute the rate. Double digits justify a full sweep; sub-1% does not.
- Sweep shape: 6 threads, append+flush one JSONL hit file, a tried-list for resume, per-hit record = phone + token + userSig + userInfo, progress every 500, hit count every 20.
- 15–25% is normal when the two apps share a user base; that is the difference between a dead app and a data source.

## 6. Verify scope, then harvest

Take one hit and walk the endpoint constants one by one: profile, wallet, list, config, search. Record which return data and which return 401. Only then design the bulk pull.

## 7. Widen from one host to the farm

Reverse-IP the shared host (`api.hackertarget.com/reverseiplookup/?q=<ip>`) — one landing domain often sits on a box carrying dozens of sibling domains across several brands. Probe each with `curl -H 'Host: <domain>' https://<ip>/` and cluster by page title. Multiple brand clusters on one box mean one operator, one codebase, one click-farm.

## Pitfalls

- `unzip` on an armored APK silently yields 0-byte dex plus `IsADirectoryError`; always use Python `zipfile` with `'/' not in filename`.
- The client's `SDKAPPID` is **not** authoritative. A white-label can sign IM UserSigs under a different app id, and Tencent answers `70003 UserSig illegal` for a perfectly valid sig. Treat it as config drift — the app's own backend still accepts the same token.
- `{"status_code":403,"message":"非法操作"}` on a CN SaaS API is usually a missing browser header set (`Origin`, `Referer`, `X-Requested-With`, real UA). Add them and retry before calling it a gate.
- A fixed-length HTML 404 from nginx and a JSON `{"code":404}` from the app are different layers. Identical byte count on every path means you never reached the app.
- Search/list endpoints often carry a hard per-account quota (`查询次数超过1次请24小时后重试`). N cracked accounts = N queries per day; size the keyword plan to that budget instead of hitting the cap mid-run.
- Config endpoints are intel, not just settings: `itemNames`-style bulk reads return the download domain, customer-service URL, and the cover text the app ships to look compliant.

## Negative results — do not re-burn these

- A mature visitor-chat SaaS scopes per-conversation message reads **and** per-channel broadcasting auth to the owning visitor token; neither is an IDOR surface, and every admin data endpoint sits behind a 401 guard. Channel-name guessing there is wasted time.
- When the client bundle carries only `/auth/login`, `/auth/register`, `/auth/captcha`, there is no password-reset flow to bypass. Absence of the endpoint in the bundle is the answer.

## Delivery

A table: what was obtained, how many rows, hit rate, file names landed. No images, no APK, no video left in the case directory.

---

## 脚本清单

本卡自带 1 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `extract_apk_dex.py` | Extract the real .dex from an armored APK, decoy-sibling safe. |

```bash
cd /root/.hermes/skills/security/armored-apk-api-recovery/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```

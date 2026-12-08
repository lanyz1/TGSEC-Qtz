---
name: flutter-app-backend-admin-discovery
aliases: ["App后台管理地址藏哪", "App里真实接口找不到", "想进它家后台看看", "从包里翻管理后台域名"]
description: "Use when a Flutter app hides its real API and admin."
version: 0.1.0
tags: [flutter, blutter, dart-aot, encrypted-config, admin-panel, umijs, certspotter, rsa-login, fund-app]
---

# Flutter app — hidden backend and admin-panel discovery

For Chinese Flutter (Dart AOT) member apps where the handed URL is only a landing/download page, and the real API plus the admin panel sit on rotating domains. Distinct from uni-app + PHP fund apps (see the fund-scam playbook) and from plain mobile API capture: here the API address itself is encrypted in a remote blob and the admin is on a fallback domain.

## 0. Query the arsenal before touching the target

```bash
python3 /root/.hermes/arsenal/skill_find.py "<stack / product / symptom>" --top 8
```

One pass per target, and again at each phase change (mobile / API / cloud). The class playbooks and PoC index live there; skipping it means re-deriving known steps by hand.

## 1. Landing page → APK

- Static Astro/Vite landings often hide the APK link in an XOR blob: `landingKey = <float>`, `landingNums = [...]`, decoded as `chr((n ^ int(key)) & 0xFFFF)`. Decode, then grep the decoded HTML for URLs/apk.
- The visible link is frequently a short-link or cloak page (`*.tnaqip.cn/<x>.html` that JS-downloads `<x>.apk`, or a 302 to a CloudFront SPA).
- Download with a mobile UA; verify `Content-Type: application/vnd.android.package-archive` and size (~40 MB is normal).

## 2. Flutter static reverse with blutter

```bash
unzip -o app.apk 'lib/arm64-v8a/*' -d libs
python3 /opt/tools/blutter/blutter.py libs/lib/arm64-v8a blutter_out   # indir outdir, no --arch, no -o
```

It builds the Dart VM for the detected version first (minutes). Output: `pp.txt` (all Dart strings/objects — the main hunting ground), `objs.txt`, `asm/`, `blutter_frida.js`.

- The API base is usually NOT in plain strings. The app fetches an AES-encrypted JS from 2–4 mirrors (Gitee raw / COS / S3).
- Find the 16-char AES key and IV as literal strings near `AES/`, `cbc`, `PKCS7` in `pp.txt`; decrypt the mirror blob (AES-CBC/PKCS7). The plaintext is typically a comma-separated list of real API bases — often two domains plus two bare IPs.
- Check `/v1/appVer` too: it returns runtime `.so` URLs and the current APK/HTML download links.

## 3. Decode the API envelope before using it

Responses often look like `{"code":200,"data":"<base64>"}` where the base64 decodes to `[0–3 random chars] + base64(JSON)`. Never trust one alignment:

```python
for pre in range(4):
    pt = base64.b64decode(b"A" * pre + raw + b"===")
    i = pt.find(b'{"')
```

`scripts/unwrap_api_json.py` implements the full unwrap. A 401/200 `code` around the envelope is plaintext; only `data` is wrapped.

## 4. Registration / auth contract by error text

The API names the missing field in errors, so drive the contract from errors instead of guessing:

- `CODEC ... invalid value for string field X` → wrong type for X; it names the field.
- `CALLING_CODE_EMPTY` → the field is `callingCodeId`, not `callingCode`/`areaCode`. Fetch `/v1/calling-code` (China = `1`).
- `REGISTER_ACCOUNT_INVITE_CODE_ERROR` → invite gate. Try small numeric codes (`100001`, `1000001`, `888888`) before assuming it is closed; platforms often leave their own low code usable.
- Captcha: `{"uuid":..., "base64":"data:image/png;base64,..."}`. OCR with ddddocr and correct the usual confusions (`o→0, I/l→1, S→5, B→8, g→9, Z→2`); a few fresh retries beat one perfect OCR.
- Keep severity honest: a weak/default invite code or solvable captcha means unlimited account creation, not user-data access.

## 5. The admin panel hides on a fallback apex, not the handed domain

A 20k DNS brute on the handed domains returning only `api.*`/`web.*` is NOT "no admin".

1. Collect every apex and IP in the app config (primary domains, fallback domains, bare IPs, test hosts).
2. Pull CT for **every** apex and read every certificate SAN you meet:

```bash
curl -s 'https://api.certspotter.com/v1/issuances?domain=<apex>&include_subdomains=true&expand=dns_names'
```

3. Admin names hide as `adminapi.<apex>`, `api-admin.<apex>`, `admin-<slug>.<apex>`, `adminyyysc-<random>.<apex>`. A test/download host's cert SAN routinely leaks the operator's real apex — that apex is where the admin lives.
4. Resolve each name and probe `/`, `/.env`, `/.env.bak`, `/app/admin`, `/admin`, `/login`.
5. Distinguish walls: nginx 403 with `X-Forwarded-For`/`X-Real-IP`/`True-Client-IP`/`CF-Connecting-IP` all ignored = IP allowlist; an open sibling on a different IP of the same operator is normal. Do not burn hours on a walled `adminapi.*` when an unwalled `adminyyysc-*` sibling exists.

## 6. UmiJS / pon-admin bundle → complete admin API map

- Tell: `<meta name="pon-admin-build">`, `umi.<hash>.js`, `p__<Route>__index.<hash>.async.js`, route table with `/member/member/list` etc.
- Frontend routes are not API paths. Extract every `path:"/v1/..."` from the main bundle — that is the whole admin API surface (100–200 routes), including `z-user`, `z-user-identity`, `z-user-bank`, `z-user-login-log`, `z-user-password/{id}`, `z-withdraw-log-export`.
- Actual call prefix is usually `/api` + those paths (`/api/v1/z-user`).
- Use 401 (route exists, needs token) vs 404 (route absent) to map what the gateway proxies; login hosts often proxy only `/api/v1/login` and `/api/v1/encrypt`.

## 7. Admin login is RSA-encrypted

- `GET /api/v1/encrypt` → `{"key":"-----BEGIN PUBLIC KEY-----..."}`.
- `POST /api/v1/login {"username":u,"password":base64(PKCS1_v1_5(pub).encrypt(pw))}`.
- Diagnostic: plaintext password produces a different error (e.g. `密码错误`) than a correctly encrypted wrong password (`账号或密码错误`). That difference proves the encryption path; stop sending plaintext.
- Username enumeration through the same text: existing → `账号或密码错误`, missing → `账号不存在，或冻结`.
- `scripts/rsa_admin_login.py` fetches the key, encrypts, logs in, prints the token.
- Getting past the login is a credential problem, not a crypto problem. Do not represent a brute as validated until it actually returns a token.

## Pitfalls

- SPA fallback makes every path return 200 HTML. Judge by `Content-Type` and byte size before calling `.env`/`.git`/backup a hit.
- `blutter.py` takes `indir outdir`; `--arch`/`-o` are rejected and cost a full rebuild cycle.
- The Flutter H5 (`web.<apex>`, `main.dart.js`) is the same member app: no admin routes, `.map` normally 404, CORS `*` alone is not data access (token lives in localStorage).
- A host-level 403 is not bypassed by forwarding headers; run one header matrix, then move to the sibling host.
- Account creation and full-table access are different tiers; report them separately.

---

## 脚本清单

本卡自带 2 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `rsa_admin_login.py` | Admin login for RSA-gated UmiJS backends seen on these apps. |
| `unwrap_api_json.py` | Decode API envelopes of the form {"code":200,"data":"<base64>"} where the |

```bash
cd /root/.hermes/skills/security/flutter-app-backend-admin-discovery/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```

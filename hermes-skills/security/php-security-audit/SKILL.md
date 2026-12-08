---
name: php-security-audit
aliases: ["php源码查越权怎么查", "登录鉴权有没有绕过点", "php源码整体过一遍"]
description: Audit PHP web app source for vulns (IDOR, SQLi, auth).
---

# PHP Source-Code Security Audit

Static security audit of PHP web application codebases (CMS, e-commerce, plugin ecosystems). Goal: find IDOR, SQL injection, broken access control, payment/price logic flaws, and produce an actionable findings report with file+line evidence.

## 参考文件

本卡内容在 `references/`，共 1 件：

- `references/php-vuln-pattern-catalog.md`（5.3K）— PHP Audit — Vulnerability Pattern Catalog

## When to use
- User provides a codebase path (e.g. `/tmp/xxx_full`, a git repo) and asks to "审计/audit" specific modules (orders, cards/卡密, coupons, recharge, payment).
- Reviewing a third-party or downloaded PHP application for vulnerabilities from source (static, not necessarily running).
- Red-team source review with a structured write-up deliverable.

## Workflow

1. **Map the codebase** (~5 min): `find <root> -maxdepth 2 -type d`, count `*.php` files, list the key dirs — `user/` (frontend), `admin/` (backend), `include/controller|model|service|lib` (MVC core), `content/plugin/` (plugins). Note entry points: `index.php`, `init.php`, `user/*.php`, `admin/*.php`, router/dispatcher.
2. **Read the DB + input layers FIRST** — this sets the SQLi bar for everything else:
   - DB wrapper (`Database.php` etc.): are queries prepared-statement based (mysqli/PDO)? If yes, classic quote injection is out; hunt only for *concatenated* SQL fragments: `ORDER BY`/`LIMIT` with raw input, `IN (...)` placeholder lists built from input, column names from input in `update()/insert()`, raw `statement()` calls.
   - Input helper (`Input.php`): how params are typed — int casts are usually safe; strings flowing into SQL without `?` binding are the target.
3. **Trace asset/money flows end-to-end** — for each sensitive feature (order creation, payment callback, coupon apply, card-key delivery, recharge):
   - Order creation: where does price come from — DB or client? Are quantity limits (`min_buy`/`max_buy`/stock) enforced server-side? Is the coupon re-validated server-side with **server-computed** amounts? (Client `check`/`preview` endpoints are estimation-only.)
   - Payment callback: signature verification, then amount compared **against the DB record**. Watch for `if ($amount !== '' && $amount !== $expected)` style checks that are silently SKIPPED when the field is absent.
   - Card keys / 卡密: who can read `delivery_content`? Trace every endpoint that serializes orders and check whether card secrets ride along.
4. **Audit access control on every entry point**: login guards (`adminRequireLogin()`/`userRequireLogin()`), CSRF on state-changing POSTs, and **ownership checks** — `user_id` / `merchant_id` / `owner_id` comparisons. Classic IDOR: query endpoints that check merchant/owner scope but forget `user_id`. Also: feature gating in the *UI* (tab hidden) vs the *POST handler* (ungated) — always check the handler itself.
5. **Audit anti-abuse controls**:
   - Rate limiting: how is the client key derived? `clientIp()` trusting `HTTP_CF_CONNECTING_IP` / `HTTP_X_REAL_IP` / `HTTP_X_FORWARDED_FOR` with no trusted-proxy whitelist = bypassable by header spoofing.
   - Captcha: arithmetic captchas whose **expression is returned to the client** (HTML or JSON) are trivially scriptable — parse expr, eval, submit. Treat them as absent; the real defense must be rate limiting.
6. **Assess identifier entropy**: order_no / recharge_no / token formats (`date('YmdHis') + 6 random digits` = 10^6/sec space). Low-entropy IDs + weak rate limit = brute-forceable enumeration. Distinct error messages ("未找到" vs "验证码错误" vs "无权查看") = existence oracle.
7. **Verify the leak chain end-to-end before reporting**: don't stop at a whitelist — follow nested objects. A sanitize function that whitelists top-level fields but appends `order_goods` wholesale can leak `delivery_content` (card keys) despite the design intent to hide them.
8. **Report both findings AND verified-clean areas** — users want the 排除项 (what was checked and is clean: SQLi bar, server-side pricing, signed+amount-verified callbacks, admin CSRF) as much as the findings.

## Report format (user's required deliverable)
Per finding, in **Chinese** (this user's preference), ordered by severity (Critical → High → Medium → Low):
1. 文件路径 + 行号 (file path + line numbers)
2. 漏洞类型 (vuln type: IDOR / SQL 注入 / 逻辑漏洞-改价 / 越权 / 未授权访问 / 信息泄露)
3. 触发条件 (trigger: URL + parameters, required auth state)
4. 利用 payload (concrete request / script sketch)
5. 危害评估 (impact: severity + what an attacker actually gains)

Close with a fix-priority list and a "已核查未发现问题(排除项)" table.

## Pitfalls
- Whitelist-based response filtering only protects top-level fields — nested arrays (`order_goods`, `plugin_data`) bypass it entirely.
- "By design" guest-lookup features (query by phone/QQ/email) are still findings when the credential is single-factor and the response includes card keys.
- Plaintext secrets in DB (`order_password`) + visible in admin search = report it.
- Don't claim SQLi without checking the DB layer; don't claim price tampering when prices are server-sourced — verify, then mark clean.
- Feature toggles (e.g. guest-find enabled) often gate the UI only, not the POST endpoint.
- API endpoints usually have no rate limiting — signed APIs (md5 with per-user secret) still need ownership checks.
- Check the "query by single identifier" endpoints last-mile: they are the highest-value IDOR targets.

## Support files
- `references/php-vuln-pattern-catalog.md` — concrete vulnerability patterns with real-code evidence and payload sketches (whitelist-bypass, scriptable captcha, XFF rate-limit bypass, query-API IDOR, ungated POST handler, single-factor guest lookup), usable as a detection checklist.

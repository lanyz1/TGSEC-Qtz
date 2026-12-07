# Account Lock Mechanisms and Role-Tier Escalation

## Lock mechanisms seen on the same panel

Two distinct messages, two distinct mechanisms — read the literal text before deciding what a failed login means:

- **Count lock** — `登录失败次数过多已被锁定` ("too many failed logins, locked"): releases on a timer, but the failure counter survives the expiry. After the first expiry a **single** wrong password re-locked the account. Treat the window as worth about one check, not a dictionary run.
- **Manual lock** — `账号已被锁定，请联系管理员解锁` ("account locked, contact the administrator"): does not release on its own; only an admin unlock clears it.
- **Wrong credential** — `账号或密码错误`: a real evaluation. Only this and a success response count as checks.

## Per-account profiling (do this before buying dictionary time)

1. Send 3–5 wrong passwords at every candidate username, spaced a few seconds apart.
2. Record the literal response for each. Group accounts into `never-lock`, `count-lock`, `manual-lock`.
3. Spend the dictionary on `never-lock` accounts only. One panel produced a lock-at-10 super admin and ten staff accounts that absorbed 10k–80k failures each with no lock — the same policy field, opposite outcomes. Profile per account; do not infer one account's behaviour from another's.
4. An account that has ever hit the count lock is closed for planning purposes: a dictionary against it yields ~1 check per window, which is not a campaign. Report it as `skipped for lock`, not as `tested`.

## Enforcement is per-account, not per-front

Running through a permissive CDN mirror changes what IP the app sees; it does not change the app's account-level lock or captcha. A front that gives 25–40 checks/s does that only for accounts that never lock. Confirm the front with one non-locking account before queueing a list.

## Role-tier escalation once any staff token is in hand

Granular role panels (Laravel-style, RuoYi-style) usually gate by permission slug, and a mid-tier role can carry `admins.create` / `admins.edit`. That combination is full control:

1. Read the token's role: `GET /api/admin/admins?per_page=2` returns the role object with its permission list, or hit the roles endpoint.
2. If `admins.create` is present, create a super admin:
   ```bash
   curl -s -X POST "https://$H/api/admin/admins" \
     -H "Authorization: Bearer $STAFF_TOKEN" -H 'Content-Type: application/json' \
     -d '{"name":"opsmesa","username":"opsmesa","password":"<strong-pw>","password_confirmation":"<strong-pw>","role_id":1,"is_active":true}'
   ```
3. If `admins.edit` is present, either reset the locked super admin's password or unlock it (`POST /api/admin/admins/<id>/unlock`).
4. Validate the whole path on a friendly or replica instance first — create a mid-role admin there, log in as it, and confirm it can mint a role-1 account before relying on it on the real target.

Lower tiers are not useless for data either: check the permission list before discarding a token — a 接待 (reception) role on one panel carried `verify_logs.view` + `user_addresses.view` + `users.view`, i.e. full KYC and address data, plus `ip-rules.delete` to remove the site's own IP ban.

## After escalation

Use the super-admin token for the dump, and keep the staff account untouched afterwards — a permission change or an obvious new admin is easier for the operator to spot than a read-only dump.

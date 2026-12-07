# FastAdmin GA oracle (single request, no lock)

Observed validation order on a custom `admin/controller/Index.php`:
GA code → username → password → `__token__` → captcha.

Request:
```
POST /master.php/index/login
X-Forwarded-For: <allowlist-value>
X-Requested-With: XMLHttpRequest

username=<candidate>&password=x&code=<6-digit>
```

Interpretation:
- GA error (`谷歌口令错误`) → wrong code; the check never reached the password.
- Password-length error (`密码长度不符合要求`) → the GA code is valid; the 1-character password failed length validation before `Auth::login`, so no `loginfailure` write and no lock.

A valid code is a TOTP valid for its 30s window (± clock drift); spend it immediately on the real username+password+captcha attempt. The GA secret is usually hardcoded in the custom `Index.php`. An exact-match username (e.g. lowercase `root`) may be GA-exempt.

# Management-plane probes

## Spring Boot Actuator / Nacos registry

```
for p in /actuator /actuator/health /actuator/env /actuator/heapdump \
         /actuator/beans /actuator/mappings /actuator/configprops /actuator/loggers; do
  curl -sk -m 10 -o /tmp/a -w "$p %{http_code} %{size_download}\n" "https://HOST$p"
done
```

- ~15-byte health = details off; hundreds of bytes with `discoveryComposite` = registry leak.
- `components.discoveryClient.details.services[]` lists every registered microservice → pick the one that owns user/fund data.
- Even with detailed health, `env`/`heapdump`/`beans`/`mappings` are commonly 404 — test, do not assume.

## RabbitMQ management

- Title `RabbitMQ Management` (Cowboy server). Usually 443 or 15672; 5671 (amqps) often open while 5672 is SG-filtered.
- `curl -sk -u guest:guest https://IP/api/whoami` → `401 {"error":"not_authorized"}` means guest is restricted to loopback.
- Try one short vendor-brand credential list (brand name + admin/123456 variants), then stop — do not spray a management API.

## dnsx subdomain recipe

```
python3 - <<'EOF' > cands.txt
w = [x.strip() for x in open(wordlist) if x.strip()]
for d in domains:
    for s in w:
        print(f"{s}.{d}")
EOF
dnsx -l cands.txt -a -resp -silent
```

- `dnsx -l ... -w ...` fails with `list(l) flag can not be used with ... wordlist(w)` — always pre-generate the candidates.
- Wildcard check: `dig +short randomlabel.domain` — if it answers, drop that domain or subtract the wildcard IP.

## Agent / console JS extraction

```
grep -oE 'VITE_[A-Z_]+:"[^"]*"' agent.js
grep -oE 'function [A-Za-z0-9_$]+\([^)]*\)\{[^}]*post\("[^"]+"' agent.js
```

- The env object yields `VITE_BASE_API`, `VITE_APP_ENV`, `VITE_AWS_BASE_URL` (upload bucket/CDN).
- The login wrapper shows fields the form appends (`agentFlag:1`); the caller shows the real payload (`userName`, `password`, `captchaOutput`, `genTime`, `lotNumber`, `passToken` for Geetest v4).

## WHOIS portfolio check

```
for d in d1 d2 d3; do whois $d | grep -iE 'Registrant Organization|Registrant State|Creation Date'; done
```

Privacy redaction is per-domain — check every TLD in the portfolio for the one that skipped it.

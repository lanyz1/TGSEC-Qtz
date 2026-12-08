---
name: geo-allowlist-egress
aliases: ["目标只让国内IP进", "换个国家的出口再试", "只有本地IP能打通", "境外IP全被挡了"]
description: "Use when a target is reachable only from one country."
version: 1.0.0
tags: [pentest, egress, proxy, geo, waf, residential, china]
---

# Geo-Allowlist Egress

When your host, Tor, and every cloud VPS get the **same small 403 page** while the target is plainly serving real users, the edge is matching **country or ASN**, not reputation. No amount of datacenter rotation passes it; a residential exit in the right country passes on the first request. The failure this skill prevents is filing a geo-allowlisted edge as "target closed" after burning hours on Tor.

## Always-on rules

1. **Split geo from dead before hunting anything.** The same tiny 403 body from three unrelated countries, plus one co-located service that answers normally, means geo. `000` on every node from every country means the host is down or firewalled globally — no proxy will help.
2. **`baidu 200` is not proof of a domestic exit.** Confirm with `curl -x http://<p> http://myip.ipip.net/` — it returns the exit IP plus province and ISP. A proxy answering baidu can still egress from HK/Vietnam/IDC; only the province/ISP line counts.
3. **Validate each proxy as a pair, never a single column.** `baidu=200` proves the exit works; the *target's* status proves the edge accepts it. Only `baidu=200 target=2xx/3xx` enters the pool. `baidu=200 target=000` means the target's WAF already burned that exit — an exit that answers baidu but not the target is **burned, not broken**, and must never be recorded as "target down".
4. **Aggressive payloads burn exits within a handful of requests.** XSS/SQLi probes in particular get a residential IP blacklisted while `baidu` still returns 200. Re-run the pair check before each batch and rotate; do not reuse a burned exit and do not conclude the target is closed from one.
5. **A URL-rule 403 behind the edge is exit-independent.** Once the geo layer is passed, `admin.php` / `install.php` / `master.php` returning 403 stays 403 for every exit, every Host header, and every vhost. Stop rotating for that and attack the rule itself.
6. **A SOCKS exit that ACKs every CONNECT is a tarpit, not a scanner.** Free exits frequently accept the CONNECT for any port and then close, so a connect scan through them reports every port open — control-connect to `12345` and `65000`; if those are "open" too, nothing on that exit is evidence. Count a port only when it returns real protocol bytes: FTP `220----------`, MySQL handshake (`J\x00\x00\x00\x0a8.0`), SSH `SSH-2.0-`. A silent "open" is a dropped connection.
7. **Split "dead everywhere" with a third-party renderer, not with more exits.** Fetch the same URL through a hosted fetcher on unrelated egress (`https://r.jina.ai/http://<host><path>`); it also fails ⇒ the upstream is down globally and no proxy helps; it renders ⇒ only your country/ASN is blocked. The renderer executes JS, so a raw HTML shell still comes back as the rendered login/SPA text.
8. **Follow the origin's HTTP→HTTPS redirect with the domain, not the IP.** A domestic exit often gets `301 https://<domain>/` from `http://<ip>/`. Re-request through the same proxy with the hostname (SOCKS `socks5h://` resolves at the exit), keep `-k` for mismatched certs; SNI must equal the vhost or the edge answers `tlsv1 alert internal error`.

## Procedure

1. **Harvest** a free country-scoped list — 30–40 candidates per call and no apikey needed:
   ```bash
   curl -s 'https://api.proxyscrape.com/v2/?request=displayproxies&protocol=http&timeout=10000&country=CN&ssl=all&anonymity=all'
   ```
   Swap `country=` for the target's allowlisted country. Re-harvest when the pool thins; these lists rotate within minutes, so harvest → validate → hit in one pass.
2. **Validate** with `scripts/cn_proxy_pool.sh <target-url>`. It prints `CLEAN <ip:port>` for exits that pass both columns and sends `EDGE-REJECT` (403 from the edge) and `BURNED` (000 from the target) to stderr.
3. **Hit** the real surface through a `CLEAN` exit: `curl -x http://<ip:port> -H '<full browser header block>' '<target>'`. Use the browser header set, not bare curl — the budget on a residential IP is a function of the header fingerprint, not just the IP.
4. **Reach the origin too.** Once a domestic exit is in hand, test the origin IP/port directly (`http://<origin-ip>:<port>/...`) as well as the CDN hostname. A CDN usually proxies only 80/443, so a non-standard backend port on the same box is reachable from a domestic exit even when the hostname still 403s — and a 301 from a CDN path to `host:9990/...` is a free disclosure of that real backend port.
5. **Rotate on burn, not on schedule.** When a `CLEAN` exit degrades to `BURNED`, take the next one. Keep a blacklist so a burned exit is never retried.

## Pitfalls

- **HTTP-only proxies cannot CONNECT.** `curl -x http://p https://target/` failing with a tunnel error while `curl -x http://p http://target/` works means the proxy has no CONNECT, not that the target is down. Prefer exits that answer the **HTTPS** form for an HTTPS target.
- **Proxy lists go stale in minutes.** A list scraped an hour ago is mostly dead. Always harvest immediately before validating.
- **Same-city residential beats everything.** An exit whose `myip.ipip.net` province matches the target's hosting region is the strongest signal — many edges allowlist by province/ASN, not just country.
- **The edge and the WAF are two layers.** Country allowlist is the outer one; the application WAF (rate rules, URL blacklist, XSS/SQLi signatures) is inside and persists after the geo bypass. Fix the outer layer first, then re-test the inner one from a clean exit before recording any negative.

## Scripts

- `scripts/cn_proxy_pool.sh <target-url> [timeout]` — harvest a free `country=CN` list and print only exits that pass both the baidu control and the target.

---

## 脚本清单

本卡自带 1 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `cn_proxy_pool.sh` | Harvest free CN residential proxies and keep only exits the target's edge accepts. |

```bash
cd /root/.hermes/skills/geo-allowlist-egress/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```

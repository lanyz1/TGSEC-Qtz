---
name: cdn-edge-origin-triage
aliases: ["这IP是不是CDN节点", "怎么判断是不是源站", "拿到的是边缘IP还是源站", "回源IP怎么确认"]
description: Use when an IP may be a CDN edge, not the origin.
---

# CDN Edge vs Origin Triage

## When this applies
- A scan of a target's IPs returns branded error pages (503/404) or `Server: Xcdn` / `cloudflare`.
- The app answers at `Host: <ip>:<port>` but you need to know whether that host is the origin.
- Subdomain names like `db.`, `ssh.`, `origin.`, `direct.` all resolve to the same few IPs.
- You are about to spend hours on a /24 scan or a DNS wordlist to find the origin.

## Procedure

1. **Dump response headers from the candidate IP with the app Host.**
   ```bash
   curl -k -sS -D- -H 'Host: <app-host>' 'https://<ip>:<port>/' -o /dev/null
   ```
   - `Server: cloudflare` / `cf-ray` / `cf-cache-status` → Cloudflare edge.
   - `Server: <cdn-product>` / `Via` / `X-Cache` / `X-Served-By` → product CDN edge.
   - Bare nginx/openresty/apache plus the app's JSON/BOM/HTML → candidate origin.
   A `Host: <ip>:<port>` request that reaches the app only satisfies the edge's vhost check. It does not prove origin; CN white-label stacks commonly chain CF → Xcdn → origin, with the admin SPA and MySQL on the origin's localhost.

2. **Check the TLS certificate.** A cert for the CDN vendor proves the IP is the CDN, not the target.
   ```bash
   timeout 8 openssl s_client -connect <ip>:443 -servername <host> </dev/null 2>/dev/null \
     | openssl x509 -noout -subject -issuer
   ```

3. **Test for wildcard DNS before any subdomain brute.**
   ```bash
   dig +short "$(openssl rand -hex 6).<zone>"
   ```
   If a random label resolves (usually to the same CDN IPs), the zone is wildcarded: every `db`/`ssh`/`origin`/`direct` name resolves to the CDN and brute output is noise. Skip the custom-name brute.

3.5 **Check every DNS record type before brute.** `dig AAAA <zone>`, `dig MX`, `dig TXT`, `dig NS`. A CDN may be IPv4-only; an origin AAAA or the MX host can be the one unproxied address. If the NS is a small self-hosted provider, try `dig AXFR <zone> @ns1` — an open transfer dumps the full zone including the origin; `Transfer failed` means closed.

4. **Use passive sources for a real origin A record: crt.sh, RapidDNS, ViewDNS IP history.** Filter out the CDN ranges you observed. Any A record outside them is a candidate origin. Historical records from before CDN onboarding are the highest-value hit.

5. **Map the chain instead of fighting one layer.** CF → CDN A → CDN B is common. Each hop hides the next; the origin only appears in pre-CDN history or in the CDN provider's panel/config.

6. **Discriminate a global WAF/path rule from a per-IP block.** Replay the same denied request from several egresses (CN and US proxies). Identical status/size/body everywhere → path or WAF rule (global); stop rotating proxies. Different responses → IP/geo block; rotation helps.

7. **Stop rule.** If every DNS name is wildcarded to CDN edges and the app exposes no SSRF/RCE, the origin is not externally reachable. Report the boundary and pivot to app-layer data or require an origin credential. More wordlists and more /24 scans will not change it.

## Pitfalls
- **Do not treat a 503 branded page as "port closed".** CDN edges answer unknown Hosts with 200/503/404 and a large vendor error page; the port is open and the edge is the responder.
- **A `Host: IP:PORT` gateway bypass is not an origin bypass.** Verify with `Server`/`cf-ray`/cert every time.
- **Benchmark a proxy pool before a large brute.** Round-robin over a mixed list stalls on dead or slow proxies; a 50k-request scan can sit at zero progress for minutes. Keep only sub-2s responders and use ~16 workers.
- **500 proxies returning the same 403 with a 0-byte body is a WAF rule, not geo.** Stop rotating.
- **Wildcard zones make a 20k-wordlist brute worthless.** Check the wildcard first, then use passive sources.
- **Empty AAAA/MX/TXT + wildcard + closed AXFR is a hard DNS boundary.** Do not run another wordlist; the origin lives only in the CDN panel or pre-CDN history.
- **Path-deny bypasses (`%2F`, `%2e`, `//`, `./`, `;.css`) are usually a global nginx rule, not IP-based.** If the deny body is byte-identical from every egress, proxy rotation will not help.

## References
- `references/probe-recipes.md` — copy-paste commands for header triage, wildcard checks, passive sources, cert checks, block replay, proxy benchmarking.
- `scripts/proxy_benchmark.py` — benchmark a proxy list against one URL and print the fastest working proxies.

---

## 脚本清单

本卡自带 1 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `proxy_benchmark.py` | Benchmark a proxy list against one URL and print the fastest working proxies. |

```bash
cd /root/.hermes/skills/security/cdn-edge-origin-triage/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```

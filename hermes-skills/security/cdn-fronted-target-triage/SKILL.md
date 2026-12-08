---
name: cdn-fronted-target-triage
aliases: ["站点全403是不是挂了", "目标打不开先判断真假", "CDN挡着看不出死没死", "403是WAF还是真下线"]
description: Use when a CDN-fronted target looks down or 403s.
---

# CDN-Fronted Target Triage

Order of operations when a target "dies" or hard-blocks an admin path. Each step tells you which layer is in play. Skipping ahead wastes hours on a dead box or on a gate that is not the one blocking you.

## 1. Liveness — dead box vs banned egress

Never judge "target down" from your own vantage point. Probe from multiple global nodes with the check-host API:

```bash
curl -s "https://check-host.net/check-http?host=http%3A%2F%2F1.2.3.4%3A9990%2F" -H "Accept: application/json"
# -> {"request_id":"...","nodes":{...}}
sleep 15
curl -s "https://check-host.net/check-result/<request_id>" -H "Accept: application/json"
```

Read it like this:

- `Connection timed out` on **every** node, including hk1/jp1/sg1 => box offline or null-routed. Stop attacking. Arm a 5-minute recovery watcher and a one-shot credential race that fires on the first 200; do not burn a single-shot login on a dead host.
- 200/301/302 from clean nodes, 403/timeout from your own IP => your egress is banned, not the target. Rotate egress.
- The default node sample skews EU/ME. Force nodes next to the target:
  `&node=hk1.node.check-host.net&node=jp1.node.check-host.net&node=sg1.node.check-host.net`
  Node catalogue: `https://check-host.net/nodes/hosts`
- The 5th field of each node result is the **resolved IP for that region** — free GeoDNS edge discovery. A domain resolving to different IPs per region (e.g. 207.x US/EU, 118.x HK, 45.x SG) is a multi-edge CDN. Test each edge with `curl -sk --resolve host:443:<edge>`; IP bans are often global across edges even when TLS/SNI differs per edge.

Ready-made probe: `scripts/checkhost_probe.py <host:port> [...]` — prints per-node status plus the GeoDNS IP table.

## 2. Localize the blocking layer

Fingerprint every block page once, by byte size and body shape. After that the size alone names the gate:

| Gate | Typical response |
|---|---|
| Edge / CDN WAF JS challenge | large (~25–30KB) HTML with a JS challenge |
| Origin nginx ACL or deny rule | tiny (~150–600B) plain `<center><h1>403 Forbidden</h1></center>` |
| Framework (ThinkPHP) 403/404 | same small template, but a debug trace is appended when `app_debug` is on |
| CDN unknown-domain | redirect to `/unkonwdomain404/notfound` or equivalent |

A path that flips from a small 403 to a multi-KB framework page means you just crossed from nginx into the app. Record the transition; it is the proof that a header or host trick worked.

## 3. Real-IP header matrix (origin nginx ACL)

When the origin nginx allow-lists admin paths by client IP and the CDN overwrites `X-Forwarded-For`, probe which header nginx trusts as `real_ip_header`. Send **one header per request from a clean egress** and compare block-page size:

`True-Client-IP`, `X-Real-IP`, `X-Client-IP`, `CF-Connecting-IP`, `X-Originating-IP`, `X-Remote-IP`, `X-Remote-Addr`, `X-Forwarded`, `Forwarded: for=`, `X-Forwarded-For`.

In practice exactly one moves you past the ACL — CDNs commonly sanitize only XFF. Candidate values: the box's own public IP, private ranges, CDN edge IPs, and any peer host IP seen earlier in the engagement. Matrix and result-reading: `references/layering-playbook.md`.

## 4. Framework gates after the ACL falls

- **ThinkPHP 5 / FastAdmin `deny_module_list`**: `index.php?s=/admin/...` returns 404 while compat-mode params skip the check — `/index.php?m=admin&c=index&a=login` loads the admin module (302/200 instead of 404). Treat that 302 as "module reached".
- **Admin entry files**: `admin.php` / `master.php` returning 403 rather than 404 proves the file exists and is denied at nginx, not missing.
- **App-level domain/license lock** (`application/extra/appxtc.php` style): the app checks the request host against a hardcoded licensed domain. `X-Forwarded-Host` only helps when TP5 `proxy_server_ip` is configured; otherwise the raw HTTP_HOST decides, and spoofing it through a Host-validating CDN is closed. If the license still names the previous box's IP, the admin stays 403 on the new domain even after the nginx ACL is passed — plan for that and pivot to origin IP discovery instead of grinding payloads.
- **`app_debug=true`**: the trace leaks install path (`/www/wwwroot/<site>/`), the loaded-file list, and config names/sizes. Mine it before probing blind.

## 5. Parking vs dead vs migrated

- GoDaddy parking: `window.LANDER_SYSTEM="PW"` plus assets from `img1.wsimg.com`. Apex parked while `api.*` subdomains still resolve to the old CDN means the operator is retiring front domains, not shutting down — WHOIS still shows years of registration left. Parking is not death and is not migration.
- After any suspicious downtime, re-pull the app's own config endpoint (`/api/index/get_setting` and equivalents). Fields such as `line_list`, `ip_white`, `ip_black`, hot-update and invite URLs regularly expose fresh domains and direct hosts that never touch the WAF. New API domains found this way are worth a DNS resolve + edge test before anything else.

## 6. DNS sinkhole — the domain is switched off at the CDN

A CDN-fronted target can be dead before a single packet leaves the CDN: the CNAME target answers `127.0.0.1` worldwide. That is the domain binding being removed/disabled at the CDN — not a block aimed at your egress, and not the origin being down. Kill each false hypothesis in this order:

```bash
dig +short @8.8.8.8 host.target.com A                          # cname.qiniudns.com. + 127.0.0.1
dig +short @ns3.dnsv5.com cname.qiniudns.com A                 # authoritative NS, no cache
dig +short @168.95.1.1 host.target.com A                       # a resolver in a different region
curl -s "https://dns.google/resolve?name=host.target.com&type=A"                                  # DoH, non-CN
escape_me=1 curl -s "https://dns.alidns.com/resolve?name=host.target.com&type=A&edns_client_subnet=1.2.4.8/24"  # CN ECS
```

- Every resolver **plus** DoH **plus** CN ECS returns `127.0.0.1` => the record is a sinkhole. A geo/防封 split would answer differently per ECS subnet and per resolver country; identical answers everywhere rule that out.
- `*.qiniudns.com` CNAME -> `127.0.0.1` = Qiniu CDN domain unbound or disabled. A zone on julydns/onclouddns (CN 防封 DNS) just CNAMEs into the CDN, so **query the CNAME target's authoritative NS** — stopping at the first recursive answer leaves you unable to tell "operator's DNS policy" from "CDN says this domain does not exist".
- Historical edge test: `curl -sk --resolve host:443:<edge-ip> -m 60 -I https://host/`. TLS handshake completes and serves the target's real certificate, yet HTTP/1.1, HTTP/2 and HEAD all hang to 60s with 0 bytes — while a different `Host` on the same edge IP returns 403 in half a second. Edge alive, that domain's origin dead. This is the discriminator between "origin down" and "edge blocks my IP".
- Read the certificate before writing the target off: an edge still serving the domain's cert was configured for it, and `notBefore` dates the last real deploy. `crt.sh` can return `[]` while the cert exists — cross-check `https://api.certspotter.com/v1/issuances?domain=target.com&include_subdomains=true&expand=dns_names`.

Cheap pivots before you report the target dead:

- `whois` the sibling TLDs of the same label (`target.cn` beside `target.com`). A wildcard `*.target.cn -> <ip>` is normal CN parking, but the registrant name and QQ mail in a `.cn` record are a real lead when the `.com` is privacy-protected.
- `curl -s "https://api.hackertarget.com/hostsearch/?q=target.com"` is keyless and still returns historical A records after OTX / bufferover / threatminer / urlscan come back empty.
- Arm a recovery watcher (cron `*/5` running a `dig +short` against 8.8.8.8, logging only changes). Platform domains that rotate for anti-block come back on a new A record; the watcher converts waiting into a trigger.

## Reporting during multi-hour probes

This user pushes with `？` and expects motion. Send a short numeric progress line after every few tool batches — what was tried, the byte sizes/statuses that changed, what the next single probe is. Save the full write-up for a real milestone; a long report mid-hunt reads as stalling.

## Pitfalls

- A CDN-fronted 403 on an admin path has at least three possible gates. Identify the gate by block-page size before touching payloads; the wrong-layer payload looks like a failed bypass and hides the real one.
- `nmap -p-` against a filtered host can stall for minutes on SYN retries. Probe the known service-port set first; run full scans in the background and keep working.
- Threaded bursts from one clean proxy burn that IP within a handful of requests. For rate-limiting WAFs script per-IP-diverse single requests, then re-harvest the proxy pool.
- A single check-host node answering a China IP in ~2ms is a transparent proxy on that node, not a live host. Cross-check 5+ nodes; near-zero latency across borders is the tell.
- Open-proxy lists are mostly non-forwarders: a 200 whose body is the proxy's own device page (`<title>ZXHN H168N`, `<title>DSL Router`, vendor config UIs) proves it never forwarded anything. Validate every proxy against a control URL and inspect the body, not just the status code — and treat a whole CN proxy list that fails the control as stale rather than as "the target is blocked in China".
- A host that answers 80/443 on a shared-hosting /24 is not the target: fingerprint every host with the target's own Host header *and* the target's known block-page size before calling anything an origin.

---

## 脚本清单

本卡自带 1 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `checkhost_probe.py` | Multi-node liveness + GeoDNS edge discovery via check-host.net. |

```bash
cd /root/.hermes/skills/security/cdn-fronted-target-triage/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```

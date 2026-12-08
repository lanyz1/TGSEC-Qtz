---
name: cloud-subnet-sibling-recon
aliases: ["同网段其他机器也扫扫", "云上同子网横向", "旁边那几台一起打", "C段邻居有没有弱的"]
description: Use when target sits in shared cloud subnet. Sweep siblings.
---

# Cloud subnet sibling recon

When the real origin IP is a provider address in a shared subnet, sweep the whole /24 for sibling hosts before grinding the tenant API. Management planes (RabbitMQ mgmt, Actuator/Nacos, agent panels, ELBs) found on siblings are often worth more than another tenant SPA, and a white-label tenant usually hides its vendor platform this way.

## When to use
- You have the real origin IP (behind CDN/WAF) and it is an EC2/VPS/tencent address that likely belongs to an account hosting more than one tenant.
- The target looks like a white-label tenant: TLS cert CN `client-<num>`, vendor-branded API domains, an agent/代理 panel on a sibling IP, or an app built by the same vendor as another target.
- The tenant API is fully scoped or locked (every endpoint ties to your own userId): the vendor/shared layer is where the same data may be readable.

## Procedure

1. **Anchor the origin.** Resolve CDN → origin. The origin's /24 is usually the vendor's whole account, not one tenant.
2. **Sweep the /24 first, titles second.** nmap a compact port set (`80,443,8080,8443,8888,3000,8000,9000`), then fetch status/size/server/title from every live host with `scripts/subnet_titles.py <base>` — one pass, no per-host manual curl.
3. **Triage management planes before web apps.** Titles/servers that read `RabbitMQ Management`, `Actuator`, `Nacos`, `Consul`, `Grafana`, `Kibana`, ELB error pages, IIS health pages: probe the endpoints in `references/management-plane-probes.md`. A management plane on a sibling outranks one more tenant SPA.
4. **Read actuator health by SIZE, not by status.** `{"status":"UP"}` (~15 bytes) = details off. A several-hundred-byte body containing `discoveryComposite` means `show-details: always` and leaks the service registry (Nacos service names) → a microservice map naming the service that holds the data you want (`*-user-app`, `*-fund-app`, `*-backend-app`).
5. **Enumerate subdomains, then discard wildcards.** Build `sub.domain` lines in Python and pipe to `dnsx -l cands.txt -a -resp -silent`; resolve a random label first and drop any domain whose answers match the wildcard IP, or you will count thousands of fake hits.
6. **Extract vendor API bases from sibling frontends.** Grep agent/console JS for `VITE_BASE_API`, `VITE_APP_ENV`, `VITE_AWS_BASE_URL`, axios `baseURL`. A sibling panel built for `uat` often points at an ELB that is security-group filtered while the production CloudFront domain for the same API answers.
7. **Check WHOIS across the whole domain portfolio** (.com/.xyz/.art/.cc/.top). Most are privacy-redacted, but one uncleaned registration can leak the operating company and region.
8. **Only then map the vendor platform.** Service-registry names tell you which service you actually need; attack the vendor layer when the tenant layer is saturated.

## Pitfalls

- **Wildcard DNS fakes subdomain hits.** A domain with `*.domain → IP` answers every candidate; resolve a random label and subtract that IP before trusting any result.
- **`dnsx -l` cannot be combined with `-w`.** Generate the candidate file externally; `-resp` prints `host [ip]`, `-resp-only` prints IPs only.
- **Management UI exposure is not compromise.** RabbitMQ `guest` is loopback-only by default (`401 not_authorized` over the network); an open management port is a lead, not a finding.
- **Param errors are not credential failures.** Localized `参数错误`/`Lỗi tham số` (missing captcha/token fields) means the request contract is wrong — fix the contract before spraying passwords. Sending the `lang` header normalizes which error locale comes back and confirms the header is honored.
- **Alias hosts are not new backends.** `cms/crm/erp/beta/help` subdomains on the same edge usually resolve to the same origin and identical data; verify with one authenticated call before counting them as separate surfaces.
- **Shared VPS /24 is not one tenant.** rdns `Host-By.<provider>` plus neighbor certs for unrelated CN/SAN = mixed housing. Do not treat sibling `:3306` / `:8888` / `:5555` as in-scope unless health JSON or SPA headers match the named target. Catch-all Caddy `308 https://<any-Host>/h5/` is someone else's default vhost.
- **ELB DNS resolving ≠ reachable.** Security groups can drop your source while the CloudFront-fronted production domain stays up; test both before reporting anything as down.

## Files
- `scripts/subnet_titles.py` — threaded title/status sweep of a /24.
- `references/management-plane-probes.md` — concrete probes for RabbitMQ mgmt, Spring Actuator/Nacos, ELB and vendor agent-JS extraction.

---

## 脚本清单

本卡自带 1 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `subnet_titles.py` | Threaded title/status sweep of a cloud subnet. |

```bash
cd /root/.hermes/skills/security/cloud-subnet-sibling-recon/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```

---
name: hidden-admin-origin-discovery
aliases: ["只有IP找不到后台", "真实管理面板怎么挖", "后台藏在哪个端口", "裸IP后面的管理页"]
description: Use when a bare-IP target hides its admin panel. 口语：怎么把真实的管理面板挖出来
version: 1.0.0
tags: [recon, admin-panel, cloudflare, vhost, shodan, review-queue, cn-platform]
---

# Hidden admin origin discovery

Trigger: you hold an IP (maybe CDN-fronted), the admin API answers on a bare port, the SPA config says `BASE_URL='/'`, and no domain is known. The panel's production hostname is what makes it usable by the operator, and it is usually recoverable from public data before any password work. This card also gates whether the review-queue XSS fallback is still worth arming.

Run the steps in order; each is cheaper than the next.

## 1. Hostname from the IP (highest yield, no key)

```bash
curl -sS https://internetdb.shodan.io/<IP>
```

- `hostnames` lists every hostname Shodan saw resolving to that IP — including admin hosts never linked from the public site.
- `ports` / `cpes` catch services your own scan missed (nginx, minio, ELB…).
- No signup, no key. Run it before subdomain brute; it frequently returns the admin domain in one request.

## 2. Brand-domain subdomain enumeration

- CT logs: `curl -sS "https://crt.sh/?q=%25.<domain>&output=json"` → collect `name_value`.
- Wildcard check first: `dig +short zzqrandom123.<domain>` must be empty. A wildcard record makes brute results meaningless.
- Brute: dnspython against 1.1.1.1/8.8.8.8, ~80 threads, wordlist `/opt/wordlists/SecLists/Discovery/DNS/bitquark-subdomains-top100000.txt` (100k words ≈ 10–20 min).
- Record the A record of each hit: hosts resolving to a *different* IP are a separate estate, not this target.

## 3. Origin vhost matrix — the CDN bypass

When the panel hostname is behind Cloudflare, the origin usually still answers direct with `Host: <panel-host>`:

```bash
curl -sk https://<origin-ip>/ -H 'Host: <panel-host>'
```

Also probe the default vhost (no Host / random Host): a misconfigured nginx often serves the panel to any Host. Build the full matrix with `scripts/vhost_matrix.py <origin-ip> host1 host2 ...` and read status + body size + title per host.

## 4. Read the matrix

- Many random hosts returning the same small panel HTML (`<title>后台管理</title>`, identical byte count) = the default vhost is the panel. Direct origin access, no WAF.
- A named vhost that **times out** from a non-CF IP while the default vhost answers = nginx `allow` for Cloudflare ranges only. The operator believes the panel is CF-gated; the default vhost leaks it.
- Classify each vhost by body, not status: `api.<domain>` → member API JSON; `file.<domain>` → MinIO/S3 (`AccessDenied` XML, `Region` header); panel host → SPA + `/api` proxy.
- Confirm the proxy per host: `POST /api/captcha` must return the captcha JSON envelope, and a data route (`POST /api/account/list`) must return the **auth envelope** (401/403 JSON), not the SPA HTML. Same envelope on the bare API port and on the vhost = same backend.

## 5. Handoff: can a review-queue XSS still land?

The hostname alone gives no data. When the panel stays gated (random 64-hex bearer, no JWT to forge, password not dictionary-shaped), the admin-review XSS is the remaining read path — but only if the operator still works the queues. Gate it **before** investing (full matrix and phase reading in `references/review-queue-gating.md`):

- Probe each withdrawal coin with a 1-unit withdraw. 「提现维护中」/「资金统筹期」/「股权回购申请阶段」 = that queue is closed; a frozen platform stops reviewing withdrawal proofs.
- `deposit2/create {}` → 「无可用支付方式」 = no deposit channel, no deposit review traffic.
- Test status mass-assignment only on a **throwaway** record. A value that is accepted but terminal (not public, not editable back) burns the pending trap you needed.
- Point payloads at a CN-reachable collector (self-hosted `sslip.io` + Let's Encrypt, not a foreign webhook). The admin browser is in CN; a silently unreachable collector reads as "admin never opened the page".

## Pitfalls

- Every path returning 403 on a host = nginx default deny (vhost not matched). Not a WAF, not a missing app — try more Host values before concluding anything.
- SPA catch-all returns 200 + index.html for every path. Classify hosts by body size/title, never by status code alone.
- Shodan `hostnames` are historical but almost always still valid; `dig` each before probing.
- A `/24` sweep showing neighbors with open 3306/888 is not target scope. Merge a neighbor only if it shares a cert SAN or a brand domain you already own in the case.
- Once the origin answers directly with the panel host, stop working CDN/WAF bypass — that line is done.

## Support files

- `scripts/vhost_matrix.py` — status/size/title matrix over a host list against one origin IP.
- `references/review-queue-gating.md` — queue-viability decision table + CN fund-platform phase signals.

---

## 脚本清单

本卡自带 1 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `vhost_matrix.py` | Vhost matrix against one origin IP. |

```bash
cd /root/.hermes/skills/security-ops/hidden-admin-origin-discovery/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```

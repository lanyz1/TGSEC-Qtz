# Edge vs Origin Probe Recipes

## 1. Header triage

```bash
curl -k -sS -D- -H 'Host: <app-host>' 'https://<ip>:<port>/' -o /dev/null \
  | grep -iE 'server|via|x-cache|x-served-by|cf-ray|cf-cache-status|x-request-id'
```

Interpretation:

| Signal | Meaning |
|---|---|
| `Server: cloudflare`, `cf-ray`, `cf-cache-status` | Cloudflare edge |
| `Server: Xcdn` (or another CDN product), `Via`, `X-Cache`, `X-Served-By` | product CDN edge |
| bare nginx/openresty/apache + app JSON/BOM/HTML | candidate origin |

## 2. Wildcard DNS check (run BEFORE any subdomain brute)

```bash
dig +short "$(openssl rand -hex 6).<zone>"
dig +short "$(openssl rand -hex 6).<zone>" @1.1.1.1
```

If a random label resolves, the zone is wildcarded. Every `db`/`ssh`/`origin`/`direct` name resolves to the CDN; custom-name brute results are noise.

## 3. Passive origin sources

```bash
# Certificate transparency
curl -s 'https://crt.sh/?q=%25.<zone>&output=json' \
  | jq -r '.[].name_value' | sort -u

# RapidDNS
curl -s 'https://rapiddns.io/subdomain/<zone>?full=1' \
  | grep -oE '([0-9]{1,3}\.){3}[0-9]{1,3}' | sort -u

# Historical IPs (HTML page; may 403)
# https://viewdns.info/iphistory/?domain=<zone>
```

Filter out the CDN ranges you observe and keep any other A record as a candidate origin. Common Cloudflare ranges: `104.21.`, `172.67.`, `172.64-67.`, `162.159.`, `188.114.`. Record the CDN ranges seen for the target and filter against that list.

## 4. TLS certificate owner

```bash
timeout 8 openssl s_client -connect <ip>:443 -servername <host> </dev/null 2>/dev/null \
  | openssl x509 -noout -subject -issuer
```

A certificate whose subject is the CDN vendor (`CN=www.<cdn>.com`) proves the IP is a CDN edge, not the target's origin.

## 5. Host-routed probe (not an origin proof)

```bash
curl -k -sS --resolve <host>:443:<ip> 'https://<host>/' -o /dev/null -w '%{http_code} %{size_download}\n'
```

A 200 with the app body means the edge accepts the vhost. It does not mean `<ip>` is the origin.

## 6. Global block vs per-IP block replay

```bash
for px in <cn-proxy> <us-proxy>; do
  curl -k -sS -m 8 -x "$px" -o /dev/null \
    -w "%{http_code} %{size_download}\n" 'https://<host>/<denied-path>'
done
```

Identical status/size/body across egresses → path or WAF rule (global); stop rotating proxies. Different → IP/geo block; rotation helps.

## 7. Proxy pool benchmark

```bash
python3 scripts/proxy_benchmark.py proxies.txt 'https://<ip>:<port>/api/ping' 5
```

Keep proxies under ~2s and use ~16 workers for the real scan. Unbenchmarked round-robin over dead or slow entries produces long zero-progress stretches.

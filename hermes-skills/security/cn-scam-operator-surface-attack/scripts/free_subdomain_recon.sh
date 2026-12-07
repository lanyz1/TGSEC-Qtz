#!/usr/bin/env bash
# 无 key 子域测绘：certspotter(CT) + hackertarget(历史DNS)
# 用法: ./free_subdomain_recon.sh <domain> [domain2 ...]
set -u
for d in "$@"; do
  echo "===== $d ====="
  echo "--- certspotter (CT) ---"
  curl -s -m 40 "https://api.certspotter.com/v1/issuances?domain=${d}&include_subdomains=true&expand=dns_names" \
    | python3 -c 'import sys,json
try:
    d=json.load(sys.stdin); n=set()
    [n.update(x.get("dns_names",[])) for x in d]
    print("\n".join(sorted(x for x in n if not x.startswith("*"))))
except Exception as e:
    print("ERR", e)'
  echo "--- hackertarget (historical DNS) ---"
  curl -s -m 30 "https://api.hackertarget.com/hostsearch/?q=${d}" | head -60
  echo
  echo "--- 拿到 IP 先判 CDN：Server 头 / 418 / EdgeOne / 盾CDN ---"
done

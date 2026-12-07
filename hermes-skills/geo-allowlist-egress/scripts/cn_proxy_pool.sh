#!/bin/bash
# Harvest free CN residential proxies and keep only exits the target's edge accepts.
#
# Usage: cn_proxy_pool.sh <target-url> [per-request-timeout-seconds]
#
# Two-column verdict per proxy:
#   baidu=200 target=200|301|302  -> CLEAN   (stdout: usable exit)
#   baidu=200 target=403          -> EDGE-REJECT (stderr: edge refuses this exit's geo/reputation)
#   baidu=200 target=000          -> BURNED  (stderr: target WAF killed this exit; NOT target-down)
# Proxies that fail the baidu control are dead and are dropped silently.
set -u
TARGET="${1:?usage: cn_proxy_pool.sh <target-url> [timeout]}"
TMO="${2:-10}"
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT

curl -s -m 30 \
  'https://api.proxyscrape.com/v2/?request=displayproxies&protocol=http&timeout=10000&country=CN&ssl=all&anonymity=all' \
  | tr -d '\r' \
  | grep -E '^[0-9]{1,3}(\.[0-9]{1,3}){3}:[0-9]+$' \
  | sort -u > "$TMP/raw.txt"

echo "[*] candidates: $(wc -l < "$TMP/raw.txt")" >&2

xargs -P 20 -I{} bash -c '
  P="$1"; T="$2"; M="$3"
  b=$(curl -s -m "$M" -x "http://$P" -o /dev/null -w "%{http_code}" "http://www.baidu.com/" 2>/dev/null)
  [ "$b" = "200" ] || exit 0
  t=$(curl -s -m "$M" -x "http://$P" -o /dev/null -w "%{http_code}" "$T" 2>/dev/null)
  case "$t" in
    200|301|302) echo "CLEAN $P" ;;
    403)         echo "EDGE-REJECT $P" >&2 ;;
    000)         echo "BURNED $P" >&2 ;;
  esac
' _ {} "$TARGET" "$TMO" < "$TMP/raw.txt"

echo "[*] done - CLEAN lines above are ready for: curl -x http://<proxy> '<target>'" >&2

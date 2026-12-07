#!/usr/bin/env bash
# tor_multi_exit_pool.sh — N independent Tor SOCKS listeners, one circuit set each.
#
# Use when a target's per-IP rate limit (e.g. "6 requests then 429") caps enumeration and
# you have no proxy pool. Each listener is a separate exit; rotate workers across ports.
#
# Measured ceiling on a modest box: 10 listeners OK, 50 listeners bind 0/50 and tor is
# OOM-SIGKILLed. Do not scale past ~10 ports — add IsolateSOCKSAuth credentials instead.
#
# usage: tor_multi_exit_pool.sh [n_ports] [first_port] [circuit_dirtiness_s]
#   tor_multi_exit_pool.sh            # 10 ports 9050-9059, ControlPort 9060
#   tor_multi_exit_pool.sh 6 9050 30  # 6 ports, refresh circuits every 30s
set -u

N=${1:-10}
BASE=${2:-9050}
DIRTY=${3:-10}
CTRL=$((BASE + N))
DIR=/tmp/torpool

mkdir -p "$DIR"
CFG="$DIR/torrc"

{
  echo "## generated $(date -u +%FT%TZ) — $N listeners from $BASE"
  for i in $(seq 0 $((N - 1))); do
    echo "SocksPort $((BASE + i))"
  done
  echo "ControlPort $CTRL"
  echo "CookieAuthentication 0"
  echo "MaxCircuitDirtiness $DIRTY"
  echo "DataDirectory $DIR/data"
  echo "Log notice file $DIR/tor.log"
} > "$CFG"

# NOTE: this kills every tor on the box. Only run it on a dedicated operations host.
pkill -x tor 2>/dev/null && sleep 1

tor -f "$CFG" >"$DIR/tor.stdout" 2>&1 &
echo $! > "$DIR/tor.pid"
echo "tor pid $(cat "$DIR/tor.pid") config $CFG"

# wait for all listeners to bind (bootstrapping takes a few seconds)
open=0
for _ in $(seq 1 40); do
  open=0
  for p in $(seq "$BASE" $((BASE + N - 1))); do
    if ss -lntH "sport = :$p" 2>/dev/null | grep -q .; then open=$((open + 1)); fi
  done
  [ "$open" -eq "$N" ] && break
  sleep 1
done
echo "socks ports open: $open/$N"
[ "$open" -eq 0 ] && { echo "FATAL: no listener bound — check $DIR/tor.log"; exit 1; }

# prove each listener is a distinct exit (a shared exit means you bought nothing)
ips=""
for p in $(seq "$BASE" $((BASE + N - 1))); do
  ip=$(curl -s -m 25 --socks5-hostname "127.0.0.1:$p" https://api.ipify.org 2>/dev/null)
  echo "  port $p -> ${ip:-FAIL}"
  ips="$ips ${ip:-FAIL}"
done
distinct=$(printf '%s\n' $ips | sort -u | wc -l)
echo "distinct exits: $distinct / $N"

cat <<EOF

proxy templates for requests:
  {'http': 'socks5h://127.0.0.1:$BASE', 'https': 'socks5h://127.0.0.1:$BASE'}
new circuit now:
  printf 'AUTHENTICATE ""\nSIGNAL NEWNYM\nQUIT\n' | nc 127.0.0.1 $CTRL
rotate automatically: MaxCircuitDirtiness $DIRTY (already set)
stop: kill \$(cat $DIR/tor.pid)
EOF

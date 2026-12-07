#!/bin/bash
# OOB callback watchdog. Cron: no_agent=true, deliver=origin.
# Prints ONLY new marker hits from non-self IPs; empty stdout sends nothing.
LOG=${OOB_LOG:-/tmp/oob_hits.txt}
STATE=${OOB_STATE:-/tmp/oob_state}
# marker paths belonging to your payloads, e.g. '/(a|b|s)([ ?]|$)'
MARKER=${OOB_MARKER:-'/(a|b|s)([ ?]|$)'}
# your own test egress IPs (regex alternation)
SELF=${OOB_SELF:-'127\.0\.0\.1'}

[ -f "$LOG" ] || exit 0
sz=$(stat -c%s "$LOG" 2>/dev/null || echo 0)
last=$(cat "$STATE" 2>/dev/null || echo "")
if [ -z "$last" ]; then echo "$sz" > "$STATE"; exit 0; fi
[ "$sz" -le "$last" ] && exit 0
echo "$sz" > "$STATE"
tail -c +$((last + 1)) "$LOG" \
  | grep -E "path=$MARKER" \
  | grep -vE "ip=($SELF)" || true

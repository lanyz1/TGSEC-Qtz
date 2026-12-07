#!/usr/bin/env python3
"""Poll a webhook.site token; print only when new hits or new referers appear.

Usage:
  WEBHOOK_UUID=<uuid> python3 webhook_watch.py [state_file]

Cron (no_agent, every 10m): empty stdout = no message.
"""
import json, os, ssl, sys, urllib.request

uuid = os.environ.get("WEBHOOK_UUID", "")
state_path = os.environ.get("WEBHOOK_STATE", "/tmp/webhook_watch_state.json")
if len(sys.argv) > 1 and not uuid:
    uuid = sys.argv[1]
if not uuid:
    sys.exit("set WEBHOOK_UUID or pass uuid as argv[1]")

url = f"https://webhook.site/token/{uuid}/requests?sorting=newest"
ctx = ssl.create_default_context()
ctx.check_hostname = False
ctx.verify_mode = ssl.CERT_NONE

try:
    d = json.loads(urllib.request.urlopen(url, context=ctx, timeout=25).read())
except Exception as e:
    print(f"[webhook] fetch failed: {e}")
    raise SystemExit(0)

total = d.get("total", 0)
refs, last = set(), None
for r in d.get("data", []):
    if last is None:
        last = (r.get("created_at"), r.get("ip"), r.get("country"))
    h = r.get("headers", {}) or {}
    ref = h.get("referer") or h.get("Referer") or []
    if isinstance(ref, list):
        ref = ref[0] if ref else ""
    if ref:
        refs.add(ref)

prev = {}
if os.path.exists(state_path):
    try:
        prev = json.load(open(state_path))
    except Exception:
        prev = {}
prev_total = prev.get("total", 0)
new_refs = refs - set(prev.get("refs", []))

if total > prev_total or new_refs:
    msg = f"[webhook] hits {prev_total}->{total} last={last}"
    if new_refs:
        msg += f" | NEW REFERER(S): {sorted(new_refs)}"
    print(msg)

json.dump({"total": total, "refs": sorted(refs)}, open(state_path, "w"))

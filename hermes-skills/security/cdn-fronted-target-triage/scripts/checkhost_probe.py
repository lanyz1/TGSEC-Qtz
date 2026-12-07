#!/usr/bin/env python3
"""Multi-node liveness + GeoDNS edge discovery via check-host.net.

Usage: checkhost_probe.py host:port [host:port ...]

Prints, per target: per-node status/code and the resolved-IP table (GeoDNS edges).
Decides three cases: host globally dead / egress banned / edge-specific block.
"""
import json
import sys
import time
import urllib.parse
import urllib.request

NODES = [
    "hk1.node.check-host.net",
    "jp1.node.check-host.net",
    "sg1.node.check-host.net",
    "us1.node.check-host.net",
    "de1.node.check-host.net",
]
TIMEOUT = 25


def api(url):
    req = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
        return json.loads(r.read().decode())


def probe(target):
    if ":" in target:
        host, port = target.rsplit(":", 1)
        url = "http://%s:%s/" % (host, port)
    else:
        url = "http://%s/" % target
    q = [("host", url), ("max_nodes", "5")] + [("node", n) for n in NODES]
    req_url = "https://check-host.net/check-http?" + urllib.parse.urlencode(q)
    try:
        start = api(req_url)
    except Exception as e:
        print("[%s] request failed: %s" % (target, str(e)[:120]))
        return
    rid = start.get("request_id")
    nodes = list((start.get("nodes") or {}).keys())
    print("\n=== %s  request=%s  nodes=%d" % (target, rid, len(nodes)))
    if not rid:
        print(json.dumps(start)[:400])
        return
    time.sleep(15)
    try:
        res = api("https://check-host.net/check-result/" + rid)
    except Exception as e:
        print("  result fetch failed: %s" % str(e)[:120])
        return
    edges = {}
    for node, entries in res.items():
        for e in entries or []:
            if not isinstance(e, list):
                continue
            ok = e[0]
            status = e[2] if len(e) > 2 else ""
            code = e[3] if len(e) > 3 else None
            ip = e[4] if len(e) > 4 else None
            print("  %-34s ok=%s code=%s ip=%s status=%s" % (node, ok, code, ip, status))
            if ip:
                edges.setdefault(ip, []).append(node)
    if edges:
        print("  -- resolved IPs (GeoDNS) --")
        for ip, who in sorted(edges.items()):
            print("     %-18s <- %s" % (ip, ", ".join(sorted(set(who)))))


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    for t in sys.argv[1:]:
        probe(t)

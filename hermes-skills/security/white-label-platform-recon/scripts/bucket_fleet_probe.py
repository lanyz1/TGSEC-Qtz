#!/usr/bin/env python3
"""Classify a subdomain fleet as: public-list bucket / NoSuchKey static bucket /
private bucket / plain app. Optional key dump for the listable ones.

Usage:
    python3 bucket_fleet_probe.py hosts.txt
    python3 bucket_fleet_probe.py linwutp.ywhbet.cn zjhtmlal.ywhbet.cn
    python3 bucket_fleet_probe.py hosts.txt --keys --limit 5000
"""
import re
import sys
from concurrent.futures import ThreadPoolExecutor

import requests
from requests.packages.urllib3.exceptions import InsecureRequestWarning

requests.packages.urllib3.disable_warnings(InsecureRequestWarning)

MARKERS = [
    ("LIST", re.compile(r"<ListBucketResult")),
    ("NOSUCHKEY", re.compile(r"<Code>\s*NoSuchKey\s*</Code>")),
    ("ACCESSDENIED", re.compile(r"<Code>\s*AccessDenied\s*</Code>")),
    ("NOSUCHBUCKET", re.compile(r"<Code>\s*NoSuchBucket\s*</Code>")),
]
HDR = {"User-Agent": "Mozilla/5.0"}


def probe(host):
    url = host if host.startswith("http") else "https://" + host + "/"
    try:
        r = requests.get(url, timeout=15, verify=False, headers=HDR)
    except Exception as exc:  # noqa: BLE001
        return host, "ERR", str(exc)[:70], 0
    body = r.text[:4000]
    for name, rx in MARKERS:
        if rx.search(body):
            return host, name, r.headers.get("Content-Type", ""), len(r.content)
    return host, "APP", r.headers.get("Content-Type", ""), len(r.content)


def dump_keys(host, limit=2000):
    """Page a public-list bucket with marker/NextMarker, print keys to stdout."""
    base = "https://" + host + "/?max-keys=1000"
    marker, total = "", 0
    while total < limit:
        url = base + ("&marker=" + marker if marker else "")
        try:
            r = requests.get(url, timeout=20, verify=False, headers=HDR)
        except Exception as exc:  # noqa: BLE001
            print("# stop: %s" % exc)
            return total
        keys = re.findall(r"<Key>(.*?)</Key>", r.text, re.S)
        for k in keys:
            print(k)
        total += len(keys)
        truncated = "<IsTruncated>true</IsTruncated>" in r.text
        m = re.search(r"<NextMarker>(.*?)</NextMarker>", r.text, re.S)
        marker = m.group(1) if m else (keys[-1] if keys else "")
        print("# page=%d total=%d truncated=%s" % (len(keys), total, truncated), file=sys.stderr)
        if not truncated or not marker:
            return total
    return total


def main():
    args = sys.argv[1:]
    want_keys = "--keys" in args
    limit = 2000
    if "--limit" in args:
        limit = int(args[args.index("--limit") + 1])
    hosts = []
    skip_next = False
    for i, a in enumerate(args):
        if skip_next:
            skip_next = False
            continue
        if a == "--limit":
            skip_next = True
            continue
        if a.startswith("--"):
            continue
        try:
            hosts += [ln.strip() for ln in open(a) if ln.strip()]
        except OSError:
            hosts.append(a)
    results = []
    with ThreadPoolExecutor(max_workers=8) as ex:
        for row in ex.map(probe, hosts):
            results.append(row)
            print("%-12s %-42s %-26s %d" % (row[1], row[0], row[2][:26], row[3]))
    if want_keys:
        for host, kind, _c, _s in results:
            if kind == "LIST":
                print("# keys %s" % host, file=sys.stderr)
                dump_keys(host, limit)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""ICP canister recon (stdlib only).

usage:
  python3 icp_canister.py info   <canister-id>
  python3 icp_canister.py assets <canister-id>
  python3 icp_canister.py sweep  <canister-id> [radius]

notes:
  - canister principal == crc32(0x01||index_be) || 0x01 || index_be, base32 with '-' every 5 chars + '-cai'
  - HTTP 200 alone is NOT proof of a live canister; filter by dashboard controllers after probing
"""
import sys
import re
import json
import zlib
import base64
import urllib.request
import concurrent.futures as cf

API = "https://ic-api.internetcomputer.org/api/v3/canisters/"
UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36"}


def b32e(b):
    return base64.b32encode(b).decode().lower().rstrip("=")


def b32d(text):
    s = text.replace("-", "").upper()
    s += "=" * ((8 - len(s) % 8) % 8)
    return base64.b32decode(s)


def cid_from_index(i):
    if i < 0:
        raise ValueError("negative index")
    body = b"\x01" + i.to_bytes(max(1, (i.bit_length() + 7) // 8), "big")
    raw = (zlib.crc32(body) & 0xFFFFFFFF).to_bytes(4, "big") + body
    t = b32e(raw)
    return "-".join(t[k:k + 5] for k in range(0, len(t), 5))


def index_from_cid(cid):
    raw = b32d(cid)
    body = raw[4:]
    if not body or body[0] != 1:
        raise ValueError("not a canister principal")
    return int.from_bytes(body[1:], "big")


def fetch(url, timeout=15):
    return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout)


def info(cid):
    return json.load(fetch(API + cid))


def probe(cid):
    try:
        r = fetch("https://%s.icp0.io/" % cid, timeout=12)
        body = r.read(6000)
        m = re.search(rb"<title[^>]*>(.*?)</title>", body, re.S | re.I)
        title = m.group(1).decode("utf-8", "ignore").strip()[:120] if m else ""
        return {"cid": cid, "status": r.status, "bytes": len(body), "title": title}
    except Exception as e:
        return {"cid": cid, "err": str(e)[:100]}


def sweep(cid, radius=200):
    base = index_from_cid(cid)
    meta = info(cid)
    ctrls = set(str(c) for c in (meta.get("controllers") or []))
    print("base_index=%d controllers=%s" % (base, sorted(ctrls)))
    ids = [cid_from_index(i) for i in range(max(0, base - radius), base + radius + 1) if i != base]
    hits = []
    with cf.ThreadPoolExecutor(max_workers=20) as ex:
        for r in ex.map(probe, ids):
            if r.get("status") == 200:
                hits.append(r)
    print("probed=%d http200=%d" % (len(ids), len(hits)))
    for r in hits:
        print("%(cid)s\t%(bytes)s\t%(title)s" % r)
    print("-- verify controllers before calling a hit:")
    for r in hits[:50]:
        try:
            c = [str(x) for x in (info(r["cid"]).get("controllers") or [])]
            print(r["cid"], "controllers=", c, "MATCH" if set(c) == ctrls else "")
        except Exception as e:
            print(r["cid"], "meta_err", str(e)[:60])


def assets(cid):
    for path in ("/asset-manifest.json", "/manifest.json", "/.well-known/ii-alternative-origins"):
        try:
            body = fetch("https://%s.icp0.io%s" % (cid, path)).read().decode("utf-8", "ignore")
            print("== %s (%d bytes)" % (path, len(body)))
            print(body[:3000])
        except Exception as e:
            print("== %s -> %s" % (path, str(e)[:80]))


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print(__doc__)
        sys.exit(1)
    cmd, arg = sys.argv[1], sys.argv[2]
    if cmd == "info":
        print(json.dumps(info(arg), indent=1)[:5000])
    elif cmd == "assets":
        assets(arg)
    elif cmd == "sweep":
        sweep(arg, int(sys.argv[3]) if len(sys.argv) > 3 else 200)
    else:
        print(__doc__)

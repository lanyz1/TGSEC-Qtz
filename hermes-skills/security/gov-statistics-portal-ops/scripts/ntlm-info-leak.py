#!/usr/bin/env python3
"""NTLM info leak (type-2 challenge) from an HTTP Negotiate endpoint.

Typical use: Exchange MRSProxy HTTP.sys endpoint
  /Microsoft.Exchange.MailboxReplicationService.ProxyService
Also works on any IIS/HTTP.sys endpoint that answers 401 + WWW-Authenticate: Negotiate.

Usage:
  python3 ntlm-info-leak.py https://smtp.example.gov.vn
  python3 ntlm-info-leak.py https://host --proxy http://user:pass@1.2.3.4:80

Outputs JSON with NbDomainName / DnsDomainName / NbComputerName / DnsComputerName / DnsTreeName.
No credentials are sent; only an anonymous NTLMSSP NEGOTIATE.
"""
import argparse, base64, json, struct, sys

import requests
import urllib3
urllib3.disable_warnings()

TYPE1 = base64.b64encode(bytes.fromhex(
    "4e544c4d53535000" "01000000" "970820e3" "00000000" "00000000" "00000000"
    "0601b11d" "0000000f"
)).decode()

AV = {1: "NbComputerName", 2: "NbDomainName", 3: "DnsComputerName", 4: "DnsDomainName",
      5: "DnsTreeName", 6: "Flags", 7: "Timestamp"}


def parse_type2(tok: str) -> dict:
    raw = base64.b64decode(tok)
    if raw[:8] != b"NTLMSSP\x00":
        raise ValueError("not an NTLMSSP token")
    tlen = struct.unpack("<H", raw[40:42])[0]
    toff = struct.unpack("<I", raw[44:48])[0]
    ti = raw[toff:toff + tlen]
    out, i = {}, 0
    while i + 4 <= len(ti):
        avid, avlen = struct.unpack("<HH", ti[i:i + 4])
        val = ti[i + 4:i + 4 + avlen]
        i += 4 + avlen
        if avid == 0:
            break
        key = AV.get(avid, f"AV{avid}")
        try:
            out[key] = val.decode("utf-16le")
        except Exception:
            out[key] = val.hex()
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("base", help="https://host (no trailing path)")
    ap.add_argument("--path", default="/Microsoft.Exchange.MailboxReplicationService.ProxyService")
    ap.add_argument("--proxy", default=None, help="http://host:port or http://user:pass@host:port")
    a = ap.parse_args()

    url = a.base.rstrip("/") + a.path
    proxies = {"http": a.proxy, "https": a.proxy} if a.proxy else None
    s = requests.Session()
    s.trust_env = False
    s.verify = False
    s.headers["User-Agent"] = "Mozilla/5.0"

    r0 = s.get(url, timeout=30, proxies=proxies)
    print(f"[no-auth] {r0.status_code} {r0.headers.get('WWW-Authenticate')}")

    r1 = s.get(url, headers={"Authorization": "Negotiate " + TYPE1}, timeout=30, proxies=proxies)
    wa = r1.headers.get("WWW-Authenticate", "")
    print(f"[type1]   {r1.status_code} {wa[:40]}")
    if "Negotiate" not in wa or wa.strip() == "Negotiate":
        print("no type-2 challenge returned (endpoint may not accept anonymous NTLM)")
        sys.exit(1)

    info = parse_type2(wa.split("Negotiate", 1)[1].strip())
    print(json.dumps(info, indent=1, ensure_ascii=False))
    dom = info.get("DnsDomainName") or info.get("NbDomainName")
    host = info.get("DnsComputerName") or info.get("NbComputerName")
    if dom or host:
        print(f"\n[+] AD domain: {dom}   host: {host}")


if __name__ == "__main__":
    main()

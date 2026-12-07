#!/usr/bin/env python3
"""Attribute hosts in a subnet before assuming they belong to the target.

Usage:
  python3 subnet_attribution.py 18.167.60.0/24
  python3 subnet_attribution.py 18.167.60.0/24 --ports 80,443,8080 --workers 24 --out fp.json

For each live host it prints: ip | status | title | server | favicon md5 | cert CN/SAN
Grouped by cert fingerprint at the end, because same cert = same operator.
A shared cloud /24 is a public pool: only hosts whose cert names share the
target's domain family are target assets.
"""
import argparse, hashlib, ipaddress, json, re, socket, ssl, subprocess
import concurrent.futures as cf
import requests

requests.packages.urllib3.disable_warnings()


def cert_info(ip, port=443):
    try:
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        with socket.create_connection((ip, port), timeout=6) as s:
            with ctx.wrap_socket(s, server_hostname=ip) as ss:
                der = ss.getpeercert(binary_form=True)
                pem = ssl.DER_cert_to_PEM_cert(der)
                p = subprocess.run(
                    ["openssl", "x509", "-noout", "-subject", "-ext", "subjectAltName"],
                    input=pem, capture_output=True, text=True, timeout=5)
                txt = re.sub(r"\s+", " ", p.stdout).strip()
                return txt[:200], hashlib.sha256(der).hexdigest()[:16]
    except Exception as e:
        return "ERR:" + type(e).__name__, ""


def probe(ip, ports):
    out = {"ip": ip}
    for port in ports:
        scheme = "https" if port in (443, 8443, 8888) else "http"
        base = f"{scheme}://{ip}" + ("" if port in (80, 443) else f":{port}")
        try:
            r = requests.get(base + "/", verify=False, timeout=8, allow_redirects=False)
            m = re.search(r"<title[^>]*>(.*?)</title>", r.text, re.I | re.S)
            out.update({
                "port": port,
                "status": r.status_code,
                "server": r.headers.get("server", ""),
                "title": (m.group(1).strip()[:70] if m else ""),
                "len": len(r.content),
                "location": r.headers.get("location", "")[:80],
            })
            try:
                fv = requests.get(base + "/favicon.ico", verify=False, timeout=6)
                if fv.status_code == 200 and fv.content:
                    out["favicon"] = hashlib.md5(fv.content).hexdigest()[:12]
            except Exception:
                pass
            break
        except Exception:
            continue
    if 443 in ports:
        c, fp = cert_info(ip, 443)
        out["cert"], out["certfp"] = c, fp
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cidr")
    ap.add_argument("--ports", default="80,443,8080,8443,8888")
    ap.add_argument("--workers", type=int, default=24)
    ap.add_argument("--out", default="subnet_fp.json")
    a = ap.parse_args()
    ports = [int(x) for x in a.ports.split(",") if x.strip()]
    ips = [str(ip) for ip in ipaddress.ip_network(a.cidr, strict=False).hosts()]

    res = []
    with cf.ThreadPoolExecutor(max_workers=a.workers) as ex:
        for r in ex.map(lambda ip: probe(ip, ports), ips):
            if r.get("status") or r.get("cert"):
                res.append(r)
                print(json.dumps(r, ensure_ascii=False), flush=True)
    open(a.out, "w").write(json.dumps(res, ensure_ascii=False, indent=1))

    print("\n--- group by cert fingerprint (same cert = same operator) ---")
    groups = {}
    for r in res:
        groups.setdefault(r.get("certfp") or r.get("ip"), []).append(r["ip"])
    for k, v in sorted(groups.items(), key=lambda kv: -len(kv[1])):
        print(f"{len(v):>3} hosts  {k}  {v[:8]}")


if __name__ == "__main__":
    main()

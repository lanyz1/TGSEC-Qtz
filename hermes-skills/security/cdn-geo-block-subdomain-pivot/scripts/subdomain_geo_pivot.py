#!/usr/bin/env python3
"""CN 站地域墙 → 子域跳板。

枚举子域（certspotter + hackertarget，免费无 key），逐主机从当前 IP 请求，
把返回 567/521/530/403/000 的标为被墙，其余高亮为候选跳板。

用法:
    python3 subdomain_geo_pivot.py example.cn [example2.cn ...]
"""
import sys, json, subprocess, concurrent.futures

CDN_MARK = ("eo.dnse", "initah", "initak", "qiniudns", "share-dns",
            "gfddos", "kunlun", "cdngslb", "wscdns", "dnse")
BLOCKED_PREFIX = ("567", "521", "530", "403", "000", "ERR")


def curl(url, timeout=30):
    try:
        return subprocess.run(["curl", "-s", "-m", str(timeout), url],
                              capture_output=True, text=True, timeout=timeout + 5).stdout
    except Exception:
        return ""


def enum_names(domain):
    names = set()
    raw = curl(f"https://api.certspotter.com/v1/issuances?domain={domain}"
               "&include_subdomains=true&expand=dns_names")
    try:
        for cert in json.loads(raw):
            for n in cert.get("dns_names", []):
                names.add(n.lstrip("*."))
    except Exception:
        pass
    raw = curl(f"https://api.hackertarget.com/hostsearch/?q={domain}")
    for line in raw.splitlines():
        if "," in line:
            names.add(line.split(",")[0].strip())
    return {n for n in names if n and domain in n}


def probe(host):
    try:
        code = subprocess.run(
            ["curl", "-s", "-k", "-m", "12", "-o", "/dev/null",
             "-w", "%{http_code} %{size_download}", f"https://{host}/"],
            capture_output=True, text=True, timeout=18).stdout.strip()
    except Exception:
        code = "ERR"
    cname = subprocess.run(["dig", "+short", host], capture_output=True,
                           text=True).stdout.strip().replace("\n", " | ")
    blocked = code.startswith(BLOCKED_PREFIX)
    cdn = any(m in cname for m in CDN_MARK)
    return host, code or "ERR", cname, blocked, cdn


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    hosts = set()
    for d in sys.argv[1:]:
        names = enum_names(d)
        print(f"[*] {d}: CT/hackertarget 枚举 {len(names)} 个子域")
        hosts |= names
    print(f"[*] 共 {len(hosts)} 个主机，逐个测墙...\n")
    rows = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=10) as ex:
        for r in ex.map(probe, sorted(hosts)):
            rows.append(r)
    print(f"{'状态':6} {'host':42} {'HTTP':16} CNAME")
    for host, code, cname, blocked, cdn in sorted(rows, key=lambda r: (r[3], r[0])):
        flag = "BLOCK" if blocked else "  OK "
        print(f"{flag:6} {host:42} {code:16} {cname[:60]}")
    ok = [r[0] for r in rows if not r[3]]
    print(f"\n[+] 未被墙候选（优先试 /health /v1/captcha）: {len(ok)}")
    for h in ok:
        print("    https://" + h)

#!/usr/bin/env python3
"""harvest_geofence_egress.py — 为地域墙目标建"能过墙"的出口池

用法:
  python3 harvest_geofence_egress.py --target https://t.example --probe /h5/ \
      --candidates cands.txt --out pool.json --country CN

输入 cands.txt: 每行 host:port，可带 http:// / https:// / socks5:// 前缀
输出 pool.json: 能拿到 200 且 body>300B 的出口列表

两阶段:
  1) APNIC 分配表按国家代码过滤候选（纯本地，秒级）—— 别把几万条全打一遍
  2) 只对这些候选打目标固定探针路径（并发 60，8s 超时，不跟随跳转）

注意:
  * 探针路径必须是墙后面真实存在的页面（SPA 入口、/h5/、/api/health），
    否则 404 会被误判成"代理不可用"。
  * 运营商透明代理会回自己的 302/认证页 → 这里只认 200+体量，
    收紧时再加 body 特征串校验（见 SKILL.md 第 3 节）。
  * 池子会退化，几小时后重跑一次，别指望一次囤够。
"""
import argparse
import concurrent.futures as cf
import ipaddress
import json
import sys

import requests

requests.packages.urllib3.disable_warnings()

APNIC = "https://ftp.apnic.net/stats/apnic/delegated-apnic-latest"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")


def country_nets(cc):
    r = requests.get(APNIC, timeout=60)
    r.raise_for_status()
    nets = []
    for line in r.text.splitlines():
        p = line.split("|")
        if len(p) > 5 and p[1] == cc and p[2] == "ipv4":
            start, cnt = p[3], int(p[4])
            prefix = 32 - (cnt.bit_length() - 1)
            try:
                nets.append(ipaddress.ip_network(f"{start}/{prefix}", strict=False))
            except ValueError:
                continue
    return list(ipaddress.collapse_addresses(nets))


def in_nets(ip, nets):
    try:
        a = ipaddress.ip_address(ip)
    except ValueError:
        return False
    return any(a in n for n in nets)


def strip_scheme(p):
    for pre in ("http://", "https://", "socks5://", "socks4://"):
        if p.startswith(pre):
            return p[len(pre):]
    return p


def probe(item):
    px, target, path = item
    proxies = {"http": f"http://{px}", "https": f"http://{px}"}
    try:
        r = requests.get(target.rstrip("/") + path, proxies=proxies,
                          headers={"User-Agent": UA}, timeout=8,
                          verify=False, allow_redirects=False)
        if r.status_code == 200 and len(r.content) > 300:
            return px
    except Exception:
        return None
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--target", required=True)
    ap.add_argument("--probe", default="/")
    ap.add_argument("--candidates", required=True)
    ap.add_argument("--out", default="pool.json")
    ap.add_argument("--country", default="CN")
    ap.add_argument("--conc", type=int, default=60)
    a = ap.parse_args()

    raw = [strip_scheme(l.strip()) for l in open(a.candidates) if l.strip()]
    cands = [c for c in dict.fromkeys(raw) if ":" in c]
    print(f"candidates: {len(cands)}", file=sys.stderr)

    nets = country_nets(a.country)
    kept = [c for c in cands if in_nets(c.rsplit(":", 1)[0], nets)]
    print(f"in {a.country}: {len(kept)} (of {len(cands)})", file=sys.stderr)

    good = []
    with cf.ThreadPoolExecutor(max_workers=a.conc) as ex:
        for hit in ex.map(probe, [(c, a.target, a.probe) for c in kept]):
            if hit:
                good.append(hit)
                print("HIT", hit, file=sys.stderr)

    with open(a.out, "w") as f:
        json.dump(good, f)
    print(f"pool: {len(good)} -> {a.out}", file=sys.stderr)


if __name__ == "__main__":
    main()

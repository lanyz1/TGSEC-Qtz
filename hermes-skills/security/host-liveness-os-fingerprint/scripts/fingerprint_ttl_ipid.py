#!/usr/bin/env python3
"""主机存活判定 + OS 指纹：TTL / IP ID 序列 / TCP 栈行为 / ICMP 行为

用途：判「死机 / 网关代答 / 活着但无服务 / Windows 还是 Linux」
用法：
    /root/.venv_scapy/bin/python fingerprint_ttl_ipid.py <target-ip> [--ctrl <known-live-linux-ip> ...] [--iface ens17]

安装（本机 pip3 不存在且 PEP668 受限，用 uv，不要直接 pip）：
    uv venv /root/.venv_scapy
    uv pip install --python /root/.venv_scapy/bin/python scapy

判读：
    ttl=64  + IP ID 跳跃        -> 真 Linux
    ttl=128 + IP ID 严格 +1     -> 真 Windows
    多 IP 共 MAC + 全端口静默   -> 一台机绑多 IP（正常）或 代答/关机
"""
import argparse

from scapy.all import ICMP, IP, TCP, UDP, Raw, conf, sr1

conf.verb = 0


def probe(ip):
    out = {}
    p = sr1(IP(dst=ip) / ICMP(id=0x1234, seq=1) / Raw(load=b"A" * 32), timeout=3, verbose=0)
    if p and p.haslayer(ICMP):
        out["echo_reply"] = True
        out["ttl"] = p[IP].ttl
        out["ip_id"] = p[IP].id
        out["flags"] = str(p[IP].flags)
        out["tos"] = p[IP].tos
        out["payload_back"] = len(bytes(p[ICMP].payload))
    else:
        out["echo_reply"] = False

    # ICMP address mask (type 17) — 传统 Windows 回 type 18，Linux 不回（弱指纹）
    am = sr1(IP(dst=ip) / ICMP(type=17, id=0x2222, seq=1), timeout=2, verbose=0)
    out["addr_mask_reply"] = bool(am and am.haslayer(ICMP) and am[ICMP].type == 18)

    # ICMP timestamp (type 13) — 两边默认都回，仅供完整性
    ts = sr1(IP(dst=ip) / ICMP(type=13, id=0x3333, seq=1), timeout=2, verbose=0)
    out["timestamp_reply"] = bool(ts and ts.haslayer(ICMP) and ts[ICMP].type == 14)

    # TCP 探栈：有 RST/SYN-ACK = 主机活着；纯静默 = 防火墙 DROP
    for port in (22, 3389):
        r = sr1(IP(dst=ip) / TCP(dport=port, flags="S", seq=1000), timeout=2, verbose=0)
        if r is None:
            out[f"tcp{port}"] = "NO-REPLY(DROP)"
        elif r.haslayer(TCP):
            fl = int(r[TCP].flags)
            name = "SYN-ACK" if fl == 0x12 else "RST" if (fl & 0x04) else str(r[TCP].flags)
            out[f"tcp{port}"] = f"{name} ttl={r[IP].ttl}"
        elif r.haslayer(ICMP):
            out[f"tcp{port}"] = f"ICMP-unreachable type={r[ICMP].type}"

    # UDP 到关闭端口：回 ICMP port unreachable = 主机活着且没被全 DROP
    u = sr1(IP(dst=ip) / UDP(dport=33434) / Raw(load=b"x"), timeout=2, verbose=0)
    if u and u.haslayer(ICMP):
        out["udp_unreach"] = f"ICMP type={u[ICMP].type} ttl={u[IP].ttl}"
    elif u and u.haslayer(UDP):
        out["udp_unreach"] = "UDP-open-ish"
    else:
        out["udp_unreach"] = "silent"
    return out


def id_series(ip, n=5):
    ids, ttls = [], []
    for s in range(n):
        p = sr1(IP(dst=ip) / ICMP(id=0x5555, seq=s + 10) / Raw(load=b"B" * 16), timeout=1.5, verbose=0)
        if p and p.haslayer(IP):
            ids.append(p[IP].id)
            ttls.append(p[IP].ttl)
    return ids, ttls


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("target")
    ap.add_argument("--ctrl", action="append", default=[],
                    help="对照机（已知活着的 Linux），可多个")
    ap.add_argument("--iface", default=None)
    a = ap.parse_args()
    if a.iface:
        conf.iface = a.iface

    for ip in [a.target] + a.ctrl:
        role = "TARGET" if ip == a.target else "CTRL-Linux"
        try:
            r = probe(ip)
        except Exception as e:  # noqa: BLE001
            r = {"error": str(e)}
        print(f"{ip:<18} {role:<12} {r}")

    print("\n[IP ID 序列] 严格 +1 = Windows 全局计数器；跳跃 = Linux per-destination")
    for ip in [a.target] + a.ctrl:
        ids, ttls = id_series(ip)
        monotonic = len(ids) > 1 and all(ids[i + 1] - ids[i] == 1 for i in range(len(ids) - 1))
        verdict = "+1 严格递增 → Windows 嫌疑" if monotonic else "跳跃 → Linux 嫌疑"
        print(f"  {ip:<18} ids={ids} ttls={ttls}  {verdict}")


if __name__ == "__main__":
    main()

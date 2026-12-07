#!/usr/bin/env python3
"""Ollama 端点体检：tags -> ps(size_vram) -> generate。

用法:
  python3 ollama_fleet_check.py ips.txt [--gen]

输出分类:
  GPU   <ip> <model> <vram GB>    有模型常驻显存（40GB+ ≈ 70B 真卡）
  IDLE  <ip> <models>             有模型但没加载（无法证明有卡）
  MESH  <ip> <models>             模型名带测试网格标记，判为同行布设
  DEAD  连不上 / 非 Ollama
"""
import sys

import requests

PROBE = ("pwn_ctl_", "probe_zz_", "probe-", "ghostpersist", "g2probe", "cache2-",
         "trycloudflare", "sysverify", "lab_canary", "marauder-export", "cs-proof", "zzvitals")


def check(ip, gen=False):
    b = f"http://{ip}:11434"
    try:
        tags = requests.get(b + "/api/tags", timeout=5).json().get("models") or []
    except Exception:
        return "DEAD", ip, ""
    if not tags:
        return "DEAD", ip, "no_models"
    names = [m.get("name", "") for m in tags]
    low = " ".join(names).lower()
    if any(p in low for p in PROBE):
        return "MESH", ip, ",".join(names[:3])
    try:
        ps = requests.get(b + "/api/ps", timeout=5).json().get("models") or []
    except Exception:
        ps = []
    if not ps:
        return "IDLE", ip, ",".join(names[:3])
    m = ps[0]
    vram = (m.get("size_vram") or 0) / 2 ** 30
    tag = f"{m.get('name')} {vram:.1f}GB"
    if gen:
        try:
            r = requests.post(b + "/api/generate",
                              json={"model": m.get("name"), "prompt": "Say OK",
                                    "stream": False, "options": {"num_predict": 3}},
                              timeout=45)
            tag += " gen_ok" if r.status_code == 200 and r.json().get("response") else f" gen_{r.status_code}"
        except Exception:
            tag += " gen_err"
    return "GPU", ip, tag


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    gen = "--gen" in sys.argv
    for line in open(sys.argv[1], encoding="utf-8"):
        ip = line.strip()
        if not ip or ip.startswith("#"):
            continue
        v, i, d = check(ip, gen)
        print(f"{v:5s} {i:16s} {d}")


if __name__ == "__main__":
    main()

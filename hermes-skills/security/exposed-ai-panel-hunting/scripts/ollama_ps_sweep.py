#!/usr/bin/env python3
"""批量 Ollama /api/ps：只打印模型真常驻显存的端点。

用法:
  python3 ollama_ps_sweep.py ips.txt [--min-vram 8]

ips.txt 每行一个 IP（或 ip:port，默认 11434）。
输出: ip | model | vram GB | 参数量
判据: size_vram 存在且 >= min-vram 才算有卡；只有 size 的是 CPU。
"""
import sys, json, urllib.request
from concurrent.futures import ThreadPoolExecutor


def ps(ip, port=11434):
    try:
        u = f"http://{ip}:{port}/api/ps"
        req = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=6) as r:
            d = json.loads(r.read(200000).decode("utf-8", "ignore"))
        out = []
        for m in d.get("models") or []:
            v = m.get("size_vram") or 0
            out.append((ip, m.get("name"), round(v / 2**30, 1),
                        (m.get("details") or {}).get("parameter_size")))
        return out
    except Exception:
        return []


def main():
    if len(sys.argv) < 2:
        print(__doc__); return
    min_vram = 8.0
    if "--min-vram" in sys.argv:
        min_vram = float(sys.argv[sys.argv.index("--min-vram") + 1])
    tg = []
    for line in open(sys.argv[1], encoding="utf-8"):
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        if ":" in s:
            ip, p = s.rsplit(":", 1); tg.append((ip, int(p)))
        else:
            tg.append((s, 11434))
    hits = []
    with ThreadPoolExecutor(60) as ex:
        for rows in ex.map(lambda t: ps(*t), tg):
            for ip, name, vram, params in rows:
                if vram >= min_vram:
                    hits.append((ip, name, vram, params))
                    print(f"{ip}\t{name}\tvram={vram}GB\t{params}", flush=True)
    print(f"\n[=] {len(tg)} 台扫完，{len(hits)} 条真显存模型")


if __name__ == "__main__":
    main()

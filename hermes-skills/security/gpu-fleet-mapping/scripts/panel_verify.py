#!/usr/bin/env python3
"""批量面板鉴权硬判据。

输入: 每行一个 base URL（http(s)://ip:port），或 文件路径作为 argv[1]。
输出: JSON lines —— 每台的判据结果。

判据（allow_redirects=False，防止 302→login→200 误判）:
  Jupyter  GET /api/status       200 且含 last_activity
  ComfyUI  GET /system_stats     200 且含 devices
  SD       GET /sdapi/v1/options 200 且含 sd_model_checkpoint
  Gradio   GET /config           200 且含 dependencies
"""
import json
import sys
from concurrent.futures import ThreadPoolExecutor

import requests

requests.packages.urllib3.disable_warnings()
UA = {"User-Agent": "Mozilla/5.0 Chrome/120"}


def probe(base):
    base = base.rstrip("/")
    o = {"url": base}
    try:
        s = requests.Session()
        s.verify = False

        st = s.get(base + "/api/status", headers=UA, timeout=6, allow_redirects=False)
        if st.status_code == 200:
            o["jupyter"] = "open" if "last_activity" in st.text else "fake"
            if o["jupyter"] == "open":
                ks = s.get(base + "/api/kernels", headers=UA, timeout=6, allow_redirects=False)
                o["kernels"] = ks.status_code
        elif st.status_code in (401, 403):
            o["jupyter"] = "token"

        ss = s.get(base + "/system_stats", headers=UA, timeout=6)
        if ss.status_code == 200:
            try:
                j = ss.json()
                devs = j.get("devices") or []
                o["comfy"] = "open"
                o["gpu"] = [d.get("name") for d in devs][:3]
                o["vram_gb"] = [round((d.get("vram_total") or 0) / 1e9, 1) for d in devs][:3]
            except Exception:
                pass

        sd = s.get(base + "/sdapi/v1/options", headers=UA, timeout=6)
        if sd.status_code == 200 and "sd_model_checkpoint" in sd.text:
            o["sd_webui"] = "open"

        gr = s.get(base + "/config", headers=UA, timeout=6)
        if gr.status_code == 200 and "dependencies" in gr.text:
            o["gradio"] = "open"
    except Exception as e:
        o["err"] = type(e).__name__
    return o


if __name__ == "__main__":
    arg = sys.argv[1] if len(sys.argv) > 1 else "-"
    lines = sys.stdin.read().splitlines() if arg == "-" else open(arg).read().splitlines()
    targets = [l.strip() for l in lines if l.strip() and not l.startswith("#")]
    print(f"# targets: {len(targets)}", file=sys.stderr)
    with ThreadPoolExecutor(25) as ex:
        for r in ex.map(probe, targets):
            print(json.dumps(r, ensure_ascii=False))

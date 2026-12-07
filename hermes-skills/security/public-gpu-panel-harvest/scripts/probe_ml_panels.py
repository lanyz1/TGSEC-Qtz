#!/usr/bin/env python3
"""批量分类公网 ML 面板：Jupyter / ComfyUI / SD WebUI / Gradio，并提取 GPU 信息。

用法:
    python3 probe_ml_panels.py targets.txt [out.jsonl]
    targets.txt 每行: ip 或 ip:port（默认依次试 8888 / 8188 / 7860 / 5000）

输出: 每行一个 JSON {ip, port, scheme, kind, gpu, vram, ver, code}
kind ∈ JUPYTER_OPEN / JUPYTER_LOCKED / COMFYUI / SD_WEBUI / GRADIO / OTHER / DEAD
"""
import sys, json, concurrent.futures as cf
import requests

requests.packages.urllib3.disable_warnings()
UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) Chrome/120"}
DEFAULT_PORTS = [8888, 8188, 7860, 5000]


def _get(s, url, **kw):
    return s.get(url, headers=UA, timeout=6, allow_redirects=False, **kw)


def probe_one(ip, port):
    out = {"ip": ip, "port": port, "kind": "DEAD"}
    for scheme in ("http", "https"):
        base = f"{scheme}://{ip}:{port}"
        s = requests.Session()
        s.verify = False
        # --- ComfyUI ---
        try:
            r = _get(s, base + "/system_stats")
            if r.status_code == 200:
                j = r.json()
                devs = j.get("devices") or []
                out.update(
                    kind="COMFYUI", scheme=scheme, code=200,
                    gpu=[d.get("name") for d in devs],
                    vram=[round((d.get("vram_total") or 0) / 1e9, 1) for d in devs],
                    ver=(j.get("system") or {}).get("comfyui_version"),
                )
                return out
        except Exception:
            pass
        # --- Jupyter ---
        try:
            r = _get(s, base + "/api/status")
            if r.status_code == 200 and "last_activity" in r.text:
                k = _get(s, base + "/api/kernels")
                out.update(kind="JUPYTER_OPEN", scheme=scheme, code=200, kernels=k.status_code)
                return out
            if r.status_code in (401, 403):
                out.update(kind="JUPYTER_LOCKED", scheme=scheme, code=r.status_code)
                continue
        except Exception:
            pass
        # --- SD WebUI ---
        try:
            r = _get(s, base + "/sdapi/v1/options")
            if r.status_code == 200:
                try:
                    j = r.json()
                except Exception:
                    j = {}
                out.update(kind="SD_WEBUI", scheme=scheme, code=200,
                           model=(j.get("sd_model_checkpoint") or "")[:80])
                return out
        except Exception:
            pass
        # --- Gradio ---
        try:
            r = _get(s, base + "/config")
            if r.status_code == 200:
                try:
                    j = r.json()
                except Exception:
                    j = {}
                if "dependencies" in j or "version" in j:
                    out.update(kind="GRADIO", scheme=scheme, code=200,
                               ver=j.get("version"), fn_count=len(j.get("dependencies") or []))
                    return out
        except Exception:
            pass
        # --- 兜底 ---
        try:
            r = _get(s, base + "/")
            if r.status_code < 500 and len(r.text) > 50:
                out.update(kind="OTHER", scheme=scheme, code=r.status_code)
        except Exception:
            pass
    return out


def parse(line):
    line = line.strip()
    if not line or line.startswith("#"):
        return []
    if ":" in line and line.count(":") == 1:
        ip, p = line.split(":")
        try:
            return [(ip, int(p))]
        except ValueError:
            return []
    return [(line, p) for p in DEFAULT_PORTS]


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 1
    targets = []
    for ln in open(sys.argv[1], encoding="utf-8", errors="ignore"):
        targets.extend(parse(ln))
    outp = sys.argv[2] if len(sys.argv) > 2 else "probe_results.jsonl"
    print(f"[*] {len(targets)} targets", file=sys.stderr)
    rows = []
    with cf.ThreadPoolExecutor(30) as ex:
        futs = {ex.submit(probe_one, ip, p): (ip, p) for ip, p in targets}
        for f in cf.as_completed(futs):
            try:
                rows.append(f.result())
            except Exception:
                pass
    with open(outp, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    from collections import Counter
    print(Counter(r["kind"] for r in rows), file=sys.stderr)
    gpu = [r for r in rows if r.get("kind") == "COMFYUI" and any("cuda" in (g or "") for g in (r.get("gpu") or []))]
    for r in gpu:
        print(f"{r['ip']}:{r['port']} {r.get('gpu')} {r.get('vram')}GB v{r.get('ver')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

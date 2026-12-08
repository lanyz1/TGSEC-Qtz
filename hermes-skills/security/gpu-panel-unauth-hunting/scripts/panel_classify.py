#!/usr/bin/env python3
"""masscan -oJ 命中 → 端口探针分类（comfyui/ray/jupyter/ollama/gradio/openai_api + 版本）。
用法: python3 panel_classify.py ms.json out.jsonl
实测于 2026-11-24：3 ASN / 20,472 命中 → 12 台真 ComfyUI、10 台真 Ray、25 台疑似真 Ollama（后按卡片蜜罐签名剥）。
坑: UA 必须带 Mozilla，否则一批 403/400 假阴性; 每命中同一 path 先 http 后 https 都试。
"""
import json, sys, asyncio, aiohttp, re
from collections import Counter

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/126 Safari/537.36"
SEM = asyncio.Semaphore(400)

EP = {
    8188: ["/system_stats", "/"],
    8265: ["/api/version", "/nodes?view=summary", "/"],
    8888: ["/api/status", "/lab", "/"],
    11434: ["/api/version", "/api/tags"],
    7860: ["/config", "/"],
    8000: ["/v1/models", "/"],
    5000: ["/api/v1/engine/"],
    2375: ["/version", "/containers/json"],
}

def classify(port, path, st, body):
    if st is None:
        return None
    bl = body.lower()
    if port == 8188:
        if path == "/system_stats" and st == 200 and '"comfyui_version"' in bl:
            m = re.search(r'"comfyui_version"\s*:\s*"([^"]+)"', body)
            return ("comfyui", m.group(1) if m else "")
        if path == "/" and st == 200 and "comfyui" in bl:
            return ("comfyui_html", "")
    if port == 8265:
        if path == "/api/version" and st == 200 and '"ray_version"' in bl:
            m = re.search(r'"ray_version"\s*:\s*"([^"]+)"', body)
            return ("ray", m.group(1) if m else "")
    if port == 8888:
        if path == "/api/status" and st == 200 and '"started"' in bl:
            return ("jupyter", "")
        if path == "/" and st == 200 and "jupyter" in bl:
            return ("jupyter_html", "")
    if port == 11434:
        if path == "/api/tags" and st == 200 and '"models"' in bl:
            decoy = "trigger/cfg" in body or ":9882/" in body
            return ("ollama_decoy" if decoy else "ollama_real", "")
    if port == 7860 and path == "/config" and st == 200 and '"components"' in bl:
        return ("gradio", "")
    if port == 8000 and path == "/v1/models" and st == 200 and '"object"' in bl:
        return ("openai_api", "")
    if port == 2375:
        if path == "/version" and st == 200 and '"ApiVersion"' in bl:
            return ("docker_api", "")
        if path == "/containers/json" and st == 200 and body.strip().startswith("["):
            return ("docker_api", "")
    return None

async def fetch(s, url):
    try:
        async with s.get(url, timeout=aiohttp.ClientTimeout(total=7), ssl=False,
                         headers={"User-Agent": UA}) as r:
            b = await r.text(errors="ignore")
            return r.status, b[:4000]
    except Exception:
        return None, ""

async def probe(s, ip, port):
    async with SEM:
        for path in EP.get(port, []):
            for scheme in ("http", "https"):
                st, body = await fetch(s, f"{scheme}://{ip}:{port}{path}")
                c = classify(port, path, st, body)
                if c:
                    return {"ip": ip, "port": port, "kind": c[0], "ver": c[1],
                            "path": path, "scheme": scheme, "body": body[:300]}
                if st is not None:
                    break
    return None

async def main():
    src, outf = sys.argv[1], sys.argv[2]
    targets = [(h["ip"], p["port"]) for h in json.load(open(src)) for p in h.get("ports", [])]
    print("probing", len(targets), flush=True)
    conn = aiohttp.TCPConnector(limit=800, ttl_dns_cache=120, force_close=True)
    async with aiohttp.ClientSession(connector=conn) as s:
        results = await asyncio.gather(*[probe(s, ip, port) for ip, port in targets])
    rows = [r for r in results if r]
    with open(outf, "w") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")
    print("real", len(rows), dict(Counter(r["kind"] for r in rows)), flush=True)
    for r in rows:
        if r["kind"] in ("comfyui", "ray", "jupyter", "gradio", "docker_api", "openai_api", "ollama_real"):
            print(r["kind"], r["ip"], r["port"], r["ver"], r["body"][:100], flush=True)

asyncio.run(main())

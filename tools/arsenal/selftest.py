#!/usr/bin/env python3
"""Route regression: real engagement-style queries → expected card keywords."""
import subprocess, json, sys, os

ARS = os.environ.get("ARSENAL_DIR", "/root/.hermes/arsenal")

CASES = [
    ("ADCS ESC1", ["adcs", "esc1", "证书"], "ad"),
    ("nacos 未授权", ["nacos"], "auth"),
    ("redis 未授权", ["redis"], "auth"),
    ("shiro 550", ["shiro"], "java"),
    ("weblogic 反序列化", ["weblogic"], "java"),
    ("phpmyadmin 未授权", ["phpmyadmin"], "tools"),
    ("jenkins 未授权", ["jenkins", "ci/cd", "cicd"], "tools"),
    ("gitlab graphql", ["gitlab"], "api"),
    ("kubernetes escape", ["kubernetes", "k8s", "container"], "cloud"),
    ("docker api 未授权", ["docker", "container"], "cloud"),
    ("aws s3 bucket", ["s3", "oss", "aws"], "cloud"),
    ("minio 未授权", ["minio"], "cloud"),
    ("grafana 未授权", ["grafana", "monitoring"], "tools"),
    ("prometheus 未授权", ["prometheus", "monitoring"], "tools"),
    ("llm prompt injection", ["llm", "prompt"], "ai"),
    ("mcp server 漏洞", ["mcp"], "ai"),
    ("apk flutter 逆向", ["apk", "flutter"], "mobile"),
    ("wasm 签名", ["wasm"], "reverse"),
    ("jsvmp 反混淆", ["jsvmp", "js"], "reverse"),
    ("fastapi openapi 未授权", ["fastapi"], "api"),
    ("graphql 未授权", ["graphql"], "api"),
    ("thinkphp 5 rce", ["thinkphp"], "cms"),
    ("laravel ignition", ["laravel", "ignition"], "cms"),
    ("wordpress batch sqli", ["wordpress"], "cms"),
    ("mssql xp_cmdshell", ["mssql"], "injection"),
    ("jwt alg none", ["jwt"], "auth"),
    ("oauth redirect", ["oauth"], "auth"),
    ("saml sso", ["saml"], "auth"),
    ("exchange proxyshell", ["exchange"], "cve"),
    ("confluence rce", ["confluence", "expression"], "cve"),
]

def main():
    hit = 0
    misses = []
    results = []
    for q, expected, phase in CASES:
        r = subprocess.run(
            [sys.executable, os.path.join(ARS, "skill_find.py"), q, "--phase", phase, "--top", "5", "--json"],
            capture_output=True, text=True,
        )
        try:
            data = json.loads(r.stdout)
        except Exception:
            misses.append((q, "bad-json", r.stderr[:120]))
            results.append({"q": q, "ok": False, "expected": expected, "names": [], "error": "bad-json"})
            continue
        blob = " ".join((x["name"] + " " + x["description"]).lower() for x in data)
        ok = any(e.lower() in blob for e in expected)
        hit += ok
        names = [x["name"] for x in data]
        results.append({"q": q, "ok": bool(ok), "expected": expected, "names": names})
        if not ok:
            misses.append((q, expected, names))
    if "--json" in sys.argv:
        # post_rebuild_gate 用：门禁必须按「本机有没有对应卡」判适用性，
        # 只给一行 route-hit 的话，缺卡机器上分不清「没卡」和「路由退化」。
        print(json.dumps({"hit": hit, "total": len(CASES), "cases": results}, ensure_ascii=False))
        sys.exit(0 if hit == len(CASES) else 1)
    print(f"route-hit {hit}/{len(CASES)}")
    for m in misses:
        print("MISS", m)
    sys.exit(0 if hit == len(CASES) else 1)

if __name__ == "__main__":
    main()

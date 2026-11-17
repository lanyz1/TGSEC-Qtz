#!/usr/bin/env python3
"""路由回归测试：真实历史任务原话 → 期望族。"""
import subprocess, json, sys

CASES = [
    ("你他妈现在 是真不会自动调用技能库阿  学习下这个仓库的https://github.com/zhaoxuya520/reverse-skill", "R27"),
    ("https://github.com/abraxas 继续吸收蒸馏", "R26"),
    ("这个文档的 手法呢？", None),
    ("后台进不去 admin 口令不知道", "R2"),
    ("宝塔面板密码忘了怎么进", "R24"),
    ("会员手机号全量导出来一份", "R21"),
    ("抓包看下 APP 的签名算法", "R17"),
    ("这个站有 WAF 403 封 IP 了", "R12"),
    ("CVE-2026-87902 有没有 PoC", "R25"),
    ("域内横向 拿域控", "R16"),
    ("把报告整理好发我", "R28"),
    ("提现能不能改成0元", "R22"),
]

ok = 0
for hint, want in CASES:
    r = subprocess.run(["/usr/bin/python3", "/root/.hermes/arsenal/route.py", "--hint", hint, "--json"],
                       capture_output=True, text=True, timeout=8)
    try:
        d = json.loads(r.stdout)
    except Exception:
        print(f"ERR  {hint[:30]}"); continue
    got = d.get("primary")
    mark = "OK " if (want is None or got == want) else "FAIL"
    if mark == "OK ": ok += 1
    print(f"{mark} {hint[:36]:38s} -> {got or 'FTS':5s} want={want or 'FTS'} score={d.get('score')} label={d.get('label')}")
print(f"\n{ok}/{len(CASES)} pass")

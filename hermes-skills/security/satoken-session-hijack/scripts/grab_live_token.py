#!/usr/bin/env python3
"""从 RuoYi-Vue-Plus /actuator/logfile 尾部抓最新活 token（带 clientid 校验）。

用法:
  python grab_live_token.py --base https://T/prod-api \
      --basic ruoyi:123456 --clientid <sys_client.client_key>

输出: stdout 只输出 token 一行（方便 TOK=$(...)）；过程信息走 stderr。
退出码 1 = 没有活 token（会话全被踢 / 对方不在线）。
"""
import argparse
import base64
import json
import re
import ssl
import sys
import urllib.request


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True, help="如 https://T/prod-api")
    ap.add_argument("--basic", default="ruoyi:123456", help="actuator basic auth user:pass")
    ap.add_argument("--clientid", required=True, help="sys_client.client_key（从 bundle 取）")
    ap.add_argument("--range", type=int, default=1200000, help="只取日志尾部字节数")
    ap.add_argument("--check", default="/system/user/getInfo", help="校验接口")
    ap.add_argument("--prefer-tenant", default="000000", help="优先选这个租户（超管）")
    a = ap.parse_args()

    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    auth = "Basic " + base64.b64encode(a.basic.encode()).decode()

    req = urllib.request.Request(
        a.base + "/actuator/logfile",
        headers={"Authorization": auth, "User-Agent": "Mozilla/5.0",
                 "Range": "bytes=-%d" % a.range},
    )
    data = urllib.request.urlopen(req, timeout=90, context=ctx).read().decode("utf-8", "ignore")

    toks, seen = [], set()
    for t in reversed(re.findall(r"Bearer ([A-Za-z0-9\-_.]{40,})", data)):
        if t not in seen:
            seen.add(t)
            toks.append(t)
    print("log_tail=%dB unique_tokens=%d" % (len(data), len(toks)), file=sys.stderr)

    def check(tok):
        h = {"Authorization": "Bearer " + tok, "clientid": a.clientid,
             "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/131.0.0.0"}
        try:
            r = urllib.request.urlopen(
                urllib.request.Request(a.base + a.check, headers=h), timeout=12, context=ctx)
            j = json.loads(r.read().decode())
            if j.get("code") != 200:
                return None
            d = j.get("data") or {}
            u = d.get("user") or {}
            return {"user": u.get("userName"), "tenant": u.get("tenantId"),
                    "perms": (d.get("permissions") or [])[:1]}
        except Exception:
            return None

    best = None
    for t in toks[:20]:
        info = check(t)
        print(("ALIVE " if info else "dead  ") + str(info or ""), file=sys.stderr)
        if not info:
            continue
        if best is None or (info.get("tenant") == a.prefer_tenant
                            and best[1].get("tenant") != a.prefer_tenant):
            best = (t, info)
        if best[1].get("tenant") == a.prefer_tenant:
            break

    if not best:
        print("NO LIVE TOKEN", file=sys.stderr)
        sys.exit(1)
    print("# user=%s tenant=%s perm=%s" % (best[1]["user"], best[1]["tenant"], best[1]["perms"]),
          file=sys.stderr)
    print(best[0])


if __name__ == "__main__":
    main()

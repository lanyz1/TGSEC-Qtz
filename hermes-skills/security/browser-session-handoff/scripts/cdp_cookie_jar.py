#!/usr/bin/env python3
"""从已过墙的 Chrome 导出指定域 cookie 为 Netscape jar,供 curl/requests/nuclei/sqlmap 复用。

用法:
    python3 cdp_cookie_jar.py <cdp_port> <domain_substring> [out.jar]

依赖:
    pip install websocket-client

说明:
    - domain_substring 是子串匹配(如 'example.com' 同时命中 example.com 与 .example.com)
    - 导出的 jar 绑定的是浏览器当前的出口 IP;后续 curl 必须走同一出口,否则会话会掉
"""
import json
import sys
import time
import urllib.request

import websocket  # noqa: F401  (pip install websocket-client)


def cdp_http(port, path):
    with urllib.request.urlopen("http://127.0.0.1:%d%s" % (port, path), timeout=10) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def get_all_cookies(ws_url):
    ws = websocket.create_connection(ws_url, timeout=20)
    try:
        ws.send(json.dumps({"id": 1, "method": "Network.enable", "params": {}}))
        ws.send(json.dumps({"id": 2, "method": "Network.getAllCookies", "params": {}}))
        deadline = time.time() + 15
        while time.time() < deadline:
            msg = json.loads(ws.recv())
            if msg.get("id") == 2:
                return msg.get("result", {}).get("cookies", [])
        return []
    finally:
        ws.close()


def write_netscape(cookies, path):
    with open(path, "w", encoding="utf-8") as f:
        f.write("# Netscape HTTP Cookie File\n")
        for c in cookies:
            domain = c.get("domain", "")
            f.write("\t".join([
                domain,
                "TRUE" if domain.startswith(".") else "FALSE",
                c.get("path", "/"),
                "TRUE" if c.get("secure") else "FALSE",
                str(int(c.get("expires") or 0)),
                c.get("name", ""),
                c.get("value", ""),
            ]) + "\n")


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    port = int(sys.argv[1])
    needle = sys.argv[2]
    out = sys.argv[3] if len(sys.argv) > 3 else "/tmp/%s.jar" % needle.replace(".", "_")

    tabs = cdp_http(port, "/json/list")
    page = next((t for t in tabs if t.get("type") == "page" and t.get("webSocketDebuggerUrl")), None)
    if page is None:
        sys.exit("[!] CDP %d 上没有 page target(先让它打开目标页)" % port)

    all_cookies = get_all_cookies(page["webSocketDebuggerUrl"])
    keep = [c for c in all_cookies if needle in c.get("domain", "")]
    if not keep:
        sys.exit("[!] 全域 %d 条 cookie 里没有匹配 '%s' 的 —— 检查域名/是否真的过了墙" % (len(all_cookies), needle))

    write_netscape(keep, out)
    print("[+] %d/%d cookies -> %s" % (len(keep), len(all_cookies), out))


if __name__ == "__main__":
    main()

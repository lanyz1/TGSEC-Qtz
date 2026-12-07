#!/usr/bin/env python3
"""Jupyter 端点真伪三段式判定：create -> persist -> WS 执行。

用法:
  python3 jupyter_real_check.py urls.txt
  python3 jupyter_real_check.py urls.txt --proxy socks5://127.0.0.1:9050

输出:
  REAL <url> <uid 行>     通过全部三道闸
  MOCK <url> <原因>       kernel 不落盘 / WS 无输出
  AUTH <url> create_403   有 token
  DEAD <url> <错误>
"""
import json, ssl, sys, time, uuid

import requests
import websocket

requests.packages.urllib3.disable_warnings()
UA = {"User-Agent": "Mozilla/5.0", "Content-Type": "application/json"}
EXEC = ("import subprocess as sp\n"
        "r=sp.run(['bash','-c','id; hostname; date -u +%s'],capture_output=True,text=True)\n"
        "print('OUT>>'+r.stdout+r.stderr)")


def ws_connect(url, proxy):
    kw = dict(timeout=20, sslopt={"cert_reqs": ssl.CERT_NONE},
              header=["User-Agent: Mozilla/5.0"], suppress_origin=True)
    if proxy and "socks" in proxy:
        host, port = proxy.split("://", 1)[1].rsplit(":", 1)
        kw.update(http_proxy_host=host, http_proxy_port=int(port), proxy_type="socks5")
    return websocket.create_connection(url, **kw)


def check(base, proxy=None):
    base = base.rstrip("/")
    s = requests.Session(); s.verify = False
    if proxy:
        s.proxies = {"http": proxy, "https": proxy}
    try:
        kr = s.post(base + "/api/kernels", json={}, headers=UA, timeout=12)
    except Exception as e:
        return "DEAD", str(e)[:70]
    if kr.status_code in (401, 403):
        return "AUTH", f"create_{kr.status_code}"
    if kr.status_code not in (200, 201):
        return "DEAD", f"create_{kr.status_code}"
    kid = kr.json().get("id")
    g = s.get(f"{base}/api/kernels/{kid}", headers=UA, timeout=8)
    if g.status_code != 200:
        return "MOCK", "kernel_not_persisted"
    url = base.replace("http://", "ws://").replace("https://", "wss://") + \
          f"/api/kernels/{kid}/channels?session_id={uuid.uuid4()}"
    try:
        ws = ws_connect(url, proxy)
    except Exception as e:
        return "MOCK", "ws_" + str(e)[:40]
    time.sleep(2)
    ws.send(json.dumps({
        "header": {"msg_id": str(uuid.uuid4()), "username": "u", "session": str(uuid.uuid4()),
                   "msg_type": "execute_request", "version": "5.3"},
        "parent_header": {}, "metadata": {}, "channel": "shell", "buffers": [],
        "content": {"code": EXEC, "silent": False, "store_history": False}}))
    out, t0 = [], time.time()
    ws.settimeout(8)
    while time.time() - t0 < 25:
        try:
            m = json.loads(ws.recv())
        except Exception:
            break
        mt = (m.get("header") or {}).get("msg_type")
        if mt == "stream":
            out.append((m.get("content") or {}).get("text", ""))
        if mt == "execute_reply":
            break
    ws.close()
    txt = "".join(out)
    return ("REAL", txt.strip()[:90]) if "uid=" in txt else ("MOCK", "no_exec_output")


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    proxy = None
    if "--proxy" in sys.argv:
        proxy = sys.argv[sys.argv.index("--proxy") + 1]
    for line in open(sys.argv[1], encoding="utf-8"):
        u = line.strip()
        if not u or u.startswith("#"):
            continue
        v, d = check(u, proxy)
        print(f"{v:5s} {u} {d}")


if __name__ == "__main__":
    main()

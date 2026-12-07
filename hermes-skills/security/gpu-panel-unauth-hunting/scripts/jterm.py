#!/usr/bin/env python3
# jterm: 通过 Jupyter /api/terminals WS 执行命令
# 用法: python3 jterm.py http://IP:PORT "id; uname -a; nvidia-smi -L | head -3"
# Jupyter Server 2.x 的 terminal WS 路径是 /api/terminals/websocket/<name>（不是 /api/terminals/<name>）
import sys, json, time, re, urllib.request
from websocket import create_connection

def main():
    base, cmd = sys.argv[1], sys.argv[2]
    req = urllib.request.Request(base + "/api/terminals", data=b"{}",
                                 headers={"Content-Type": "application/json"}, method="POST")
    try:
        r = urllib.request.urlopen(req, timeout=15)
        tname = json.loads(r.read())["name"]
    except Exception as e:
        print("[!] terminal create failed:", e); sys.exit(1)
    print(f"[+] terminal {tname}", flush=True)
    ws = create_connection(base.replace("http", "ws") + f"/api/terminals/websocket/{tname}",
                           header=[f"Origin: {base}"], timeout=15)
    print("[+] WS connected", flush=True)
    marker = "TGSEC_DONE_%d" % int(time.time())
    full_cmd = f"{cmd}; echo {marker}; echo $?\n"
    ws.send(json.dumps(["stdin", full_cmd]))
    out = ""
    t0 = time.time()
    while time.time() - t0 < 60:
        try:
            msg = json.loads(ws.recv())
        except Exception:
            break
        if isinstance(msg, list) and msg[0] == "stdout":
            out += msg[1]
            if marker in out:
                break
    ws.close()
    out = re.sub(re.escape(marker), "", out)
    print(out.rstrip()[:4000])

if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Local TCP relay: 127.0.0.1:<listen> -> HTTP CONNECT proxy -> target:port

Why: many PoCs (TLS cert-chain grab, NTLM, forge_cookie, openssl s_client) need a
raw socket, but the only egress is an HTTP proxy that allows CONNECT on 443.
Hop through this relay and point the tool at 127.0.0.1:<listen>.

Usage:
  python3 http-connect-relay.py --listen 8443 --proxy 1.2.3.4:80 --target 10.0.0.5:443
  curl -k https://127.0.0.1:8443/global-protect/login.esp

Notes:
  - SNI seen by the target = whatever hostname the client sends; use the IP or pass
    the real SNI in the client tool when the vhost is strict.
  - Squid defaults only allow CONNECT to 443/563; other ports return 403.
"""
import argparse
import socket
import threading


def pipe(a, b):
    try:
        while True:
            d = a.recv(65536)
            if not d:
                break
            b.sendall(d)
    except Exception:
        pass
    finally:
        try:
            b.shutdown(socket.SHUT_WR)
        except Exception:
            pass


def handle(c, proxy, target):
    try:
        u = socket.create_connection(proxy, timeout=20)
        req = (f"CONNECT {target[0]}:{target[1]} HTTP/1.1\r\n"
               f"Host: {target[0]}:{target[1]}\r\nUser-Agent: Mozilla/5.0\r\n\r\n").encode()
        u.sendall(req)
        resp = b""
        while b"\r\n\r\n" not in resp:
            d = u.recv(4096)
            if not d:
                raise RuntimeError("proxy closed")
            resp += d
        if b" 200" not in resp.split(b"\r\n")[0]:
            raise RuntimeError("proxy refused: " + resp[:100].decode("latin1", "replace"))
        t = threading.Thread(target=pipe, args=(c, u), daemon=True)
        t.start()
        pipe(u, c)
        t.join(timeout=120)
    except Exception as e:
        print("relay err:", e, flush=True)
    finally:
        try:
            c.close()
        except Exception:
            pass


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--listen", type=int, default=8443)
    ap.add_argument("--proxy", required=True, help="host:port")
    ap.add_argument("--target", required=True, help="host:port")
    a = ap.parse_args()
    ph, pp = a.proxy.rsplit(":", 1)
    th, tp = a.target.rsplit(":", 1)
    proxy, target = (ph, int(pp)), (th, int(tp))

    srv = socket.socket()
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("127.0.0.1", a.listen))
    srv.listen(20)
    print(f"relay 127.0.0.1:{a.listen} -> {target[0]}:{target[1]} via {proxy[0]}:{proxy[1]}", flush=True)
    while True:
        c, _ = srv.accept()
        threading.Thread(target=handle, args=(c, proxy, target), daemon=True).start()


if __name__ == "__main__":
    main()

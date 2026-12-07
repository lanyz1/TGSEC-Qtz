#!/usr/bin/env python3
"""SNI-peek TCP relay for capturing Flutter/Dart TLS traffic.

App/emulator -> this relay (:9443) -> mitmproxy (:8080, regular mode) -> upstream

Why: `iptables -t nat -A OUTPUT -p tcp --dport 443 -j DNAT --to-destination 10.0.2.2:9443`
hands us a *bare* TLS stream. mitmproxy's regular port expects HTTP, so we peek the
ClientHello, read the SNI, and open `CONNECT <sni>:443` on its behalf before splicing.
Without a correct SNI the cert won't match and the app errors out.

Usage:
  python3 sni_relay.py --listen 9443 --upstream 127.0.0.1:8080 --log sni.log

Emulator side:
  adb root
  adb shell su 0 iptables -t nat -A OUTPUT -p tcp --dport 443 \
      -j DNAT --to-destination 10.0.2.2:9443
"""
import argparse
import select
import socket
import sys
import threading


def peek_sni(buf):
    """Return SNI hostname from a (possibly partial) TLS ClientHello, else None."""
    try:
        if len(buf) < 7 or buf[0] != 0x16:      # handshake record
            return None
        rec_len = int.from_bytes(buf[3:5], "big")
        if len(buf) < 5 + rec_len:
            return None
        p = 5
        if buf[p] != 0x01:                      # ClientHello
            return None
        p += 4                                  # type(1) + length(3)
        p += 2 + 32                             # version + random
        sl = buf[p]
        p += 1 + sl                             # session_id
        cs = int.from_bytes(buf[p:p + 2], "big")
        p += 2 + cs                             # cipher_suites
        cm = buf[p]
        p += 1 + cm                             # compression_methods
        if p + 2 > len(buf):
            return None
        ext_len = int.from_bytes(buf[p:p + 2], "big")
        p += 2
        end = min(p + ext_len, len(buf))
        while p + 4 <= end:
            etype = int.from_bytes(buf[p:p + 2], "big")
            elen = int.from_bytes(buf[p + 2:p + 4], "big")
            p += 4
            if etype == 0:                      # server_name
                q = p + 2                       # skip server_name_list length
                q += 1                          # name_type
                nlen = int.from_bytes(buf[q:q + 2], "big")
                q += 2
                return buf[q:q + nlen].decode("idna", "ignore")
            p += elen
        return None
    except Exception:
        return None


def splice(a, b):
    """Bidirectional copy until either side closes."""
    try:
        while True:
            r, _, _ = select.select([a, b], [], [], 120)
            if not r:
                return
            for s in r:
                data = s.recv(65536)
                if not data:
                    return
                (b if s is a else a).sendall(data)
    except Exception:
        pass


def handle(client, up_host, up_port, log_path):
    upstream = None
    try:
        client.settimeout(15)
        buf = b""
        sni = None
        while len(buf) < 16384:
            chunk = client.recv(4096)
            if not chunk:
                return
            buf += chunk
            sni = peek_sni(buf)
            if sni or len(buf) >= 4096:
                break
        if not sni:
            return
        with open(log_path, "a") as f:
            f.write(sni + "\n")

        upstream = socket.create_connection((up_host, up_port), timeout=10)
        upstream.settimeout(15)
        connect_req = (
            "CONNECT %s:443 HTTP/1.1\r\nHost: %s:443\r\n\r\n" % (sni, sni)
        ).encode()
        upstream.sendall(connect_req)

        # read the proxy's CONNECT response, then hand over the buffered ClientHello
        resp = b""
        while b"\r\n\r\n" not in resp:
            d = upstream.recv(4096)
            if not d:
                return
            resp += d
            if len(resp) > 8192:
                return
        if b" 200" not in resp.split(b"\r\n", 1)[0]:
            return
        upstream.sendall(buf)

        client.settimeout(None)
        upstream.settimeout(None)
        splice(client, upstream)
    except Exception:
        pass
    finally:
        for s in (client, upstream):
            try:
                if s:
                    s.close()
            except Exception:
                pass


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--listen", type=int, default=9443)
    ap.add_argument("--upstream", default="127.0.0.1:8080")
    ap.add_argument("--log", default="sni.log")
    ap.add_argument("--bind", default="0.0.0.0")
    args = ap.parse_args()
    host, port = args.upstream.rsplit(":", 1)
    port = int(port)

    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind((args.bind, args.listen))
    srv.listen(128)
    sys.stderr.write("sni_relay %s:%d -> %s:%d\n" % (args.bind, args.listen, host, port))
    while True:
        try:
            conn, addr = srv.accept()
        except KeyboardInterrupt:
            break
        threading.Thread(
            target=handle, args=(conn, host, port, args.log), daemon=True
        ).start()


if __name__ == "__main__":
    main()

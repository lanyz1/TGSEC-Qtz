#!/usr/bin/env python3
"""Dual-purpose OOB callback listener.

Usage:
  python3 tls_callback_listener.py 8443 --cert /etc/letsencrypt/live/NAME/fullchain.pem \
                                           --key  /etc/letsencrypt/live/NAME/privkey.pem
  python3 tls_callback_listener.py 8080            # plain HTTP

Logs one line per request plus POST bodies to $OOB_LOG (default /tmp/oob_hits.txt).
Responds 200 with a 1x1 GIF so <img> beacons look successful.
"""
import argparse, datetime, http.server, os, socketserver, ssl

LOG = os.environ.get("OOB_LOG", "/tmp/oob_hits.txt")
GIF = (b"GIF89a\x01\x00\x01\x00\x80\x00\x00\x00\x00\x00\xff\xff\xff"
       b"!\xf9\x04\x01\x00\x00\x00\x00,\x00\x00\x00\x00\x01\x00\x01\x00\x00\x02\x02D\x01\x00;")


class Handler(http.server.BaseHTTPRequestHandler):
    def _record(self, body=b""):
        line = "%s ip=%s xff=%s cfip=%s host=%s path=%s ua=%s ref=%s" % (
            datetime.datetime.now().isoformat(), self.client_address[0],
            self.headers.get("X-Forwarded-For", ""),
            self.headers.get("CF-Connecting-IP", ""),
            self.headers.get("Host", ""), self.path,
            self.headers.get("User-Agent", ""), self.headers.get("Referer", ""))
        if body:
            line += " body=%r" % body[:4000]
        try:
            with open(LOG, "a", encoding="utf-8", errors="replace") as f:
                f.write(line + "\n")
        except Exception:
            pass

    def do_GET(self):
        self._record()
        self.send_response(200)
        self.send_header("Content-Type", "image/gif")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(GIF)

    def do_POST(self):
        n = int(self.headers.get("Content-Length", 0) or 0)
        self._record(self.rfile.read(n) if n else b"")
        self.send_response(200)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()

    def log_message(self, *a):
        pass


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("port", type=int)
    ap.add_argument("--cert")
    ap.add_argument("--key")
    a = ap.parse_args()
    socketserver.TCPServer.allow_reuse_address = True
    srv = socketserver.TCPServer(("0.0.0.0", a.port), Handler)
    if a.cert and a.key:
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(a.cert, a.key)
        srv.socket = ctx.wrap_socket(srv.socket, server_side=True)
    print("listening on 0.0.0.0:%d tls=%s log=%s" % (a.port, bool(a.cert), LOG), flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()

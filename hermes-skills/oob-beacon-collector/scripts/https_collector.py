#!/usr/bin/env python3
"""HTTPS OOB collector. Receives XSS / SSRF / blind-injection beacons.

  python3 https_collector.py --port 443 \
      --cert /etc/letsencrypt/live/<ip>.sslip.io/fullchain.pem \
      --key  /etc/letsencrypt/live/<ip>.sslip.io/privkey.pem \
      --log  ./beacons.log

Answers every method with permissive CORS, serves a 1x1 GIF on .gif//pixel
paths so <img src> beacons render cleanly, and appends one JSON line per hit.
"""
import argparse
import datetime
import http.server
import json
import socketserver
import ssl
import urllib.parse

GIF = (b"GIF89a\x01\x00\x01\x00\x80\x00\x00\x00\x00\x00\xff\xff\xff"
       b"!\xf9\x04\x01\x00\x00\x00\x00,\x00\x00\x00\x00\x01\x00\x01\x00\x00\x02\x02D\x01\x00;")

ARGS = None


class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def _record(self, body=b""):
        rec = {
            "t": datetime.datetime.utcnow().isoformat() + "Z",
            "ip": self.client_address[0],
            "method": self.command,
            "path": self.path,
            "headers": dict(self.headers),
            "body": body.decode("utf-8", "replace")[:8000],
        }
        with open(ARGS.log, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")

    def _cors(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")

    def _reply(self, ctype, payload):
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self._cors()
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self):
        self._record()
        path = urllib.parse.urlparse(self.path).path.lower()
        if "/pixel" in path or path.endswith(".gif"):
            return self._reply("image/gif", GIF)
        self._reply("text/plain", b"ok")

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(n) if n else b""
        self._record(body)
        self._reply("text/plain", b"ok")

    def do_HEAD(self):
        self._record()
        self._reply("text/plain", b"")

    def do_OPTIONS(self):
        self._record()
        self._reply("text/plain", b"")

    def log_message(self, *a):
        pass


def main():
    global ARGS
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=443)
    ap.add_argument("--cert")
    ap.add_argument("--key")
    ap.add_argument("--log", default="beacons.log")
    ARGS = ap.parse_args()

    socketserver.TCPServer.allow_reuse_address = True
    httpd = socketserver.ThreadingTCPServer(("0.0.0.0", ARGS.port), Handler)
    if ARGS.cert and ARGS.key:
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(ARGS.cert, ARGS.key)
        httpd.socket = ctx.wrap_socket(httpd.socket, server_side=True)
        print(f"https on :{ARGS.port} -> {ARGS.log}")
    else:
        print(f"WARNING plain http on :{ARGS.port} — an HTTPS victim page "
              f"cannot reach this (mixed content)")
    httpd.serve_forever()


if __name__ == "__main__":
    main()

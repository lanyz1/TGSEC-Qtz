#!/usr/bin/env python3
"""Transparent logging reverse proxy for signed mobile-API capture.

Listens on HTTP, writes every request (method, path, headers, body) as JSONL,
forwards it to the real origin preserving method/path/body, and returns the
origin response. Use it behind nginx on port 80 when the app's base URL has
been patched to your host.

  python3 signing_capture_proxy.py --port 8080 --target http://ORIGIN \
      --log capture.jsonl --health-path /v1/ --health-body '{"code":0,"msg":"ok"}'

Optional sign-coverage probe:
  --probe-path /v1/wallet/trans/getAccountBal --probe-log probe.jsonl
On the first signed GET, replays the same x-nonce/x-timestamp/x-sign/token to
probe-path immediately (inside the server's timestamp window) and logs the
result. Data back = the path is not covered by the signature.
"""
import argparse
import json
import threading
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ARGS = None
LOG = None
PROBED = False
HOP = {"host", "content-length", "connection", "accept-encoding", "transfer-encoding"}


def probe(headers):
    url = ARGS.target.rstrip("/") + ARGS.probe_path
    req = urllib.request.Request(url, method="GET")
    for k, v in headers.items():
        if k.lower() in HOP:
            continue
        req.add_header(k, v)
    try:
        r = urllib.request.urlopen(req, timeout=10)
        body, code = r.read(), r.status
    except urllib.error.HTTPError as e:
        body, code = e.read(), e.code
    except Exception as e:
        body, code = str(e).encode(), 0
    with open(ARGS.probe_log, "a", encoding="utf-8") as f:
        f.write(json.dumps({"code": code, "body": body.decode("utf-8", "replace")[:2000]}, ensure_ascii=False) + "\n")


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    def _send(self, code, body, ctype="application/json", extra=None):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        for k, v in (extra or {}).items():
            if k.lower() in ("content-length", "transfer-encoding", "connection", "content-encoding"):
                continue
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _handle(self):
        global PROBED
        if self.path == "/ping":
            self._send(200, b"pong", "text/plain")
            return
        if ARGS.health_path and self.command == "GET" and self.path == ARGS.health_path:
            self._send(200, ARGS.health_body.encode())
            return

        length = int(self.headers.get("Content-Length") or 0)
        data = self.rfile.read(length) if length else b""
        rec = {
            "method": self.command,
            "path": self.path,
            "headers": dict(self.headers),
            "body": data.decode("utf-8", "replace"),
        }
        LOG.write(json.dumps(rec, ensure_ascii=False) + "\n")
        LOG.flush()

        if ARGS.probe_path and not PROBED and self.command == "GET" and self.headers.get("x-sign"):
            PROBED = True
            threading.Thread(target=probe, args=(dict(self.headers),), daemon=True).start()

        req = urllib.request.Request(ARGS.target.rstrip("/") + self.path, data=data, method=self.command)
        for k, v in self.headers.items():
            if k.lower() in HOP:
                continue
            req.add_header(k, v)
        try:
            r = urllib.request.urlopen(req, timeout=30)
            body, code, hdrs = r.read(), r.status, dict(r.headers)
        except urllib.error.HTTPError as e:
            body, code, hdrs = e.read(), e.code, dict(e.headers)
        except Exception as e:
            body, code, hdrs = json.dumps({"proxy_error": str(e)}).encode(), 502, {"Content-Type": "application/json"}
        self._send(code, body, hdrs.get("Content-Type", "application/json"), hdrs)

    do_GET = _handle
    do_POST = _handle
    do_PUT = _handle
    do_DELETE = _handle
    do_PATCH = _handle
    do_OPTIONS = _handle


def main():
    global ARGS, LOG
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8080)
    ap.add_argument("--target", required=True, help="real origin, e.g. http://1.2.3.4")
    ap.add_argument("--log", default="capture.jsonl")
    ap.add_argument("--health-path", default="")
    ap.add_argument("--health-body", default='{"code":0,"msg":"ok"}')
    ap.add_argument("--probe-path", default="")
    ap.add_argument("--probe-log", default="probe.jsonl")
    ARGS = ap.parse_args()
    LOG = open(ARGS.log, "a", buffering=1, encoding="utf-8")
    ThreadingHTTPServer(("0.0.0.0", ARGS.port), Handler).serve_forever()


if __name__ == "__main__":
    main()

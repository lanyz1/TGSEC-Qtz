#!/usr/bin/env python3
"""Logging reverse proxy for signed mobile API requests.

Usage:
    TARGET=http://origin.example PROXY_LOG=/tmp/app_proxy.log \
        python3 forward_proxy.py [port]

Point the app's debug API-address setting at http://<this-host>:<port>/v1.
Each request is written to PROXY_LOG as one JSON line and forwarded unchanged
to TARGET; the real response is returned to the app.
"""
import json
import os
import sys
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

TARGET = os.environ.get("TARGET", "http://127.0.0.1").rstrip("/")
LOG_PATH = os.environ.get("PROXY_LOG", "app_proxy.log")
PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8080
LOG = open(LOG_PATH, "a", buffering=1, encoding="utf-8")


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    def _handle(self):
        if self.path == "/ping":
            body = b"pong"
            self.send_response(200)
            self.send_header("Content-Type", "text/plain")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return

        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length) if length else b""
        LOG.write(
            json.dumps(
                {
                    "method": self.command,
                    "path": self.path,
                    "headers": dict(self.headers),
                    "body": body.decode("utf-8", "replace"),
                },
                ensure_ascii=False,
            )
            + "\n"
        )

        request = urllib.request.Request(TARGET + self.path, data=body, method=self.command)
        for key, value in self.headers.items():
            if key.lower() in {
                "host",
                "content-length",
                "connection",
                "accept-encoding",
                "transfer-encoding",
            }:
                continue
            request.add_header(key, value)

        try:
            response = urllib.request.urlopen(request, timeout=30)
            payload, status, headers = response.read(), response.status, dict(response.headers)
        except urllib.error.HTTPError as exc:
            payload, status, headers = exc.read(), exc.code, dict(exc.headers)
        except Exception as exc:  # connection refused, DNS, timeout
            payload = json.dumps({"proxy_error": str(exc)}).encode()
            status, headers = 502, {"Content-Type": "application/json"}

        self.send_response(status)
        for key, value in headers.items():
            if key.lower() in {"content-length", "transfer-encoding", "connection", "content-encoding"}:
                continue
            self.send_header(key, value)
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    do_GET = do_POST = do_PUT = do_PATCH = do_DELETE = do_OPTIONS = _handle


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()

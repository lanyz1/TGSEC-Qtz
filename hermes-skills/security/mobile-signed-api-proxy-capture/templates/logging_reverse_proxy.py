#!/usr/bin/env python3
"""JSONL-logging reverse proxy for capturing signed mobile API traffic.

Env:
  TARGET_BASE   real origin, e.g. http://1.2.3.4        (required)
  PORT          listen port, default 8080
  LOG_PATH      request JSONL, default proxy.jsonl
  RESP_PATH     response JSONL, default resp.jsonl
  HEALTH_PATH   path answered synthetically, default /v1/
  HEALTH_BODY   body for HEALTH_PATH, default {"code":0,"msg":"ok","data":{}}
  TARGET_HOST   optional Host header override for vhost origins
"""
import os, json, urllib.request, urllib.error
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

TARGET_BASE = os.environ['TARGET_BASE'].rstrip('/')
PORT = int(os.environ.get('PORT', '8080'))
LOG_PATH = os.environ.get('LOG_PATH', 'proxy.jsonl')
RESP_PATH = os.environ.get('RESP_PATH', 'resp.jsonl')
HEALTH_PATH = os.environ.get('HEALTH_PATH', '/v1/')
HEALTH_BODY = os.environ.get('HEALTH_BODY', '{"code":0,"msg":"ok","data":{}}').encode()
TARGET_HOST = os.environ.get('TARGET_HOST', '')
LOG = open(LOG_PATH, 'a', buffering=1)
RESP = open(RESP_PATH, 'a', buffering=1)
HOP = {'host', 'content-length', 'connection', 'accept-encoding', 'transfer-encoding'}


class Handler(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'

    def log_message(self, *args):
        pass

    def _send(self, code, body, ctype='application/json'):
        self.send_response(code)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _handle(self):
        if self.path == '/ping':
            return self._send(200, b'pong', 'text/plain')
        if self.command == 'GET' and self.path == HEALTH_PATH:
            LOG.write(json.dumps({'method': 'GET', 'path': self.path, 'synthetic': True}) + '\n')
            return self._send(200, HEALTH_BODY)

        n = int(self.headers.get('Content-Length') or 0)
        body = self.rfile.read(n) if n else b''
        LOG.write(json.dumps({
            'method': self.command, 'path': self.path,
            'headers': dict(self.headers), 'body': body.decode('utf-8', 'replace'),
        }, ensure_ascii=False) + '\n')

        req = urllib.request.Request(TARGET_BASE + self.path, data=body or None, method=self.command)
        for k, v in self.headers.items():
            if k.lower() in HOP:
                continue
            req.add_header(k, v)
        if TARGET_HOST:
            req.add_header('Host', TARGET_HOST)

        try:
            r = urllib.request.urlopen(req, timeout=25)
            code, resp, hdrs = r.status, r.read(), dict(r.headers)
        except urllib.error.HTTPError as e:
            code, resp, hdrs = e.code, e.read(), dict(e.headers)
        except Exception as e:
            code, resp, hdrs = 502, json.dumps({'proxy_error': str(e)}).encode(), {'Content-Type': 'application/json'}

        RESP.write(json.dumps({
            'method': self.command, 'path': self.path, 'code': code,
            'body': resp[:1000].decode('utf-8', 'replace'),
        }, ensure_ascii=False) + '\n')

        self.send_response(code)
        for k, v in hdrs.items():
            if k.lower() in ('content-length', 'transfer-encoding', 'connection', 'content-encoding'):
                continue
            self.send_header(k, v)
        self.send_header('Content-Length', str(len(resp)))
        self.end_headers()
        self.wfile.write(resp)

    do_GET = do_POST = do_PUT = do_DELETE = do_PATCH = do_OPTIONS = _handle


if __name__ == '__main__':
    ThreadingHTTPServer(('0.0.0.0', PORT), Handler).serve_forever()

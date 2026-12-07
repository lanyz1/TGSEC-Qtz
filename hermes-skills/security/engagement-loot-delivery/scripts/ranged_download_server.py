#!/usr/bin/env python3
"""单文件 Range 下载服务（交付包 → 下载链接）

用法:
    python3 ranged_download_server.py <文件路径> [端口=18888] [令牌]

- 只发布这一个文件；其他路径一律 404，目录列表关闭。
- 随机口令路径 /d/<令牌>/<任意名>；令牌默认随机生成并打印。
- 支持 Range 断点续传（206 + Content-Range），用户可用 `curl -C - -O <链接>` 续传。
- 访问日志：/root/dl_access.log（客户端 IP / 路径 / 状态 / 字节 / Range）。

停止：`ss -lptn | grep <端口>` 拿真身 PID → `kill <pid>`（后台包装可能留子进程，
杀包装 PID 后端口仍被占）。交付完成后必须停服务并作废令牌。
"""
import http.server
import os
import secrets
import socketserver
import sys
import urllib.parse
import datetime

FILE = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else ""
PORT = int(sys.argv[2]) if len(sys.argv) > 2 else 18888
TOKEN = sys.argv[3] if len(sys.argv) > 3 else secrets.token_urlsafe(16)
LOG = "/root/dl_access.log"
ASCII_FALLBACK = "payload.zip"  # 非 ASCII 文件名必须留一个 ASCII 回落名

if not FILE or not os.path.isfile(FILE):
    sys.exit("用法: ranged_download_server.py <文件路径> [端口] [令牌]")


class Handler(http.server.BaseHTTPRequestHandler):
    server_version = "nginx"  # 不暴露 python
    sys_version = ""

    def _authorized(self):
        return self.path.startswith("/d/%s/" % TOKEN)

    def _log(self, code, sent=0):
        try:
            with open(LOG, "a") as f:
                f.write("%s\t%s\t%s\t%s\t%s\t%s\t%s\n" % (
                    datetime.datetime.now().isoformat(timespec="seconds"),
                    self.client_address[0], self.command, self.path, code, sent,
                    self.headers.get("Range", "-")))
        except Exception:
            pass

    def _serve(self, head_only=False):
        size = os.path.getsize(FILE)
        start, end, code = 0, size - 1, 200
        rng = self.headers.get("Range", "")
        if rng.startswith("bytes="):
            try:
                a, _, b = rng[6:].partition("-")
                start = int(a) if a else 0
                end = int(b) if b else size - 1
            except ValueError:
                start, end, code = 0, size - 1, 200
            else:
                if start >= size:
                    self.send_response(416)
                    self.send_header("Content-Range", "bytes */%d" % size)
                    self.end_headers()
                    return 0
                code = 206
        length = end - start + 1
        self.send_response(code)
        self.send_header("Content-Type", "application/octet-stream")
        # 非 ASCII 文件名只能走 RFC 5987；直接塞进 filename= 会 UnicodeEncodeError
        self.send_header("Content-Disposition",
                         'attachment; filename="%s"; filename*=UTF-8\'\'%s'
                         % (ASCII_FALLBACK,
                            urllib.parse.quote(os.path.basename(FILE))))
        self.send_header("Content-Length", str(length))
        self.send_header("Accept-Ranges", "bytes")
        if code == 206:
            self.send_header("Content-Range", "bytes %d-%d/%d" % (start, end, size))
        self.end_headers()
        if head_only:
            return 0
        sent = 0
        with open(FILE, "rb") as f:
            f.seek(start)
            left = length
            while left > 0:
                buf = f.read(min(1 << 20, left))
                if not buf:
                    break
                try:
                    self.wfile.write(buf)
                except Exception:
                    break
                sent += len(buf)
                left -= len(buf)
        return sent

    def do_GET(self):
        if self._authorized():
            n = self._serve()
            self._log(206 if self.headers.get("Range") else 200, n)
        else:
            self._log(404)
            self.send_error(404)

    def do_HEAD(self):
        if self._authorized():
            self._serve(head_only=True)
            self._log(200, 0)
        else:
            self._log(404)
            self.send_error(404)

    def log_message(self, *a):
        pass


class Server(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


with Server(("0.0.0.0", PORT), Handler) as httpd:
    print("serving %s on 0.0.0.0:%d  path=/d/%s/  size=%d"
          % (FILE, PORT, TOKEN, os.path.getsize(FILE)), flush=True)
    httpd.serve_forever()

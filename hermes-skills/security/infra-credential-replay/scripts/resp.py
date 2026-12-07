#!/usr/bin/env python3
"""纯 socket RESP 客户端。目标机没有 redis-cli / redis-py 时用。

用法:
    python3 resp.py <host> <port> [password] [pattern ...]

例:
    python3 resp.py 10.0.0.5 16379 'S3cret#p@ss' 'remote_ops_request.*'
    python3 resp.py 127.0.0.1 6379            # 无口令,只 PING + DBSIZE

支持: AUTH / PING / DBSIZE / GET / KEYS / SCAN 分页 / PUBSUB CHANNELS
本脚本只发送**只读**命令,不会写/删任何键。
"""
import socket
import sys


class Resp:
    def __init__(self, host, port, timeout=10.0):
        self.sock = socket.create_connection((host, int(port)), timeout)
        self.sock.settimeout(timeout)
        self.buf = b""

    def _fill(self):
        chunk = self.sock.recv(262144)
        if not chunk:
            raise EOFError("connection closed by peer")
        self.buf += chunk

    def _line(self):
        while b"\r\n" not in self.buf:
            self._fill()
        line, self.buf = self.buf.split(b"\r\n", 1)
        return line

    def _read(self):
        line = self._line()
        kind, rest = line[:1], line[1:]
        if kind in (b"+", b"-"):
            return rest.decode("utf-8", "replace")
        if kind == b":":
            return int(rest)
        if kind == b"$":
            n = int(rest)
            if n == -1:
                return None
            while len(self.buf) < n + 2:
                self._fill()
            data, self.buf = self.buf[:n], self.buf[n + 2:]
            return data.decode("utf-8", "replace")
        if kind == b"*":
            n = int(rest)
            if n == -1:
                return None
            return [self._read() for _ in range(n)]
        return line.decode("utf-8", "replace")

    def cmd(self, *args):
        out = b"*%d\r\n" % len(args)
        for arg in args:
            raw = arg if isinstance(arg, bytes) else str(arg).encode()
            out += b"$%d\r\n%s\r\n" % (len(raw), raw)
        self.sock.sendall(out)
        return self._read()

    def close(self):
        try:
            self.sock.close()
        except OSError:
            pass


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        return 1
    host, port = sys.argv[1], sys.argv[2]
    rest = sys.argv[3:]
    password = None
    patterns = []
    for item in rest:
        # 第一个看起来不像 glob 的参数当作口令
        if password is None and not any(c in item for c in "*?["):
            password = item
        else:
            patterns.append(item)

    r = Resp(host, port)
    try:
        if password:
            print("AUTH:", r.cmd("AUTH", password))
        print("PING:", r.cmd("PING"))
        print("DBSIZE:", r.cmd("DBSIZE"))
        try:
            print("PUBSUB CHANNELS:", r.cmd("PUBSUB", "CHANNELS"))
        except Exception as exc:  # noqa: BLE001
            print("PUBSUB CHANNELS: <err>", exc)

        for pattern in patterns:
            print("=== pattern:", pattern)
            cursor = "0"
            matched = 0
            while True:
                cursor, keys = r.cmd("SCAN", cursor, "MATCH", pattern, "COUNT", 2000)
                for key in keys or []:
                    print(" ", key)
                    matched += 1
                if str(cursor) == "0":
                    break
            print("  total:", matched)
    finally:
        r.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())

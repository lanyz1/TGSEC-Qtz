#!/usr/bin/env python3
"""Verify each Tor instance actually rotates its exit IP on NEWNYM.

Usage:
    python3 verify_rotation.py 9060 9061 9062 ...

Assumes isolated instances at /tmp/torinst<N>/ with SocksPort=port,
ControlPort=port+100, CookieAuthentication 1. Adjust INSTANCES below for
different layouts. Exit code 1 if any instance fails to rotate.
"""
import os
import socket
import sys
import time

import requests


def exit_ip(socks_port: int) -> str:
    proxies = {
        "http": f"socks5h://127.0.0.1:{socks_port}",
        "https": f"socks5h://127.0.0.1:{socks_port}",
    }
    try:
        return requests.get("https://api.ipify.org", proxies=proxies, timeout=20).text.strip()
    except Exception as exc:  # noqa: BLE001 - report as data
        return f"ERR:{type(exc).__name__}"


def newnym(ctrl_port: int, cookie_path: str) -> str:
    try:
        cookie = open(cookie_path, "rb").read().hex()
        s = socket.create_connection(("127.0.0.1", ctrl_port), timeout=8)
        s.sendall(f"AUTHENTICATE {cookie}\r\nSIGNAL NEWNYM\r\nQUIT\r\n".encode())
        reply = s.recv(256).decode(errors="replace").strip()
        s.close()
        return reply
    except Exception as exc:  # noqa: BLE001
        return f"ERR:{type(exc).__name__}"


def instance_paths(port: int) -> str:
    """Map 9060-9065 -> /tmp/torinst0..5, 9070-9079 -> /tmp/torinst10..19."""
    idx = port - 9060 if 9060 <= port <= 9065 else value_fallback(port)
    return f"/tmp/torinst{idx}/control_auth_cookie"


def value_fallback(port: int) -> int:
    return 10 + (port - 9070) if 9070 <= port <= 9079 else 0


def main() -> int:
    ports = [int(p) for p in sys.argv[1:]] or [9060 + i for i in range(6)]
    failed = 0
    for port in ports:
        ctrl = port + 100
        cookie = instance_paths(port)
        if not os.path.exists(cookie):
            print(f"port {port}: cookie missing ({cookie}) -> SKIP/FAIL")
            failed += 1
            continue
        before = exit_ip(port)
        reply = newnym(ctrl, cookie)
        time.sleep(6)
        after = exit_ip(port)
        ok = before != after and not before.startswith("ERR") and not after.startswith("ERR")
        print(f"port {port}: {before} -> {after} changed={ok} ctrl={reply[:60]}")
        failed += 0 if ok else 1
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())

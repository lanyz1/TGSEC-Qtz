#!/usr/bin/env python3
"""Cookie-authenticated Tor NEWNYM + exit-IP change verification.

Usage: rotate_verify.py <socks_port> <ctrl_port> <control_auth_cookie> [wait_s]
Exit 0 = exit IP changed (rotation works). Exit 1 = unchanged / auth failed.
"""
import socket
import sys
import time

import requests


def newnym(ctrl_port: int, cookie_path: str) -> str:
    cookie = open(cookie_path, "rb").read().hex()
    s = socket.create_connection(("127.0.0.1", ctrl_port), timeout=8)
    s.sendall(f"AUTHENTICATE {cookie}\r\nSIGNAL NEWNYM\r\nQUIT\r\n".encode())
    reply = b""
    try:
        reply = s.recv(512)
    except Exception:
        pass
    finally:
        s.close()
    return reply.decode(errors="replace")


def exit_ip(socks_port: int) -> str:
    proxies = {"http": f"socks5h://127.0.0.1:{socks_port}", "https": f"socks5h://127.0.0.1:{socks_port}"}
    try:
        return requests.get("https://api.ipify.org", proxies=proxies, timeout=20).text.strip()
    except Exception as exc:
        return f"ERR:{type(exc).__name__}"


def main() -> int:
    socks_port, ctrl_port, cookie_path = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]
    wait_s = float(sys.argv[4]) if len(sys.argv) > 4 else 5.0
    before = exit_ip(socks_port)
    reply = newnym(ctrl_port, cookie_path)
    ok_auth = "250" in reply
    time.sleep(wait_s)
    after = exit_ip(socks_port)
    changed = before != after and not before.startswith("ERR") and not after.startswith("ERR")
    print(f"auth={'OK' if ok_auth else 'FAIL'} before={before} after={after} changed={changed}")
    if not ok_auth:
        print("control auth failed - check CookieAuthentication and the cookie path")
        return 1
    return 0 if changed else 1


if __name__ == "__main__":
    sys.exit(main())

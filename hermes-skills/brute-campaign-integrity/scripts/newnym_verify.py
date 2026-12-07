#!/usr/bin/env python3
"""Prove Tor per-request NEWNYM actually rotates the exit.

Usage:
  newnym_verify.py <socks_port> <ctrl_port> <control_auth_cookie_path> [ip_echo_url]

Exit 0 = cookie auth accepted and exit IP changed.
Exit 1 = auth/NEWNYM rejected or exit unchanged (rotation is broken; do not
         spend a dictionary until this passes).

The classic failure: a tor instance with `CookieAuthentication 1` rejects a
bare `AUTHENTICATE`, and `SIGNAL NEWNYM` is then silently ignored, so every
request rides one exit. After the target's per-IP window trips, 100% of
"attempts" return the lock message and zero passwords are checked.
"""
import socket
import subprocess
import sys
import time


def exit_ip(socks_port: str, url: str) -> str:
    r = subprocess.run(
        ["curl", "-sS", "--max-time", "20", "--socks5-hostname", f"127.0.0.1:{socks_port}", url],
        capture_output=True, text=True)
    out = r.stdout.strip()
    return out if out else f"ERR:{r.returncode}:{r.stderr.strip()[:80]}"


def newnym(ctrl_port: str, cookie_path: str) -> str:
    cookie = open(cookie_path, "rb").read().hex()
    s = socket.create_connection(("127.0.0.1", int(ctrl_port)), timeout=10)
    s.sendall(f"AUTHENTICATE {cookie}\r\nSIGNAL NEWNYM\r\nQUIT\r\n".encode())
    resp = s.recv(512).decode(errors="replace")
    s.close()
    return resp


def main() -> None:
    if len(sys.argv) < 4:
        print(__doc__)
        sys.exit(2)
    socks_port, ctrl_port, cookie_path = sys.argv[1:4]
    url = sys.argv[4] if len(sys.argv) > 4 else "https://api.ipify.org"

    before = exit_ip(socks_port, url)
    resp = newnym(ctrl_port, cookie_path)
    if "250 OK" not in resp:
        print("AUTH/NEWNYM REJECTED:", resp.strip())
        sys.exit(1)
    time.sleep(6)  # let the new circuit establish
    after = exit_ip(socks_port, url)
    print(f"before={before}\nafter={after}")
    if before.startswith("ERR") or after.startswith("ERR") or before == after:
        print("VERDICT: ROTATION NOT WORKING")
        sys.exit(1)
    print("VERDICT: OK")


if __name__ == "__main__":
    main()

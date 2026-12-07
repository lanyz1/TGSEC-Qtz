#!/usr/bin/env python3
"""Unauthenticated SMTP probe: catch-all detection + optional DSN request.

Answers two questions in one run:
  1. Is the domain catch-all? (every RCPT returns 250 => recipient enumeration dead)
  2. If --dsn is set, does the server accept a NOTIFY=SUCCESS message (delivery proof)?

Usage:
  python3 smtp_catchall_dsn.py --host 1.2.3.4 --port 25 \
      --sender me@example.org --rcpt laozhou@dom --rcpt random9911@dom \
      [--socks 127.0.0.1:1080] [--dsn] [--timeout 15]

Notes:
  * --port 465 wraps in TLS (SMTPS); 25/587 use plaintext (STARTTLS not used here).
  * Sender must be a domain with a valid MX. A nullMX sender (example.com) makes
    every RCPT fail 550 5.7.27 and looks exactly like "all users missing".
  * --dsn adds NOTIFY=SUCCESS,FAILURE,DELAY and sends a 1-line body; the DSN then
    arrives at --sender. "alias expanded" without "relayed to" means the alias
    resolves locally; a relay/Received chain names an external landing domain.
  * Exit 0 = dialogue completed (read the printed verdicts), 2 = cannot connect.
"""
import argparse
import socket
import ssl
import sys


def rd(sock, timeout):
    sock.settimeout(timeout)
    data = b""
    while True:
        chunk = sock.recv(2048)
        if not chunk:
            break
        data += chunk
        lines = data.split(b"\r\n")
        if len(lines) >= 2 and len(lines[-2]) >= 4 and lines[-2][3:4] == b" ":
            break
        if len(lines) == 2 and len(lines[0]) >= 4 and lines[0][3:4] == b" ":
            break
    return data.decode(errors="replace").strip()


def connect(args):
    if args.socks:
        import socks  # PySocks
        h, p = args.socks.split(":")
        s = socks.socksocket()
        s.set_proxy(socks.SOCKS5, h, int(p), rdns=True)
        s.settimeout(args.timeout)
        s.connect((args.host, args.port))
    else:
        s = socket.create_connection((args.host, args.port), timeout=args.timeout)
    if args.port == 465:
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        s = ctx.wrap_socket(s, server_hostname=args.host)
    return s


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", required=True)
    ap.add_argument("--port", type=int, default=25)
    ap.add_argument("--sender", required=True, help="envelope sender on a domain WITH a valid MX")
    ap.add_argument("--rcpt", action="append", required=True, help="repeatable recipient to test")
    ap.add_argument("--socks", help="SOCKS5 proxy host:port (for ports your egress cannot reach)")
    ap.add_argument("--dsn", action="store_true", help="request NOTIFY=SUCCESS and send a body")
    ap.add_argument("--timeout", type=float, default=15)
    args = ap.parse_args()

    try:
        s = connect(args)
    except Exception as e:
        print(f"CONNECT-FAIL {type(e).__name__}: {e}", file=sys.stderr)
        return 2

    try:
        banner = rd(s, args.timeout)
        print(f"banner: {banner}")
        s.sendall(b"EHLO probe.local\r\n")
        ehlo = rd(s, args.timeout)
        print("ehlo: " + ehlo.replace("\r\n", " | "))
        if "AUTH" in ehlo.upper() and args.port != 25:
            print("note: AUTH offered on this port; unauthenticated enumeration needs port 25")

        s.sendall(f"MAIL FROM:<{args.sender}> RET=HDRS\r\n".encode())
        mail = rd(s, args.timeout)
        print(f"MAIL FROM: {mail}")
        if not mail.startswith("250"):
            print("verdict: sender rejected -> try another sender domain (nullMX / SPF -all are the usual causes)")
            return 0

        accepted = []
        for rcpt in args.rcpt:
            flags = " NOTIFY=SUCCESS,FAILURE,DELAY" if args.dsn else ""
            s.sendall(f"RCPT TO:<{rcpt}>{flags}\r\n".encode())
            r = rd(s, args.timeout)
            print(f"RCPT {rcpt}: {r}")
            if r.startswith("250"):
                accepted.append(rcpt)
            if args.dsn:
                # state resets after each accepted RCPT only if we later DATA; re-issue MAIL
                s.sendall(b"RSET\r\n")
                rd(s, args.timeout)
                s.sendall(f"MAIL FROM:<{args.sender}> RET=HDRS\r\n".encode())
                rd(s, args.timeout)

        if len(args.rcpt) >= 3 and len(accepted) == len(args.rcpt):
            print("verdict: ALL recipients accepted -> catch-all domain; RCPT enumeration is dead")
        elif accepted:
            print(f"verdict: {len(accepted)}/{len(args.rcpt)} accepted -> compare accepted vs rejected")
        else:
            print("verdict: no recipient accepted")

        if args.dsn and accepted:
            s.sendall(f"MAIL FROM:<{args.sender}> RET=HDRS\r\n".encode())
            rd(s, args.timeout)
            s.sendall(f"RCPT TO:<{accepted[0]}> NOTIFY=SUCCESS,FAILURE,DELAY\r\n".encode())
            r = rd(s, args.timeout)
            if r.startswith("250"):
                s.sendall(b"DATA\r\n")
                if rd(s, args.timeout).startswith("354"):
                    body = (
                        f"From: probe <{args.sender}>\r\nTo: <{accepted[0]}>\r\n"
                        "Subject: route check\r\nMessage-ID: <probe@probe.local>\r\n"
                        "MIME-Version: 1.0\r\nContent-Type: text/plain\r\n\r\nroute check\r\n.\r\n"
                    )
                    s.sendall(body.encode())
                    print("DATA: " + rd(s, 30))
                    print("note: DSN will arrive at the --sender mailbox; 'alias expanded' = local, 'relayed to' = external")
        s.sendall(b"QUIT\r\n")
    finally:
        try:
            s.close()
        except Exception:
            pass
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""Vhost matrix against one origin IP.

Usage: python3 vhost_matrix.py <origin_ip> <host1> [host2 ...] [--http]
Prints: host  scheme  status  bytes  title
"""
import ssl
import sys
import urllib.request

ctx = ssl.create_default_context()
ctx.check_hostname = False
ctx.verify_mode = ssl.CERT_NONE


def probe(ip, host, scheme):
    url = f'{scheme}://{ip}/'
    req = urllib.request.Request(url, headers={'Host': host, 'User-Agent': 'Mozilla/5.0'})
    try:
        with urllib.request.urlopen(req, timeout=8, context=ctx) as r:
            body = r.read(4000)
            title = ''
            low = body.lower()
            i = low.find(b'<title>')
            if i >= 0:
                j = low.find(b'</title>', i)
                title = body[i + 7:j if j > 0 else i + 60].decode('utf-8', 'replace').strip()
            return r.status, len(body), title
    except Exception as e:
        return 0, 0, str(e)[:60]


def main():
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    scheme = 'http' if '--http' in sys.argv else 'https'
    if len(args) < 1:
        print(__doc__)
        return 1
    ip, hosts = args[0], args[1:] or ['localhost', '127.0.0.1']
    for h in hosts:
        st, n, t = probe(ip, h, scheme)
        print(f'{h:<32} {scheme:<5} {st:>4} {n:>7}  {t}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())

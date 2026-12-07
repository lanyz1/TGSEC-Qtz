#!/usr/bin/env python3
"""Decrypt CryptoJS/OpenSSL 'Salted__' blobs (EVP_BytesToKey MD5 + AES-CBC).

Usage:
  python3 decrypt_salted.py '<base64_or_json_body>' '<passphrase>'
  python3 decrypt_salted.py --file /tmp/resp.body --pass 'KEFU_...'
  cat body.json | python3 decrypt_salted.py -p 'KEFU_...' -
"""
import sys, json, base64, hashlib, argparse

from Crypto.Cipher import AES


def evp(pw: bytes, salt: bytes):
    d = b''
    p = b''
    while len(d) < 48:
        p = hashlib.md5(p + pw + salt).digest()
        d += p
    return d[:32], d[32:48]


def extract(blob: str) -> str:
    blob = blob.strip()
    if blob.startswith('{'):
        try:
            j = json.loads(blob)
            for k in ('data', 'body', 'content', 'result'):
                v = j.get(k)
                if isinstance(v, str) and len(v) > 16:
                    return v
        except Exception:
            pass
    return blob


def decrypt(s: str, pw: bytes) -> str:
    s = ''.join(c for c in s if c in 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/=')
    raw = base64.b64decode(s + '=' * (-len(s) % 4))
    if raw[:8] != b'Salted__':
        raise ValueError('not a Salted__ blob (prefix %r)' % raw[:8])
    key, iv = evp(pw, raw[8:16])
    pt = AES.new(key, AES.MODE_CBC, iv).decrypt(raw[16:])
    cands = []
    if pt and 1 <= pt[-1] <= 16:
        cands.append(pt[:-pt[-1]])
    cands += [pt.rstrip(b'\x00'), pt]
    for c in cands:
        try:
            return c.decode('utf8')
        except Exception:
            continue
    return pt.decode('utf8', 'replace')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('blob', nargs='?')
    ap.add_argument('-p', '--passphrase', required=True)
    ap.add_argument('-f', '--file')
    a = ap.parse_args()
    if a.file:
        src = open(a.file, encoding='utf8').read()
    elif a.blob and a.blob != '-':
        src = a.blob
    else:
        src = sys.stdin.read()
    try:
        print(decrypt(extract(src), a.passphrase.encode()))
    except Exception as e:
        print('FAIL %s: %s' % (type(e).__name__, e), file=sys.stderr)
        sys.exit(1)


if __name__ == '__main__':
    main()

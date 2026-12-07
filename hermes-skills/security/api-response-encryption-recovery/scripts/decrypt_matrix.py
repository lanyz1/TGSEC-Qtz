#!/usr/bin/env python3
"""Decrypt matrix prober for opaque API responses.

Usage:
  python3 decrypt_matrix.py <body-file-or-b64-string> KEY [KEY ...]

Tries base64 and hex decoding, AES/3DES with ECB/CBC/CFB/OFB/CTR,
and several IV derivations. Scores each candidate plaintext by how many
JSON-ish markers it contains. Prints ranked winners with a preview.

Requires: pycryptodome   (pip install pycryptodome)
"""
import base64
import binascii
import hashlib
import re
import sys

from Crypto.Cipher import AES, DES3
from Crypto.Util.Padding import unpad

MARKERS = [b'{"', b'"ok"', b'"result"', b'"message"', b'"data"', b'"code"', b'"success"', b'"detail"']


def score(pt):
    return sum(1 for m in MARKERS if m in pt)


def candidates(raw):
    out = []
    s = raw.strip()
    if s.startswith('"') and s.endswith('"'):
        s = s[1:-1]
    s = s.replace('\\n', '').replace('\n', '').replace(' ', '')
    b64 = re.sub(r'[^A-Za-z0-9+/=]', '', s)
    if b64:
        try:
            out.append(('base64', base64.b64decode(b64 + '=' * (-len(b64) % 4), validate=False)))
        except (binascii.Error, ValueError):
            pass
    hexs = re.sub(r'[^0-9a-fA-F]', '', s)
    if len(hexs) >= 32 and len(hexs) % 2 == 0:
        try:
            out.append(('hex', bytes.fromhex(hexs)))
        except ValueError:
            pass
    return out


def key_variants(k):
    b = k.encode() if isinstance(k, str) else k
    v = [('raw', b)]
    if len(b) == 32 and re.fullmatch(r'[0-9a-fA-F]{32}', b.decode(errors='ignore')):
        v.append(('hex', bytes.fromhex(b.decode())))
    v.append(('md5', hashlib.md5(b).digest()))
    v.append(('sha256-16', hashlib.sha256(b).digest()[:16]))
    return [(n, x) for n, x in v if len(x) in (16, 24, 32)]


def iv_variants(key):
    return [('zero', b'\x00' * 16), ('key16', (key + b'\x00' * 16)[:16])]


def try_aes(ct, key, name):
    hits = []
    for mode_name, mode in (('ECB', AES.MODE_ECB), ('CBC', AES.MODE_CBC),
                            ('CFB', AES.MODE_CFB), ('OFB', AES.MODE_OFB),
                            ('CTR', AES.MODE_CTR)):
        ivs = [('none', None)] if mode_name == 'ECB' else iv_variants(key)
        for ivn, iv in ivs:
            try:
                if mode_name == 'ECB':
                    c = AES.new(key, mode)
                elif mode_name == 'CTR':
                    c = AES.new(key, mode, nonce=b'\x00' * 8, initial_value=0)
                else:
                    c = AES.new(key, mode, iv=iv)
                body = ct[:len(ct) - (len(ct) % 16)] if mode_name == 'ECB' else ct
                pt = c.decrypt(body)
            except (ValueError, TypeError):
                continue
            for uname, cand in (('pkcs7', None), ('raw', pt)):
                if cand is None:
                    try:
                        patched = pt + b'\x00' * (-len(pt) % 16)
                        cand = unpad(patched, 16)
                    except ValueError:
                        continue
                sc = score(cand)
                if sc:
                    hits.append((sc, f'{name}/{mode_name}/iv={ivn}/{uname}', cand))
    return hits


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        return 1
    arg = sys.argv[1]
    try:
        raw = open(arg, 'rb').read().decode('utf-8', 'replace')
    except OSError:
        raw = arg
    blobs = candidates(raw)
    if not blobs:
        print('[-] no base64/hex candidate decoded')
        return 1
    keys = sys.argv[2:]
    results = []
    for bname, ct in blobs:
        print(f'[*] {bname}: {len(ct)} bytes (mod16={len(ct) % 16})')
        for k in keys:
            for kn, kb in key_variants(k):
                if len(kb) == 24:
                    try:
                        for mn, mode in (('ECB', DES3.MODE_ECB), ('CBC', DES3.MODE_CBC)):
                            c = DES3.new(kb, mode) if mode == DES3.MODE_ECB else DES3.new(kb, mode, iv=b'\x00' * 8)
                            pt = c.decrypt(ct[:len(ct) - len(ct) % 8])
                            if score(pt):
                                results.append((score(pt), f'{bname}/{kn}/3DES-{mn}', pt))
                    except ValueError:
                        pass
                    continue
                results.extend(try_aes(ct, kb, f'{bname}/{kn}'))
    if not results:
        print('[-] no candidate scored. Next moves: re-capture raw body, add more key literals, try request-body key.')
        return 2
    results.sort(key=lambda r: -r[0])
    print('\n=== ranked ===')
    seen = set()
    for sc, label, pt in results[:12]:
        h = hashlib.md5(pt).hexdigest()[:8]
        if h in seen:
            continue
        seen.add(h)
        print(f'[{sc}] {label}  len={len(pt)}  md5={h}')
        print('      ' + repr(pt[:260]))
    return 0


if __name__ == '__main__':
    sys.exit(main())

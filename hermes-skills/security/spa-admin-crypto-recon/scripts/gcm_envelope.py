#!/usr/bin/env python3
"""AES-256-GCM 信封 dec/enc —— base64( 12B IV || ciphertext || 16B tag )

用法:
  python3 gcm_envelope.py dec <key> <b64-string | @file>
  python3 gcm_envelope.py enc <key> '<plaintext>'

key 取值自动识别: 64 hex -> hex; 44 base64 -> b64; 32 字符 ASCII -> raw; 32 字节数组逗号串 -> bytes
可选: --ivlen 16  (默认 12，失败会自动再试 16)
"""
import base64, binascii, json, sys

try:
    from Crypto.Cipher import AES
except ImportError:
    sys.exit("pip install pycryptodome")


def parse_key(s):
    s = s.strip()
    if s.startswith('['):  # [170,47,244,...]
        nums = [int(x) for x in s.strip('[]').replace(' ', '').split(',') if x != '']
        return bytes(nums)
    if len(s) == 64:
        try:
            return bytes.fromhex(s)
        except ValueError:
            pass
    if s.endswith('=') or any(c in s for c in '+/'):
        try:
            b = base64.b64decode(s + '=' * ((4 - len(s) % 4) % 4))
            if len(b) in (16, 24, 32):
                return b
        except Exception:
            pass
    return s.encode()[:32]


def b64d(s):
    s = s.strip().strip('"').replace('-', '+').replace('_', '/')
    return base64.b64decode(s + '=' * ((4 - len(s) % 4) % 4))


def dec(key, payload, ivlen=None):
    raw = b64d(payload) if isinstance(payload, str) else payload
    trials = [ivlen] if ivlen else [12, 16]
    last = None
    for ivl in trials:
        if len(raw) < ivl + 16:
            last = ValueError(f"blob {len(raw)}B too short for iv={ivl}")
            continue
        iv, ct, tag = raw[:ivl], raw[ivl:-16], raw[-16:]
        try:
            return AES.new(key, AES.MODE_GCM, nonce=iv).decrypt_and_verify(ct, tag)
        except Exception as e:
            last = e
    raise last


def enc(key, pt):
    import os
    iv = os.urandom(12)
    c = AES.new(key, AES.MODE_GCM, nonce=iv)
    ct, tag = c.encrypt_and_digest(pt.encode() if isinstance(pt, str) else pt)
    return base64.b64encode(iv + ct + tag).decode()


if __name__ == '__main__':
    if len(sys.argv) < 4:
        print(__doc__); sys.exit(1)
    mode, key = sys.argv[1], parse_key(sys.argv[2])
    arg = sys.argv[3]
    if len(sys.argv) > 4 and sys.argv[4] == '--ivlen':
        pass
    print(f"key={key.hex()} ({len(key)}B)", file=sys.stderr)
    if mode == 'dec':
        payload = open(arg[1:]).read() if arg.startswith('@') else arg
        pt = dec(key, payload)
        try:
            print(json.dumps(json.loads(pt), ensure_ascii=False, indent=1))
        except Exception:
            print(pt.decode('utf8', 'replace'))
    elif mode == 'enc':
        print(enc(key, arg))
    else:
        print(__doc__)

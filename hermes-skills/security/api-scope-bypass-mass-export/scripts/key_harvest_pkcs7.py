#!/usr/bin/env python3
"""AES 密钥收割器 — 从二进制/strings 包里找出解密远程配置的 key。

场景：Flutter(libapp.so) / RN / 加固包的「远程配置 .js」是 base64 的 AES 密文，
key/IV 就硬编码在自己的字符串池里。暴力穷举池子比猜字典快 10 倍。

用法：
  python3 key_harvest_pkcs7.py strings.txt cipher.b64 [--iv 0123456789abcdef]
  python3 key_harvest_pkcs7.py libapp.so cipher.b64 --binary

判据：PKCS7 padding 合法（末字节 1..16 且尾部 n 字节全等于 n）+ 明文可打印率高。
命中后自动尝试：CBC(iv 给定/全零) 与 ECB。IV 猜错只会坏第一个 16B 块，不影响判定。
依赖：pip install pycryptodome
"""
import sys, re, base64, argparse
from Crypto.Cipher import AES
from Crypto.Util.Padding import unpad

PRINTABLE = set(bytes(range(32, 127)) + b"\n\r\t")


def candidates(data: bytes):
    """从任意字节流里抽 16/24/32 字符的候选 key（可打印串 + hex 串解码）。"""
    seen = set()
    for m in re.finditer(rb"[\x20-\x7e]{16,64}", data):
        s = m.group().decode("latin-1")
        for n in (16, 24, 32):
            for i in range(0, max(1, len(s) - n + 1)):
                k = s[i:i + n]
                if n == 16 and re.fullmatch(r"[0-9a-fA-F]{32}", k):
                    try:
                        seen.add(bytes.fromhex(k))
                    except ValueError:
                        pass
                seen.add(k.encode("latin-1"))
    return seen


def printable_ratio(b: bytes) -> float:
    if not b:
        return 0.0
    return sum(1 for c in b if c in PRINTABLE) / len(b)


def score(pt: bytes):
    """PKCS7 合法 + 可打印 = 真命中。"""
    try:
        raw = unpad(pt, 16)
    except ValueError:
        return None
    r = printable_ratio(raw)
    return raw if r > 0.85 else None


def try_key(key: bytes, ct: bytes, ivs):
    for iv in ivs:
        try:
            out = score(AES.new(key, AES.MODE_CBC, iv).decrypt(ct))
            if out:
                return f"CBC iv={iv!r}", out
        except Exception:
            pass
    try:
        out = score(AES.new(key, AES.MODE_ECB).decrypt(ct))
        if out:
            return "ECB", out
    except Exception:
        pass
    return None, None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("source", help="strings 输出或二进制本体")
    ap.add_argument("cipher", help="密文文件（base64 或 raw）")
    ap.add_argument("--iv", action="append", default=[], help="已知/候选 IV（可多次）")
    ap.add_argument("--binary", action="store_true", help="source 是二进制，直接读字节")
    a = ap.parse_args()

    data = open(a.source, "rb").read()
    blob = open(a.cipher, "rb").read().strip()
    try:
        ct = base64.b64decode(blob, validate=True)
    except Exception:
        ct = blob

    ivs = [b"\x00" * 16]
    for v in a.iv:
        b = v.encode()
        ivs.insert(0, (b + b"\x00" * 16)[:16])

    keys = candidates(data)
    print(f"[+] 候选 key: {len(keys)}  ct={len(ct)}B", file=sys.stderr)
    hits = 0
    for k in keys:
        mode, pt = try_key(k, ct, ivs)
        if pt:
            hits += 1
            print(f"\n=== HIT key={k!r} mode={mode} ===")
            print(pt.decode("utf-8", "replace")[:800])
    print(f"\n[+] 命中 {hits} 个", file=sys.stderr)


if __name__ == "__main__":
    main()

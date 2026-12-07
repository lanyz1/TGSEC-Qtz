#!/usr/bin/env python3
"""Identify a password hash scheme from one known plaintext pair.

  python3 hash_scheme_sweep.py \
      --plaintext 'abc123456' \
      --hash '8f1Mvxb6dXKSx9zn09dBlRIh8b3FebbvRSGrJafEnwg=' \
      --salt 'AgFXDJydhsVi8QDqm+f4LA=='

Prints every candidate scheme that reproduces the target. Verify the winner
on a second account before trusting it.
"""
import argparse
import base64
import binascii
import hashlib
import hmac

ITERATIONS = [1, 10, 100, 1000, 1024, 4096, 10000, 16384, 65536, 100000]
DIGESTS = ["md5", "sha1", "sha256", "sha512"]


def decode(value):
    """Accept base64, hex or raw; return bytes."""
    if not value:
        return b""
    value = value.strip()
    for fn in (base64.b64decode, binascii.unhexlify):
        try:
            out = fn(value)
            if out:
                return out
        except Exception:
            pass
    return value.encode()


def candidates(pw, salt, salt_forms):
    for algo in DIGESTS:
        yield f"{algo}(pw)", hashlib.new(algo, pw).digest()
    for algo in DIGESTS:
        for label, s in salt_forms:
            if not s:
                continue
            yield f"{algo}(pw+{label}salt)", hashlib.new(algo, pw + s).digest()
            yield f"{algo}({label}salt+pw)", hashlib.new(algo, s + pw).digest()
            yield f"hmac_{algo}({label}salt,pw)", hmac.new(s, pw, getattr(hashlib, algo)).digest()
            yield f"hmac_{algo}(pw,{label}salt)", hmac.new(pw, s, getattr(hashlib, algo)).digest()
    for algo in ["sha1", "sha256", "sha512", "md5"]:
        for it in ITERATIONS:
            try:
                yield (f"pbkdf2_{algo}(pw,salt,{it})",
                       hashlib.pbkdf2_hmac(algo, pw, salt, it, 32))
            except Exception:
                pass
    if salt:
        yield "sha256(sha256(salt+pw))", hashlib.sha256(hashlib.sha256(salt + pw).digest()).digest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--plaintext", required=True)
    ap.add_argument("--hash", required=True)
    ap.add_argument("--salt", default="")
    args = ap.parse_args()

    pw = args.plaintext.encode()
    target = decode(args.hash)
    salt = decode(args.salt)
    forms = [
        ("raw", salt),
        ("hex", binascii.hexlify(salt) if salt else b""),
        ("b64", base64.b64encode(salt) if salt else b""),
    ]

    print(f"target {len(target)} bytes | salt {len(salt)} bytes")
    hits = []
    for label, value in candidates(pw, salt, forms):
        if value == target:
            hits.append(label)
            print(f"MATCH  {label}")

    if hits:
        print(f"\n{len(hits)} match(es). Confirm on a second account before use.")
    else:
        print("\nno match. next: AES-CBC decrypt (key=iv=salt), SM3, site-specific KDF, "
              "or the stored value is AES over pw+salt rather than a digest.")


if __name__ == "__main__":
    main()

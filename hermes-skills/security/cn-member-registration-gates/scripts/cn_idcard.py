#!/usr/bin/env python3
"""Generate / validate a checksum-valid 18-digit CN ID card number (GB 11643).

Usage:
    python3 cn_idcard.py                 # random valid id
    python3 cn_idcard.py 440301 19900307 123
    python3 cn_idcard.py --check 110101199003070011 ...

Weights are fixed; check char comes from '10X98765432' indexed by sum % 11.
"""
import random
import sys

W = [7, 9, 10, 5, 8, 4, 2, 1, 6, 3, 7, 9, 10, 5, 8, 4, 2]
CK = "10X98765432"
REGIONS = ["110101", "310101", "440301", "330102", "510107", "320102", "420106", "370102"]


def gen(region=None, birth=None, seq=None):
    region = region or random.choice(REGIONS)
    if birth is None:
        y, m, d = random.randint(1965, 1998), random.randint(1, 12), random.randint(1, 28)
        birth = f"{y:04d}{m:02d}{d:02d}"
    seq = seq or f"{random.randint(100, 999):03d}"
    base = f"{region}{birth}{seq}"
    s = sum(int(base[i]) * W[i] for i in range(17))
    return base + CK[s % 11]


def check(idno):
    if len(idno) != 18:
        return False
    s = sum(int(idno[i]) * W[i] for i in range(17))
    return idno[17].upper() == CK[s % 11]


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--check":
        for x in sys.argv[2:]:
            print(x, check(x))
    else:
        print(gen(*sys.argv[1:]))

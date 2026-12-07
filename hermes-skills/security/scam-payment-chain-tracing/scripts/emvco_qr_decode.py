#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Decode an EMVCo / UnionPay merchant-presented QR string (TLV) and report
acquirer, merchant, city and currency corridor.

Usage:
    python3 emvco_qr_decode.py '00020101021226...6304ABCD'
    python3 emvco_qr_decode.py            # read the string from stdin
"""
import sys

CURRENCY = {
    "156": "CNY", "458": "MYR", "840": "USD", "702": "SGD",
    "764": "THB", "360": "IDR", "608": "PHP", "704": "VND",
    "344": "HKD", "392": "JPY",
}

SCHEMES = (
    ("A000000615", "UnionPay"),
    ("A000000333", "UnionPay (credit)"),
    ("RHBQR", "RHB Bank Malaysia"),
    ("DuitNow", "DuitNow (MY)"),
    ("QRIS", "QRIS (ID)"),
)


def parse(s):
    """EMVCo TLV: 2-byte tag, 2-byte length, value."""
    i, out = 0, {}
    while i + 4 <= len(s):
        tag, ln = s[i:i + 2], int(s[i + 2:i + 4])
        val = s[i + 4:i + 4 + ln]
        out.setdefault(tag, []).append(val)
        i += 4 + ln
    return out


def main():
    raw = sys.argv[1] if len(sys.argv) > 1 else sys.stdin.read()
    q = "".join(raw.split())
    print("len          ", len(q))
    t = parse(q)
    point = {"11": "static", "12": "dynamic"}.get(
        (t.get("01") or [""])[0], t.get("01"))
    print("version      ", t.get("00"))
    print("point        ", point)
    for m in t.get("26", []):
        print("merchant acct", m)
        for scheme, name in SCHEMES:
            if scheme in m:
                print("  scheme     ", name)
    cur = (t.get("53") or [""])[0]
    print("currency     ", cur, CURRENCY.get(cur, "?"))
    print("amount       ", t.get("54"))
    print("country      ", t.get("58"))
    print("merchant     ", t.get("59"))
    print("city         ", t.get("60"))
    print("postal       ", t.get("61"))
    print("reference    ", t.get("62"))
    print("crc          ", t.get("63"))


if __name__ == "__main__":
    main()

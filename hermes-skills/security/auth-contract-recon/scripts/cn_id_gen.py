#!/usr/bin/env python3
"""Generate a syntactically valid CN resident ID (18-digit, mod-11 check digit).

Use when a registration gate validates identity_id and rejects hand-made numbers.
Region + birth date + sequence are synthetic; the check digit is correct.
"""
import random
import sys

WEIGHTS = [7, 9, 10, 5, 8, 4, 2, 1, 6, 3, 7, 9, 10, 5, 8, 4, 2]
CHECK = "10X98765432"
REGIONS = ["110101", "310101", "440301", "330102", "510107", "320102", "420106", "370102"]


def gen_id(region=None, year=None, month=None, day=None):
    region = region or random.choice(REGIONS)
    year = year or random.randint(1960, 1998)
    month = month or random.randint(1, 12)
    day = day or random.randint(1, 28)
    seq = random.randint(100, 999)
    base = f"{region}{year:04d}{month:02d}{day:02d}{seq:03d}"
    s = sum(int(base[i]) * WEIGHTS[i] for i in range(17))
    return base + CHECK[s % 11]


if __name__ == "__main__":
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 1
    for _ in range(n):
        print(gen_id())

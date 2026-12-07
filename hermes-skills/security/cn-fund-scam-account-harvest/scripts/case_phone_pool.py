#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Scan local case dirs for CN mobile numbers and phone->password pairs.

Usage:
    python3 case_phone_pool.py [root]        # default root=/root/cases

Writes next to this script's CWD:
    phone_pool_all.json   sorted unique 11-digit CN mobiles
    creds_pairs.json      {phone: password} harvested from prior cracks

Notes:
- Excludes wordlist dirs (/opt/wordlists) and huge dumps by size cap: password
  lists are full of 11-digit false positives.
- Skips the current target's own case dir when it is passed as root; dedupe
  against already-cracked phones is the caller's job (login oracle handles it).
"""
import json
import os
import re
import sys

ROOT = sys.argv[1] if len(sys.argv) > 1 else "/root/cases"
PHONE = re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)")
PHONE_B = re.compile(rb"(?<!\d)1[3-9]\d{9}(?!\d)")
SKIP_DIR_PARTS = ("node_modules", "/.git", "__pycache__", "/opt/wordlists", "/SecLists")
TEXT_EXT = (".csv", ".txt", ".json", ".jsonl", ".log", ".md", ".sql")
MAX_BYTES = 120 * 1024 * 1024

phones = set()
creds = {}

for dirpath, dirnames, filenames in os.walk(ROOT):
    if any(part in dirpath for part in SKIP_DIR_PARTS):
        continue
    for fn in filenames:
        path = os.path.join(dirpath, fn)
        try:
            size = os.path.getsize(path)
        except OSError:
            continue
        if size < 4000 or size > MAX_BYTES or not fn.lower().endswith(TEXT_EXT):
            continue
        try:
            data = open(path, "rb").read()
        except OSError:
            continue
        phones.update(m.decode() for m in PHONE_B.findall(data))

        # phone -> password pairs: "phone,pw", "phone\tpw", JSON dict
        low = fn.lower()
        if not any(k in low for k in ("cred", "password", "passwd", "pwd", "hit", "crack", "login")):
            continue
        try:
            text = data.decode("utf-8", "ignore")
        except Exception:
            continue
        try:
            obj = json.loads(text)
            if isinstance(obj, dict):
                for k, v in obj.items():
                    if PHONE.fullmatch(str(k)) and isinstance(v, str) and 3 <= len(v) <= 30:
                        creds.setdefault(str(k), v)
        except Exception:
            pass
        for line in text.splitlines():
            m = re.match(r"^[\s\"']*(\d{11})[\s\"']*[,;\t|][\s\"']*([^\s,;\t|\"']{3,30})", line)
            if m and PHONE.fullmatch(m.group(1)):
                creds.setdefault(m.group(1), m.group(2))

json.dump(sorted(phones), open("phone_pool_all.json", "w"))
json.dump(creds, open("creds_pairs.json", "w"))
print(f"unique phones: {len(phones)}")
print(f"phone->password pairs: {len(creds)}")
overlap = sorted(set(creds) & phones)
print(f"creds inside pool: {len(overlap)}")

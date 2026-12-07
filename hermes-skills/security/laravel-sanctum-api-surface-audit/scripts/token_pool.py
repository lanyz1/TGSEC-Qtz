#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Rotating account pool for Laravel/Sanctum member APIs.

Solves two real failure modes seen in the wild:
  1. login returns data.token ALREADY prefixed with "Bearer " -> double prefix -> every
     request answers code==3 (looks exactly like the anti-sweep middleware killing you).
  2. anti-sweep middleware revokes ALL tokens of a member when one token touches too many
     DISTINCT paths -> rotating to a fresh account beats re-logging the same account.

Usage:
    import token_pool as tp
    tp.load("data/loot/*/acc_*.json")          # any dir of json files with phone + pw
    st, j, raw = tp.call("/api/user/info", {})  # auto login / rotate / retry on code==3

Config via env: TP_HOST, TP_PORT, TP_HOSTHDR
"""
import glob
import http.client
import json
import os

HOST = os.environ.get("TP_HOST", "127.0.0.1")
PORT = int(os.environ.get("TP_PORT", "80"))
HOSTHDR = os.environ.get("TP_HOSTHDR", "localhost")

_accs = []
_i = [0]
_cur = {"tok": None, "phone": None}


def _raw(ep, body, tok=None):
    c = http.client.HTTPConnection(HOST, PORT, timeout=15)
    h = {"Host": HOSTHDR, "Content-Type": "application/json"}
    if tok:
        h["Authorization"] = "Bearer " + tok
    c.request("POST", ep, json.dumps(body), h)
    r = c.getresponse()
    s = r.read(400000).decode("utf-8", "ignore")
    c.close()
    return r.status, s


def load(pattern, key_phone="phone", key_pw="pw"):
    """pattern: glob for json files holding one account each."""
    global _accs
    _accs = []
    for f in sorted(glob.glob(pattern)):
        try:
            a = json.load(open(f))
        except Exception:
            continue
        if a.get(key_phone) and a.get(key_pw):
            _accs.append({key_phone: a[key_phone], key_pw: a[key_pw]})
    return len(_accs)


def _login(acc, login_path="/api/auth/login", key_phone="phone", key_pw="pw"):
    st, s = _raw(login_path, {key_phone: acc[key_phone], key_pw: acc[key_pw]})
    try:
        j = json.loads(s)
    except Exception:
        return None
    t = ((j.get("data") or {}).get("token")) or ""
    if t.startswith("Bearer "):
        t = t[7:]
    return t or None


def nxt(login_path="/api/auth/login"):
    """Advance to the next account in the pool and return its token."""
    for _ in range(max(1, len(_accs))):
        if not _accs:
            return None
        a = _accs[_i[0] % len(_accs)]
        _i[0] += 1
        try:
            t = _login(a, login_path)
        except Exception:
            continue
        if t:
            _cur["tok"], _cur["phone"] = t, a.get("phone")
            return t
    return None


def cur(login_path="/api/auth/login"):
    return _cur["tok"] or nxt(login_path)


def call(ep, body=None, retries=2, login_path="/api/auth/login"):
    """POST body as json; rotate account and retry when the app answers code==3."""
    body = {} if body is None else body
    st, s = 0, ""
    for _ in range(retries + 1):
        t = cur(login_path)
        if not t:
            break
        st, s = _raw(ep, body, t)
        try:
            j = json.loads(s)
        except Exception:
            return st, None, s[:200]
        if j.get("code") == 3:
            nxt(login_path)
            continue
        return st, j, s
    return st, None, s[:200]


if __name__ == "__main__":
    import sys
    n = load(sys.argv[1] if len(sys.argv) > 1 else "data/loot/**/*.json")
    print("pool", n)
    print(call("/api/user/info", {})[1])

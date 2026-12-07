#!/usr/bin/env python3
"""Admin login for RSA-gated UmiJS backends seen on these apps.

Flow proven by behaviour: GET /api/v1/encrypt -> PEM public key; POST
/api/v1/login with base64(PKCS1_v1_5(password)). Plaintext passwords produce a
different error string than correctly-encrypted wrong ones - use that to verify
the crypto path before any brute.

Usage: python3 rsa_admin_login.py <host> <username> <password>
"""
import base64
import json
import sys

import requests
from Crypto.Cipher import PKCS1_v1_5
from Crypto.PublicKey import RSA

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120 Safari/537.36"


def login(host: str, user: str, password: str):
    host = host.rstrip("/")
    key_pem = requests.get(host + "/api/v1/encrypt", headers={"User-Agent": UA}, timeout=10).json()["key"]
    pub = PKCS1_v1_5.new(RSA.import_key(key_pem))
    enc = base64.b64encode(pub.encrypt(password.encode())).decode()
    r = requests.post(host + "/api/v1/login", json={"username": user, "password": enc},
                      headers={"User-Agent": UA}, timeout=10)
    return r.status_code, r.text, enc


if __name__ == "__main__":
    host, user, pw = sys.argv[1], sys.argv[2], sys.argv[3]
    status, text, enc = login(host, user, pw)
    print("status", status)
    print(text[:600])
    if '"token"' in text:
        try:
            tok = json.loads(text).get("token") or (json.loads(text).get("data") or {}).get("token")
            if tok:
                print("\nTOKEN", tok)
        except Exception:
            pass

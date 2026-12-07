#!/usr/bin/env python3
"""Classify which endpoints sit behind an IP allowlist vs token-only.

Usage:
  python3 gate_scope_probe.py https://host/admin paths.txt
  python3 gate_scope_probe.py https://host/admin /user/page /system/config/settings

Each path is requested with NO auth. Output classes:
  IP_GATED     -> response mentions whitelist / allowlist (gate is here)
  TOKEN_ONLY   -> response is a login-required error (gate is NOT here)
  WRONG_PREFIX -> 500 with app JSON (prefix guess is wrong, not a WAF)
  ABSENT       -> 404 / html 405
  AMBIGUOUS    -> anything else; read manually
"""
import sys
import requests

requests.packages.urllib3.disable_warnings()

WHITELIST_HINTS = ["白名单", "whitelist", "allowlist", "not allowed to access"]
LOGIN_HINTS = ["未登录", "token无效", "token invalid", "未授权", "请先登录", "Unauthorized"]


def classify(status, text):
    low = text.lower()
    if any(h.lower() in low for h in WHITELIST_HINTS):
        return "IP_GATED"
    if any(h.lower() in low for h in LOGIN_HINTS):
        return "TOKEN_ONLY"
    if status in (404, 405) or "<html" in low[:200]:
        return "ABSENT"
    if status == 500 and text.strip().startswith("{"):
        return "WRONG_PREFIX"
    return "AMBIGUOUS"


def main():
    if len(sys.argv) < 3:
        print("usage: gate_scope_probe.py <base_url> <paths.txt|path...>", file=sys.stderr)
        return 2
    base = sys.argv[1].rstrip("/")
    args = sys.argv[2:]
    if len(args) == 1 and args[0].endswith(".txt"):
        paths = [l.strip() for l in open(args[0]) if l.strip() and not l.startswith("#")]
    else:
        paths = args

    rows = []
    for p in paths:
        url = base + (p if p.startswith("/") else "/" + p)
        try:
            r = requests.get(url, verify=False, timeout=10, allow_redirects=False)
            cls = classify(r.status_code, r.text)
            rows.append((cls, p, r.status_code, r.text[:90].replace("\n", " ")))
        except Exception as e:
            rows.append(("ERROR", p, 0, type(e).__name__))
        print(f"{rows[-1][0]:<12} {p:<45} {rows[-1][2]} {rows[-1][3]}", flush=True)

    gated = [r[1] for r in rows if r[0] == "IP_GATED"]
    token_only = sum(1 for r in rows if r[0] == "TOKEN_ONLY")
    print("\n--- summary ---")
    print(f"ip-gated  : {len(gated)} {gated}")
    print(f"token-only: {token_only}  <- need only a valid token, from ANY ip")
    if token_only and gated:
        print("\nVERDICT: gate is partial. Objective = obtain one valid admin token, not a whitelisted egress.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

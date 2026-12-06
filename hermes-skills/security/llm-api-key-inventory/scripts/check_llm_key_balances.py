#!/usr/bin/env python3
"""Read-only DeepSeek API key balance audit.

Usage:
    python3 check_llm_key_balances.py sk-... sk-...
    cat keys.txt | python3 check_llm_key_balances.py --stdin

Output never contains full keys. Exit code is 0 even when some keys are
invalid/debt; this is an audit, not a gate.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.error
import urllib.request
from decimal import Decimal, InvalidOperation

DEFAULT_ENDPOINT = "https://api.deepseek.com/user/balance"


def mask_key(key: str) -> str:
    key = key.strip()
    if len(key) <= 12:
        return key[:4] + "..." + key[-2:]
    return key[:8] + "..." + key[-4:]


def fetch(url: str, key: str, timeout: float) -> tuple[int | None, str]:
    req = urllib.request.Request(
        url,
        headers={"Authorization": "Bearer " + key, "Accept": "application/json"},
        method="GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode("utf-8", "replace")
    except Exception as exc:  # timeout, DNS, TLS, etc.
        return None, f"{type(exc).__name__}: {exc}"


def dec(value: object) -> Decimal | None:
    try:
        return Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        return None


def classify(key: str, status: int | None, raw: str) -> dict:
    rec: dict = {"key": mask_key(key), "http_status": status, "state": "unknown"}
    try:
        data = json.loads(raw)
    except (json.JSONDecodeError, TypeError):
        data = None

    if status is None:
        rec["state"] = "transient"
        rec["error"] = raw[:300]
        return rec

    if status == 401:
        rec["state"] = "invalid"
        rec["error"] = raw[:300]
        return rec

    if status == 429 or status >= 500:
        rec["state"] = "transient"
        rec["error"] = raw[:300]
        return rec

    if status != 200 or not isinstance(data, dict):
        rec["state"] = "unknown"
        rec["error"] = raw[:300]
        return rec

    infos = data.get("balance_infos")
    if not isinstance(infos, list) or not infos:
        rec["state"] = "unknown"
        rec["error"] = raw[:300]
        return rec

    balances = []
    positive = False
    negative = False
    for info in infos:
        if not isinstance(info, dict):
            continue
        total = dec(info.get("total_balance"))
        item = {
            "currency": info.get("currency"),
            "total_balance": str(info.get("total_balance")),
            "granted_balance": str(info.get("granted_balance")),
            "topped_up_balance": str(info.get("topped_up_balance")),
        }
        balances.append(item)
        if total is not None:
            positive = positive or total > 0
            negative = negative or total < 0

    rec["is_available"] = bool(data.get("is_available"))
    rec["balances"] = balances
    if rec["is_available"] and positive:
        rec["state"] = "usable"
    elif negative:
        rec["state"] = "debt"
    else:
        rec["state"] = "empty"
    return rec


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("keys", nargs="*")
    ap.add_argument("--stdin", action="store_true", help="also read keys from stdin")
    ap.add_argument("--endpoint", default=DEFAULT_ENDPOINT)
    ap.add_argument("--timeout", type=float, default=20.0)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    keys = list(args.keys)
    if args.stdin:
        keys.extend(line.strip() for line in sys.stdin if line.strip() and not line.startswith("#"))
    if not keys:
        ap.error("provide keys as arguments or with --stdin")

    records = []
    for key in keys:
        status, raw = fetch(args.endpoint, key, args.timeout)
        records.append(classify(key, status, raw))

    result = {
        "endpoint": args.endpoint,
        "checked_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "records": records,
    }

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0

    for rec in records:
        line = f"{rec['key']} | {rec['state']}"
        if rec.get("http_status") is not None:
            line += f" | HTTP {rec['http_status']}"
        for b in rec.get("balances", []):
            line += f" | {b['currency']} {b['total_balance']}"
        if rec.get("error"):
            line += " | " + str(rec["error"])[:120].replace("\n", " ")
        print(line)

    counts: dict[str, int] = {}
    sums: dict[str, Decimal] = {}
    debt: dict[str, Decimal] = {}
    for rec in records:
        counts[rec["state"]] = counts.get(rec["state"], 0) + 1
        if rec["state"] == "usable":
            for b in rec.get("balances", []):
                amount = dec(b["total_balance"])
                if amount is not None and amount > 0:
                    cur = str(b.get("currency") or "?")
                    sums[cur] = sums.get(cur, Decimal(0)) + amount
        elif rec["state"] == "debt":
            for b in rec.get("balances", []):
                amount = dec(b["total_balance"])
                if amount is not None and amount < 0:
                    cur = str(b.get("currency") or "?")
                    debt[cur] = debt.get(cur, Decimal(0)) + amount

    print("---")
    print("可用：%d 个%s" % (counts.get("usable", 0), "".join(" / %s %s" % (c, v) for c, v in sorted(sums.items())) or ""))
    if debt:
        print("欠费：%d 个%s" % (counts.get("debt", 0), "".join(" / %s %s" % (c, v) for c, v in sorted(debt.items()))))
    else:
        print("欠费：%d 个" % counts.get("debt", 0))
    print("无效：%d 个" % counts.get("invalid", 0))
    if counts.get("transient") or counts.get("unknown"):
        print("其他：transient=%d unknown=%d" % (counts.get("transient", 0), counts.get("unknown", 0)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

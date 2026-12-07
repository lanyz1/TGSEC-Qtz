#!/usr/bin/env python3
"""Recursively pull counterparty user objects ({id, name, phone}) out of ledger rows.

Usage:
    python3 ledger_object_extract.py RAW_LEDGER.jsonl OUT_USERS.jsonl

RAW_LEDGER.jsonl : one JSON object per line, each an API response row or page.
OUT_USERS.jsonl  : deduped by uid, one line per user object.

Why recursive: platforms put the counterparty under from_user / to_user / user /
buyer / member - fixed field paths break on the next endpoint.

Rule this script enforces: a value only counts as a phone if
str(v).isdigit() and len(str(v)) == 11. Terminal echo masking is NOT evidence of
server-side masking - always judge on the value read back from disk.
"""
import json
import sys


def walk(node, sink):
    """Collect every dict that looks like a user object."""
    if isinstance(node, dict):
        if "id" in node and len(node) <= 10 and (
            "phone" in node or "mobile" in node or "name" in node or "nickname" in node
        ):
            raw = node.get("phone") or node.get("mobile")
            phone = str(raw).strip() if raw is not None else ""
            if phone and not (phone.isdigit() and len(phone) == 11):
                phone = ""  # masked or malformed: keep uid, drop the value
            uid = node.get("id")
            try:
                uid = int(uid)
            except (TypeError, ValueError):
                uid = None
            if uid is not None:
                sink.append(
                    {
                        "uid": uid,
                        "name": node.get("name") or node.get("nickname") or "",
                        "phone": phone,
                    }
                )
        for v in node.values():
            walk(v, sink)
    elif isinstance(node, list):
        for v in node:
            walk(v, sink)


def main():
    if len(sys.argv) != 3:
        print(__doc__)
        return 1
    src, dst = sys.argv[1], sys.argv[2]

    users = {}
    stats = {"rows": 0, "objects": 0, "dup": 0, "plain": 0, "none": 0}

    with open(src, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            stats["rows"] += 1
            found = []
            walk(row, found)
            for obj in found:
                stats["objects"] += 1
                uid = obj["uid"]
                if uid in users:
                    stats["dup"] += 1
                    cur = users[uid]
                    if not cur.get("name") and obj.get("name"):
                        cur["name"] = obj["name"]
                    if not cur.get("phone") and obj.get("phone"):
                        cur["phone"] = obj["phone"]
                    continue
                users[uid] = obj
                if obj.get("phone"):
                    stats["plain"] += 1
                else:
                    stats["none"] += 1

    with open(dst, "w", encoding="utf-8") as f:
        for uid in sorted(users):
            f.write(json.dumps(users[uid], ensure_ascii=False) + "\n")

    print("rows            : %d" % stats["rows"])
    print("objects seen    : %d" % stats["objects"])
    print("duplicates      : %d" % stats["dup"])
    print("unique users    : %d" % len(users))
    print("  with plain 11d: %d" % stats["plain"])
    print("  no phone      : %d" % stats["none"])
    if users:
        print("uid range       : %s .. %s" % (min(users), max(users)))
    print("written         : %s" % dst)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

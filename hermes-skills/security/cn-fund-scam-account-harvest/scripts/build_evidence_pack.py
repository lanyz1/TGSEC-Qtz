#!/usr/bin/env python3
"""Build victims.csv + coverage summary from harvest JSONL and optional fund JSONL.

Usage:
  build_evidence_pack.py --pii harvest_all.jsonl [harvest_new.jsonl ...] \
                         --fund fund_all.jsonl --out victims.csv [--photos harvest/img]

Tolerant of the usual record shapes:
  {"userinfo":{"data":{"info":{...}}},"verification":{...},"addresses":{...},"cards":{...}}
  fund records: {"uid":..,"recharge":{"data":{"info":{"orders":[...]}}},"withdraw":{...}}
"""
import argparse, csv, json, os


def dig(obj, *path, default=None):
    cur = obj
    for k in path:
        if not isinstance(cur, dict):
            return default
        cur = cur.get(k)
        if cur is None:
            return default
    return cur


def load(paths):
    for p in paths or []:
        if not os.path.exists(p):
            continue
        for line in open(p, encoding="utf-8", errors="ignore"):
            line = line.strip()
            if not line:
                continue
            try:
                yield json.loads(line)
            except Exception:
                continue


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pii", nargs="+", required=True)
    ap.add_argument("--fund", nargs="*", default=[])
    ap.add_argument("--out", default="victims.csv")
    ap.add_argument("--photos", default="")
    a = ap.parse_args()

    fund = {}
    for r in load(a.fund):
        uid = str(r.get("uid") or "")
        orders = dig(r, "recharge", "data", "info", "orders", default=[]) or []
        wds = dig(r, "withdraw", "data", "info", "records", default=[]) or []
        fund[uid] = {
            "rc": len(orders),
            "rt": round(sum(float(o.get("amount") or 0) for o in orders), 2),
            "rp": round(sum(float(o.get("amount") or 0) for o in orders if o.get("status") == "completed"), 2),
            "wc": len(wds),
            "wt": round(sum(float(w.get("amount_value") or 0) for w in wds), 2),
            "wp": round(sum(float(w.get("amount_value") or 0) for w in wds if w.get("status") == 1), 2),
        }

    rows, seen = [], set()
    for r in load(a.pii):
        ui = dig(r, "userinfo", "data", "info", default={}) or {}
        v = dig(r, "verification", "data", "info", default={}) or {}
        uid = str(ui.get("uid") or r.get("uid") or "")
        if not uid:
            continue
        if uid in seen and not (ui.get("id_number") or v.get("id_number")):
            continue
        if uid in seen:
            rows = [x for x in rows if x["uid"] != uid]
        seen.add(uid)
        al = dig(r, "addresses", "data", "info", "address_list", default=[]) or []
        cl = dig(r, "cards", "data", "info", "card_list", default=[]) or []
        rows.append({
            "uid": uid,
            "name": ui.get("name") or v.get("name") or "",
            "account": ui.get("account") or r.get("phone") or "",
            "id_number": ui.get("id_number") or v.get("id_number") or "",
            "register_ip": ui.get("register_ip") or "",
            "create_time": ui.get("create_time") or "",
            "parent_uid": ui.get("parent_uid") or "",
            "amount": ui.get("amount") or "",
            "bank_number": cl[0].get("bank_card_number") if cl else "",
            "bank_holder": cl[0].get("account_holder_name") if cl else "",
            "bank_name": cl[0].get("bank_name") if cl else "",
            "addr_full": "".join(str(al[0].get(k) or "") for k in ("province", "city", "district", "address")) if al else "",
            "id_front": v.get("id_front") or "",
            "id_back": v.get("id_back") or "",
        })

    cols = ["uid", "name", "account", "id_number", "register_ip", "create_time", "parent_uid", "amount",
            "bank_number", "bank_holder", "bank_name", "addr_full", "id_front", "id_back",
            "recharge_count", "recharge_total", "recharge_paid",
            "withdraw_count", "withdraw_total", "withdraw_paid"]
    with open(a.out, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        for r in rows:
            fu = fund.get(r["uid"], {})
            r.update({"recharge_count": fu.get("rc", 0), "recharge_total": fu.get("rt", 0),
                      "recharge_paid": fu.get("rp", 0), "withdraw_count": fu.get("wc", 0),
                      "withdraw_total": fu.get("wt", 0), "withdraw_paid": fu.get("wp", 0)})
            w.writerow({k: r.get(k, "") for k in cols})

    ids = sum(1 for r in rows if r["id_number"])
    banks = sum(1 for r in rows if r["bank_number"])
    photos = len(os.listdir(a.photos)) if a.photos and os.path.isdir(a.photos) else 0
    rp = sum(f["rp"] for f in fund.values())
    wp = sum(f["wp"] for f in fund.values())
    print(f"accounts {len(rows)} | id_numbers {ids} | bank_cards {banks} | photos {photos}")
    print(f"recharge_paid {rp:,.2f} | withdraw_paid {wp:,.2f} | withdraw>recharge: {wp > rp}")
    print(f"wrote {a.out}")


if __name__ == "__main__":
    main()

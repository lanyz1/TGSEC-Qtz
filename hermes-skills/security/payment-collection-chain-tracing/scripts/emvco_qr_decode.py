#!/usr/bin/env python3
"""EMVCo / UnionPay / 本地 QR 支付码解码。

用法:
    python3 emvco_qr_decode.py '<qr 串>'
    echo '<qr 串>' | python3 emvco_qr_decode.py

输出每行: tag len=.. label VALUE  [<-- AID 网络]
"""
import sys

AID = {
    "A000000615": "UnionPay",
    "A0000000031010": "Visa",
    "A0000000041010": "Mastercard",
    "A0000000651010": "JCB",
    "A0000001523010": "Discover/Diners",
}

# 本地清算网络 / 收单行标识, 出现即为落地国线索
LOCAL = [
    ("RHBQR", "RHB Bank (MY)"),
    ("DuitNow", "DuitNow (MY)"),
    ("PromptPay", "PromptPay (TH)"),
    ("QRIS", "QRIS (ID)"),
    ("PayNow", "PayNow (SG)"),
    ("VNDQR", "VietQR (VN)"),
]

NAMES = {
    "00": "payload_format",
    "01": "point_of_initiation",
    "52": "mcc",
    "53": "currency",
    "54": "amount",
    "55": "tip",
    "56": "fee",
    "57": "amount_alt",
    "58": "country",
    "59": "merchant_name",
    "60": "city",
    "61": "postal",
    "62": "additional",
    "63": "crc",
    "64": "lang_info",
}

CURRENCY = {
    "156": "CNY", "840": "USD", "458": "MYR", "764": "THB",
    "360": "IDR", "702": "SGD", "704": "VND", "344": "HKD",
    "392": "JPY", "978": "EUR", "826": "GBP",
}


def is_merchant_account(tag: str) -> bool:
    try:
        return 26 <= int(tag) <= 51
    except ValueError:
        return False


def parse(qr: str):
    """按 EMVCo TLV 逐段切。返回 [(tag, declared_len, value, note)]。"""
    out, i = [], 0
    while i + 4 <= len(qr):
        tag = qr[i:i + 2]
        try:
            ln = int(qr[i + 2:i + 4])
        except ValueError:
            out.append((tag, -1, qr[i:], "TAG_NOT_NUMERIC"))
            break
        val = qr[i + 4:i + 4 + ln]
        note = "TRUNCATED" if len(val) < ln else ""
        out.append((tag, ln, val, note))
        if note:
            break
        i += 4 + ln
    return out


def main() -> int:
    qr = " ".join(sys.argv[1:]).strip() if len(sys.argv) > 1 else sys.stdin.read().strip()
    if not qr:
        print(__doc__)
        return 1

    found_aid = []
    for tag, ln, val, note in parse(qr):
        label = NAMES.get(tag, "merchant_account" if is_merchant_account(tag) else "")
        if tag == "53":
            label = f"currency({CURRENCY.get(val, '?')})"
        extra = ""
        for aid, net in AID.items():
            if aid in val:
                extra = f"  <-- AID {net}"
                found_aid.append(net)
        for sig, name in LOCAL:
            if sig in val:
                extra += f"  <-- LOCAL {name}"
        print(f"{tag} len={ln:3d} {label:18s} {val}{extra} {note}".rstrip())

    if not found_aid:
        print("\n[!] 未识别 AID: 可能是本地清算码/聚合码, 把 26~51 段原文保留进报告")
    print("\n[!] 金额单位跟随 53 币种; 与本币订单额比 = 汇率/结算时点线索")
    return 0


if __name__ == "__main__":
    sys.exit(main())

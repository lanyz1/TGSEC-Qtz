#!/usr/bin/env python3
"""DNS 换线开关探针 — 解析 CN 反封生态的 TXT 线路表。

用法:
    python3 dns_switch_probe.py <target-domain> [--state /tmp/dns_switch.json] [--doh URL]

原理:
    App/H5 bundle 里写死 DNS_TARGET_DOMAIN，启动时请求 DoH 取 TXT；
    TXT 值是 base64 的逗号分隔 URL 列表 = 当前可用线路。
    运营方换域名前必须先改这条 TXT ⇒ 监控它 = 提前拿到所有后续域名。

输出:
    线路列表 + 与上次状态相比新增/消失的域名（--state 落盘，可 cron 轮询）。
"""
import argparse
import base64
import binascii
import json
import os
import sys

import requests


def resolve_txt(name, doh, timeout=15):
    q = doh.rstrip('/') + '/resolve'
    r = requests.get(q, params={'name': name, 'type': 'TXT'}, timeout=timeout)
    r.raise_for_status()
    j = r.json()
    out = []
    for a in j.get('Answer') or []:
        if a.get('type') != 16:
            continue
        out.append((a.get('data') or '').strip().strip('"'))
    return j, out


def decode_lines(raw):
    """TXT 值可能是 base64，也可能已经是明文；两种都吃。"""
    s = raw.strip()
    if not s:
        return []
    if '://' in s:
        return [x.strip() for x in s.split(',') if x.strip()]
    pad = '=' * (-len(s) % 4)
    try:
        dec = base64.b64decode(s + pad).decode('utf-8', 'replace')
    except (binascii.Error, ValueError):
        return [s]
    if '://' in dec or ',' in dec:
        return [x.strip() for x in dec.split(',') if x.strip()]
    return [dec]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('target')
    ap.add_argument('--state', default=None)
    ap.add_argument('--doh', default='https://dns.alidns.com/resolve')
    args = ap.parse_args()

    try:
        j, raws = resolve_txt(args.target, args.doh)
    except Exception as e:  # noqa: BLE001
        print('resolve error:', e)
        return 2

    if not raws:
        print('no TXT answer for', args.target, '| status', j.get('Status'))
        return 1

    lines = []
    for raw in raws:
        print('raw TXT:', raw)
        for u in decode_lines(raw):
            print('  line:', u)
            lines.append(u)

    if not lines:
        return 1

    if args.state:
        prev = []
        if os.path.exists(args.state):
            try:
                prev = json.load(open(args.state)).get('lines', [])
            except Exception:  # noqa: BLE001
                prev = []
        new = [u for u in lines if u not in prev]
        gone = [u for u in prev if u not in lines]
        if new:
            print('NEW DOMAINS:', new)
        if gone:
            print('GONE DOMAINS:', gone)
        if not new and not gone:
            print('no change since last poll')
        json.dump({'target': args.target, 'lines': lines}, open(args.state, 'w'), ensure_ascii=False)
    return 0


if __name__ == '__main__':
    sys.exit(main())

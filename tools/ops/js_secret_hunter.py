#!/usr/bin/env python3
"""JS 密钥猎取 — 抓页面 + 其引用的 JS，抽 AK/SK / token / endpoint / ws / 内网 IP。

纯 stdlib。默认只 GET，不改目标。

用法:
  python3 tools/ops/js_secret_hunter.py hunt -u https://授权站 --case <案卷>
  python3 tools/ops/js_secret_hunter.py hunt --base https://授权站 --depth 2
  python3 tools/ops/js_secret_hunter.py hunt -u https://授权站 --only ak,jwt,ws
  python3 tools/ops/js_secret_hunter.py hunt -u https://授权站 --dry-run
"""
from __future__ import annotations

import argparse
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request

UA = 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36'

PATTERNS = {
    'aws_ak':        r'\bAKIA[0-9A-Z]{16}\b',
    'aws_secret':    r'(?i)aws.{0,24}[\'"]([0-9a-zA-Z/+=]{40})[\'"]',
    'aliyun_ak':     r'\bLTAI[0-9A-Za-z]{12,20}\b',
    'tencent_ak':    r'\bAKID[0-9A-Za-z]{32}\b',
    'google_api':    r'\bAIza[0-9A-Za-z_\-]{35}\b',
    'github_pat':    r'\bgh[pousr]_[0-9A-Za-z]{36,255}\b',
    'slack_token':   r'\bxox[baprs]-[0-9A-Za-z\-]{10,}\b',
    'stripe':        r'\b[sr]k_(?:live|test)_[0-9A-Za-z]{16,}\b',
    'jwt':           r'\beyJ[A-Za-z0-9_\-]{10,}\.eyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{6,}\b',
    'generic_secret': r'(?i)(?:secret|token|api[_-]?key|apikey|password|passwd|pwd|private[_-]?key)["\']?\s*[:=]\s*["\'`]([^"\'`\s]{8,120})["\'`]',
    'baidu_ak':      r'\b[0-9a-zA-Z]{32}\b(?=.{0,40}baidu)',
    'endpoint':      r'https?://[a-zA-Z0-9.\-]+/(?:api|v[0-9]+|graphql|rest|rpc)[a-zA-Z0-9/_\-]*',
    'ws':            r'\bwss?://[a-zA-Z0-9.\-:]+[a-zA-Z0-9/_\-]*',
    'private_ip':    r'\b(?:10\.\d{1,3}|172\.(?:1[6-9]|2\d|3[01])|192\.168)\.\d{1,3}\.\d{1,3}\b',
    'oss_bucket':    r'\b[a-z0-9\-]{3,63}\.(?:oss|cos|obs|s3)[a-z0-9\-.]*\.[a-z]{2,}\b',
}
ALIASES = {'ak': ('aws_ak', 'aliyun_ak', 'tencent_ak', 'google_api', 'github_pat'),
           'sk': ('aws_secret', 'generic_secret'),
           'secret': ('generic_secret', 'aws_secret'),
           'token': ('jwt', 'slack_token', 'stripe', 'github_pat'),
           'url': ('endpoint', 'ws'),
           'internal': ('private_ip',), 'bucket': ('oss_bucket',)}


def fetch(url: str, timeout: float = 10.0) -> str:
    req = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept': '*/*'})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read(2 * 1024 * 1024).decode('utf-8', 'replace')
    except Exception:  # noqa: BLE001
        return ''


def script_urls(html: str, base: str) -> list[str]:
    out, seen = [], set()
    for m in re.finditer(r'<script[^>]+src=["\']([^"\']+)["\']', html, re.I):
        u = urllib.parse.urljoin(base, m.group(1))
        if u not in seen:
            seen.add(u)
            out.append(u)
    return out


def scan_text(text: str, enabled: dict[str, str]) -> list[dict]:
    hits = []
    for name, pat in enabled.items():
        for m in re.finditer(pat, text):
            v = m.group(0)[:200]
            hits.append({'kind': name, 'value': v, 'pos': m.start()})
    return hits


def write_case(case_dir: str, row: dict) -> None:
    os.makedirs(case_dir, exist_ok=True)
    with open(os.path.join(case_dir, 'ledger.jsonl'), 'a', encoding='utf-8') as f:
        f.write(json.dumps({'type': 'evidence', 'ts': int(time.time()), **row}, ensure_ascii=False) + '\n')


def cmd_hunt(args) -> int:
    base = args.u or args.base
    if not base:
        print('[js] 需要 -u/--base', flush=True)
        return 2
    if not base.startswith('http'):
        base = 'https://' + base

    enabled = dict(PATTERNS)
    if args.only:
        keys: list[str] = []
        for k in args.only.split(','):
            k = k.strip()
            keys.extend(ALIASES.get(k, (k,)))
        enabled = {k: v for k, v in PATTERNS.items() if k in keys}
        if not enabled:
            print('[js] --only 无匹配，可用: %s' % ', '.join(PATTERNS))
            return 2

    print('[js] base=%s  depth=%d  patterns=%d  %s' % (
        base, args.depth, len(enabled), '*** DRY-RUN ***' if args.dry_run else ''))
    if args.dry_run:
        print('  [dry] GET %s' % base)
        print('  [dry] 再抓页面里 <script src> 的 JS（depth<=%d），共 <=%d 个' % (args.depth, args.max_js))
        return 0

    html = fetch(base, args.timeout)
    if not html:
        print('[js] 首页抓取失败（0 字节）')
        return 1
    print('[js] 首页 %d 字节' % len(html))

    targets: list[tuple[str, str | None]] = [(base, html)]
    for u in script_urls(html, base)[: args.max_js]:
        targets.append((u, None))

    all_hits: list[dict] = []
    for url, text in targets:
        if text is None:
            text = fetch(url, args.timeout)
            print('  [js] %-90s %6dB' % (url[:90], len(text)))
        if not text:
            continue
        for h in scan_text(text, enabled):
            h['source'] = url
            all_hits.append(h)

    # 去重（同 kind+value 只留一条）
    seen, uniq = set(), []
    for h in all_hits:
        k = (h['kind'], h['value'])
        if k in seen:
            continue
        seen.add(k)
        uniq.append(h)

    print()
    print('[js] 命中 %d 条（去重后）' % len(uniq))
    by_kind: dict[str, list[dict]] = {}
    for h in uniq:
        by_kind.setdefault(h['kind'], []).append(h)
    for kind in sorted(by_kind):
        print('  %-16s %d' % (kind, len(by_kind[kind])))
        for h in by_kind[kind][:args.show]:
            print('      %s' % h['value'][:160])
        if args.case:
            for h in by_kind[kind]:
                write_case(args.case, {'kind': 'js_secret', 'pattern': h['kind'],
                                       'value': h['value'], 'source': h['source']})
    if args.case:
        print('[js] 已写 %s/ledger.jsonl' % args.case)
    return 0 if not uniq else 2


def main() -> int:
    ap = argparse.ArgumentParser(description='JS 密钥猎取')
    sub = ap.add_subparsers(dest='cmd', required=True)
    p = sub.add_parser('hunt', help='抓页面 + JS 抽密钥')
    p.add_argument('-u', '--url', dest='u', help='目标 URL')
    p.add_argument('--base', help='目标 URL（同 -u）')
    p.add_argument('--depth', type=int, default=1, help='JS 递归深度（默认 1 层）')
    p.add_argument('--max-js', type=int, default=40, dest='max_js')
    p.add_argument('--timeout', type=float, default=10.0)
    p.add_argument('--only', help='只跑这些类: ak,sk,secret,token,url,internal,bucket')
    p.add_argument('--show', type=int, default=3, help='每类显示条数')
    p.add_argument('--case', help='案卷目录，写 ledger.jsonl')
    p.add_argument('--dry-run', action='store_true')
    p.set_defaults(func=cmd_hunt)
    args = ap.parse_args()
    return args.func(args)


if __name__ == '__main__':
    raise SystemExit(main())

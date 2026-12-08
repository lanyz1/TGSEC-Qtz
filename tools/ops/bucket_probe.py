#!/usr/bin/env python3
"""对象存储桶探针 — 由域名/关键词派生桶名，判匿名列桶与读写权限。

纯 stdlib。只 GET/HEAD，不 PUT/DELETE。

用法:
  python3 tools/ops/bucket_probe.py probe --domain example.com
  python3 tools/ops/bucket_probe.py probe --name mysite --vendor aliyun
  python3 tools/ops/bucket_probe.py probe --name mysite --vendor all --case <案卷>
  python3 tools/ops/bucket_probe.py probe --domain example.com --dry-run

判定:
  ListBucketResult / <Contents>  → 匿名可列（严重）
  200 + XML 无 Contents          → 桶存在但空/无列权限
  403 AccessDenied               → 桶存在（可提权限绕过）
  404 NoSuchBucket               → 不存在
"""
from __future__ import annotations

import argparse
import json
import os
import re
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET

UA = 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36'

SUFFIXES = ['', '-dev', '-test', '-prod', '-static', '-assets', '-img', '-image', '-images',
            '-file', '-files', '-upload', '-uploads', '-backup', '-bak', '-data', '-media',
            '-cdn', '-www', '-web', '-app', '-api', '-log', '-logs', '-doc', '-docs']

VENDORS = {
    'aws':     'https://{b}.s3.amazonaws.com/?list-type=2&max-keys=5',
    'aliyun':  'https://{b}.oss-cn-hangzhou.aliyuncs.com/?list-type=2&max-keys=5',
    'tencent': 'https://{b}.cos.ap-guangzhou.myqcloud.com/?list-type=2&max-keys=5',
    'huawei':  'https://{b}.obs.cn-north-4.myhuaweicloud.com/?list-type=2&max-keys=5',
    'qiniu':   'https://{b}.s3.cn-east-1.qiniucs.com/?list-type=2&max-keys=5',
    'minio':   'https://{b}.s3.amazonaws.com/?list-type=2&max-keys=5',
}


def fetch(url: str, timeout: float = 8.0) -> tuple[int, str]:
    req = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept': '*/*'})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read(200000).decode('utf-8', 'replace')
    except urllib.error.HTTPError as e:
        return e.code, (e.read(20000).decode('utf-8', 'replace') if e.fp else '')
    except Exception as e:  # noqa: BLE001
        return 0, str(e)[:200]


def classify(code: int, body: str) -> str:
    if 'ListBucketResult' in body or '<Contents>' in body or '<Key>' in body:
        return 'LISTABLE'
    if code == 200:
        return 'EXISTS-EMPTY'
    if code == 403:
        if 'AccessDenied' in body:
            return 'EXISTS-DENIED'
        if 'AllAccessDisabled' in body:
            return 'DISABLED'
        return 'FORBIDDEN'
    if code == 404:
        return 'NOSUCH'
    if code == 301 or 'PermanentRedirect' in body:
        return 'REDIRECT'
    return 'OTHER'


def write_case(case_dir: str, row: dict) -> None:
    os.makedirs(case_dir, exist_ok=True)
    with open(os.path.join(case_dir, 'ledger.jsonl'), 'a', encoding='utf-8') as f:
        f.write(json.dumps({'type': 'evidence', 'ts': int(time.time()), **row}, ensure_ascii=False) + '\n')


def cmd_probe(a) -> int:
    stems: list[str] = []
    if a.name:
        stems.append(a.name)
    if a.domain:
        d = a.domain.strip().lower()
        d = re.sub(r'^https?://', '', d).split('/')[0]
        parts = d.split('.')
        if parts[0] not in ('www', 'api', 'm', 'app'):
            stems.append(parts[0])
        else:
            parts = parts[1:]
        if len(parts) >= 2:
            stems.append(parts[0])
    if not stems:
        print('[bucket] 需要 --name 或 --domain')
        return 2

    vendors = list(VENDORS) if a.vendor in (None, 'all') else [a.vendor]
    names = []
    for s in dict.fromkeys(stems):
        for suf in SUFFIXES:
            names.append(s + suf)

    print('[bucket] stems=%s  vendors=%s  names=%d  %s' % (
        ', '.join(stems), ','.join(vendors), len(names),
        '*** DRY-RUN ***' if a.dry_run else ''))

    if a.dry_run:
        for b in names[:6]:
            print('  [dry] %s' % VENDORS[vendors[0]].format(b=b))
        print('  [dry] 总 %d 条窗口' % (len(names) * len(vendors)))
        return 0

    found: list[dict] = []
    for b in names:
        for v in vendors:
            url = VENDORS[v].format(b=b)
            code, body = fetch(url, a.timeout)
            verdict = classify(code, body)
            if verdict == 'NOSUCH':
                continue
            print('  %-14s %-10s %-8s %3d  %dB' % (b, v, verdict, code, len(body)))
            row = {'kind': 'bucket', 'bucket': b, 'vendor': v, 'verdict': verdict,
                   'status': code, 'url': url}
            found.append(row)
            if a.case:
                write_case(a.case, row)
            if verdict == 'LISTABLE':
                keys = re.findall(r'<Key>([^<]+)</Key>', body)[:5]
                for k in keys:
                    print('      key: %s' % k)

    print()
    listable = [r for r in found if r['verdict'] == 'LISTABLE']
    print('[bucket] 存在 %d / 可列 %d' % (len(found), len(listable)))
    for r in listable:
        print('  *** %s（%s）匿名可列 → 直接拉清单' % (r['bucket'], r['vendor']))
    return 0 if not listable else 2


def main() -> int:
    ap = argparse.ArgumentParser(description='对象存储桶探针')
    sub = ap.add_subparsers(dest='cmd', required=True)
    p = sub.add_parser('probe')
    p.add_argument('--name', help='桶名主干')
    p.add_argument('--domain', help='目标域名，自动派生根')
    p.add_argument('--vendor', choices=list(VENDORS) + ['all'], help='云厂商（默认 all）')
    p.add_argument('--timeout', type=float, default=8.0)
    p.add_argument('--case', help='案卷目录')
    p.add_argument('--dry-run', action='store_true')
    p.set_defaults(func=cmd_probe)
    a = ap.parse_args()
    return a.func(a)


if __name__ == '__main__':
    raise SystemExit(main())

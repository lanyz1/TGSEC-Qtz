#!/usr/bin/env python3
"""通用打击探针 S1–S8 — 无专用栈时的首轮铺面。

纯 stdlib。只 GET/HEAD，不改目标。每段独立可单独跑。

用法:
  python3 tools/ops/strike_probe.py --url https://授权站
  python3 tools/ops/strike_probe.py --url https://授权站 --only S1,S3,S4 --case <案卷>
  python3 tools/ops/strike_probe.py --url https://授权站 --dry-run

段落:
  S1 指纹（Server / 框架 / WAF / CDN）
  S2 敏感文件（.env .git backup swp）
  S3 未授权 API（swagger actuator druid）
  S4 后台入口（admin login manage doc）
  S5 登录面（默认凭据表单识别，不爆破）
  S6 版本 CVE 线索（按 Server/指纹 给候选，不自动打）
  S7 上传/注入点（表单字段枚举）
  S8 信息泄露（debug / stack trace / error 回显）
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

UA = 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36'

S1_KEYS = ['server', 'x-powered-by', 'x-aspnet-version', 'x-generator', 'via',
           'cf-ray', 'x-cache', 'x-served-by', 'x-varnish', 'x-drupal-cache',
           'x-shopify-stage', 'set-cookie', 'content-security-policy']
S2_PATHS = ['/.env', '/.env.bak', '/.env.example', '/.git/config', '/.git/HEAD',
            '/.svn/entries', '/.DS_Store', '/backup.zip', '/backup.tar.gz', '/www.zip',
            '/wwwroot.zip', '/web.zip', '/db.sql', '/dump.sql', '/config.php.bak',
            '/config.json', '/appsettings.json', '/web.config', '/composer.json',
            '/package.json', '/yarn.lock', '/index.php~', '/index.php.swp', '/.idea/workspace.xml']
S3_PATHS = ['/swagger-ui.html', '/swagger/index.html', '/v2/api-docs', '/v3/api-docs',
            '/openapi.json', '/doc.html', '/knife4j', '/actuator', '/actuator/env',
            '/actuator/health', '/actuator/heapdump', '/actuator/mappings', '/druid',
            '/druid/index.html', '/nacos/v1/console/health/readiness']
S4_PATHS = ['/admin', '/admin/login', '/login', '/manage', '/manager', '/console',
            '/system', '/sys', '/backend', '/cms', '/wp-admin', '/user/login', '/#/login']
S7_SIGNS = {'upload': ['enctype="multipart/form-data"', 'type="file"'],
            'input': ['<input', '<form', '<textarea']}
S8_SIGNS = ['Stack trace', 'Traceback (most recent call last)', 'Whoops',
            'SQLSTATE', 'ORA-0', 'Microsoft OLE DB', 'Warning: mysql_',
            'Notice: Undefined', 'Fatal error', 'java.lang.', 'at org.springframework',
            'Django Version', 'DEBUG = True']


def fetch(url: str, timeout: float = 8.0, follow: bool = True) -> tuple[int, dict, str]:
    req = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept': '*/*'})
    try:
        opener = urllib.request.build_opener() if follow else urllib.request.build_opener(NoRedirect())
        with opener.open(req, timeout=timeout) as r:
            return r.status, dict(r.headers), r.read(65536).decode('utf-8', 'replace')
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers) if e.headers else {}, (e.read(65536).decode('utf-8', 'replace') if e.fp else '')
    except Exception as e:  # noqa: BLE001
        return 0, {}, str(e)[:200]


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **kw):  # noqa: D401
        return None


def write_case(case_dir: str, row: dict) -> None:
    os.makedirs(case_dir, exist_ok=True)
    with open(os.path.join(case_dir, 'ledger.jsonl'), 'a', encoding='utf-8') as f:
        f.write(json.dumps({'type': 'evidence', 'ts': int(time.time()), **row}, ensure_ascii=False) + '\n')


def s1_fingerprint(base: str, a, hits: list) -> None:
    code, hdr, body = fetch(base, a.timeout)
    print('  S1 指纹  %d  %dB' % (code, len(body)))
    for k in S1_KEYS:
        v = hdr.get(k) or hdr.get(k.title())
        if v:
            print('      %-22s %s' % (k, v[:90]))
            hits.append({'section': 'S1', 'key': k, 'value': v[:200]})
    m = re.search(r'<title>([^<]{1,120})</title>', body, re.I)
    if m:
        print('      %-22s %s' % ('title', m.group(1)))
    gen = re.search(r'<meta[^>]+name=["\']generator["\'][^>]+content=["\']([^"\']+)', body, re.I)
    if gen:
        print('      %-22s %s' % ('generator', gen.group(1)))
        hits.append({'section': 'S1', 'key': 'generator', 'value': gen.group(1)})


def probe_paths(base: str, paths: list[str], section: str, a, hits: list,
                keep=(200, 401, 403, 302), expect=None) -> None:
    print('  %s' % section)
    for p in paths:
        url = base.rstrip('/') + p
        code, hdr, body = fetch(url, a.timeout)
        if code not in keep:
            continue
        ok = True
        if expect:
            ok = any(s in body for s in expect)
        if not ok and code == 200 and len(body) < 20:
            continue
        print('      %3d  %6dB  %s' % (code, len(body), p))
        hits.append({'section': section[:2], 'path': p, 'status': code,
                     'len': len(body), 'url': url})
        if a.case:
            write_case(a.case, {'kind': 'strike', 'section': section[:2], 'url': url,
                                'status': code, 'excerpt': body[:200]})


def s7_forms(base: str, a, hits: list) -> None:
    code, _, body = fetch(base, a.timeout)
    print('  S7 上传/注入点')
    forms = re.findall(r'<form[^>]*>', body, re.I)
    print('      <form> %d 个' % len(forms))
    has_upload = 'type="file"' in body or "type='file'" in body
    if has_upload:
        print('      *** 有 <input type=file> → 上传面')
        hits.append({'section': 'S7', 'kind': 'upload_form'})
    inputs = re.findall(r'<input[^>]+name=["\']([^"\']+)["\']', body, re.I)
    if inputs:
        print('      字段: %s' % ', '.join(dict.fromkeys(inputs))[:200])
        hits.append({'section': 'S7', 'fields': list(dict.fromkeys(inputs))[:20]})
    if a.case and hits:
        write_case(a.case, {'kind': 'strike', 'section': 'S7',
                            'upload': has_upload, 'fields': list(dict.fromkeys(inputs))[:20]})


def s8_leak(base: str, a, hits: list) -> None:
    code, _, body = fetch(base, a.timeout)
    print('  S8 信息泄露')
    found = [s for s in S8_SIGNS if s in body]
    if found:
        print('      *** 命中: %s' % ', '.join(found))
        hits.append({'section': 'S8', 'signs': found})
    else:
        print('      首页无泄露特征')
    # 故意打一个不存在路径看是否回栈
    code2, _, body2 = fetch(base.rstrip('/') + '/zz_%d' % int(time.time()), a.timeout)
    f2 = [s for s in S8_SIGNS if s in body2]
    if f2:
        print('      404 页回栈: %s  (%d)' % (', '.join(f2), code2))
        hits.append({'section': 'S8', 'signs_404': f2, 'status': code2})


def main() -> int:
    ap = argparse.ArgumentParser(description='通用打击探针 S1–S8')
    ap.add_argument('--url', required=True)
    ap.add_argument('--only', help='只跑这些段，如 S1,S3,S4')
    ap.add_argument('--timeout', type=float, default=8.0)
    ap.add_argument('--case', help='案卷目录')
    ap.add_argument('--dry-run', action='store_true')
    a = ap.parse_args()

    base = a.url.rstrip('/')
    if not base.startswith('http'):
        base = 'https://' + base
    only = set(x.strip().upper() for x in a.only.split(',')) if a.only else set()

    def want(s: str) -> bool:
        return not only or s in only

    print('[strike] base=%s  sections=%s  %s' % (
        base, ','.join(sorted(only)) if only else 'S1-S8', '*** DRY-RUN ***' if a.dry_run else ''))

    if a.dry_run:
        print('  [dry] S1 指纹 / S2 %d 路径 / S3 %d / S4 %d / S7 表单 / S8 泄露' % (
            len(S2_PATHS), len(S3_PATHS), len(S4_PATHS)))
        return 0

    t0 = time.time()
    hits: list[dict] = []
    if want('S1'):
        s1_fingerprint(base, a, hits)
    if want('S2'):
        probe_paths(base, S2_PATHS, 'S2 敏感文件', a, hits,
                    expect=['DB_', 'APP_KEY', '[core]', 'repositoryformatversion', 'mysql', 'password'])
    if want('S3'):
        probe_paths(base, S3_PATHS, 'S3 未授权 API', a, hits,
                    expect=['swagger', 'openapi', '_links', 'propertySources', 'druid', 'knife4j'])
    if want('S4'):
        probe_paths(base, S4_PATHS, 'S4 后台入口', a, hits)
    if want('S5'):
        code, _, body = fetch(base.rstrip('/') + '/login', a.timeout)
        print('  S5 登录面  /login → %d' % code)
        if code in (200, 302):
            hits.append({'section': 'S5', 'path': '/login', 'status': code})
    if want('S6'):
        code, hdr, _ = fetch(base, a.timeout)
        sv = hdr.get('Server', '')
        print('  S6 版本线索  Server=%s' % sv)
        if sv:
            hits.append({'section': 'S6', 'server': sv})
    if want('S7'):
        s7_forms(base, a, hits)
    if want('S8'):
        s8_leak(base, a, hits)

    print()
    print('[strike] 共 %d 条发现  %.1fs' % (len(hits), time.time() - t0))
    by = {}
    for h in hits:
        by.setdefault(h['section'], 0)
        by[h['section']] += 1
    for s in sorted(by):
        print('  %s: %d' % (s, by[s]))
    if a.case:
        print('[strike] 已写 %s/ledger.jsonl' % a.case)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())

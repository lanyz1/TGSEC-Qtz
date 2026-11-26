#!/usr/bin/env python3
# extract_client_api.py — 从 Web 前端产物里抽出真实 API 面
# 用法: python3 extract_client_api.py https://target.tld [--out DIR] [--max-chunks 60]
import re, sys, os, ssl, json, argparse, urllib.request, urllib.parse

UA = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/124.0'}
CTX = ssl.create_default_context(); CTX.check_hostname = False; CTX.verify_mode = ssl.CERT_NONE

PATTERNS = [
    ('base_url',   r'baseUrlApi\s*:\s*["\']([^"\']+)'),
    ('api_url',    r'(?:apiUrl|apiBase|API_BASE|baseUrl)\s*:\s*["\']([^"\']+)'),
    ('socket',     r'(?:serverUrl|socketUrl|wsUrl|SOCKET_URL)\s*:\s*["\']([^"\']+)'),
    ('namespace',  r'namespace\s*:\s*["\']([^"\']+)'),
    ('room_prefix',r'prefixRoom\s*:\s*["\']([^"\']+)'),
    ('route_const',r'([A-Z][A-Z0-9_]{3,40})\s*:\s*["\'](/[A-Za-z0-9_\-/$.:]{2,90})["\']'),
    ('call_path',  r'(?:postRequest|postShipRequest|postGuestRequest|httpClient\.(?:post|get)|\$\.(?:post|get|ajax))\(\s*["\']([^"\']{2,90})["\']'),
    ('api_literal',r'["\'](/(?:api|v\d+(?:\.\d+)?|[a-z]+/manage)/[A-Za-z0-9_\-/$.:]{2,90})["\']'),
    ('chunk',      r'(chunk-[A-Z0-9]{6,}\.js)'),
]


def fetch(url, timeout=30):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout, context=CTX) as r:
        return r.read().decode('utf-8', 'ignore')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('url')
    ap.add_argument('--out', default='./client_dump')
    ap.add_argument('--max-chunks', type=int, default=60)
    a = ap.parse_args()

    base = '{0.scheme}://{0.netloc}'.format(urllib.parse.urlparse(a.url))
    os.makedirs(a.out, exist_ok=True)

    html = fetch(a.url)
    open(os.path.join(a.out, 'index.html'), 'w').write(html)
    srcs = re.findall(r'<script[^>]+src=["\']([^"\']+)["\']', html)
    js_urls = []
    for s in srcs:
        u = urllib.parse.urljoin(a.url, s)
        if u.endswith('.js') or '.js?' in u:
            js_urls.append(u)

    # 从首屏 JS 里再解析懒加载 chunk
    chunks = set()
    for u in list(js_urls):
        try:
            t = fetch(u)
        except Exception:
            continue
        open(os.path.join(a.out, os.path.basename(u.split('?')[0])), 'w').write(t)
        for c in re.findall(PATTERNS[-1][1], t):
            chunks.add(c)

    for c in sorted(chunks)[:a.max_chunks]:
        for prefix in ('/app/', '/js/', '/web/', '/static/js/', '/assets/'):
            u = base + prefix + c
            try:
                t = fetch(u)
                open(os.path.join(a.out, c), 'w').write(t)
                break
            except Exception:
                continue

    found = {name: set() for name, _ in PATTERNS if name != 'chunk'}
    for fn in os.listdir(a.out):
        if not fn.endswith(('.js', '.html')):
            continue
        t = open(os.path.join(a.out, fn), encoding='utf-8', errors='ignore').read()
        for name, pat in PATTERNS:
            if name == 'chunk':
                continue
            for m in re.findall(pat, t):
                found[name].add(m if isinstance(m, str) else '|'.join(m))

    for name in found:
        if not found[name]:
            continue
        print('\n=== %s ===' % name)
        for v in sorted(found[name])[:120]:
            print('  ', v)

    print('\n[dumped] %s  files=%d  chunks=%d' % (a.out, len(os.listdir(a.out)), len(chunks)))


if __name__ == '__main__':
    main()

#!/usr/bin/env python3
# secret_scan.py — 通用密钥/凭据扫描器（"Generic keys" 类正则的实用重写版）
# 覆盖: JS / JSON / ENV / YAML / HTML / 源码文本
# 用法:
#   python3 secret_scan.py https://target.com/static/app.js
#   python3 secret_scan.py --dir /tmp/js --ext .js,.json,.env
#   python3 secret_scan.py a.js b.json --min-entropy 3.0 --full
import re, sys, os, json, math, argparse, urllib.request, ssl

SENS = (
    r'(?:(?:db|redis|mongo|mongodb|mysql|postgres|postgresql|amqp|smtp|ftp|ldap|rabbitmq|kafka)[_-]?url|'
    r'conn(?:ection)?[_-]?string|connectionstring|dsn|'
    r'access[_-]?key|api[_-]?key|apikey|app[_-]?key|appkey|app[_-]?secret|appsecret|client[_-]?secret|secret[_-]?key|'
    r'key|keys|secret|secrets|token|tokens|passwd|password|passphrase|pass|pwd|credential|credentials|auth)'
)
RX = re.compile(
    r'(?i)[\'"\s,{;(]?(?P<key>[A-Za-z0-9_.\-]{0,40}?' + SENS + r'[A-Za-z0-9_.\-]{0,24})'
    r'[\'"]?\s*(?P<sep>:=|\|\|:|=>|<=|[:=])\s*'
    r'(?P<q>[\'"`])?(?P<val>[A-Za-z0-9_\-\.=+/:@!$%^&*#~]{8,160})(?P=q)'
)
PLACEHOLDER = re.compile(
    r'(?i)example|xxxx|changeme|change[_-]?me|your[_-]|todo|null|undefined|'
    r'placeholder|sample|dummy|test|fake|redacted|\*\*\*|^0+$|^1+$'
)
NEG_KEYS = re.compile(r'(?i)public[_-]?key|publishable[_-]?key|captcha|recaptcha|site[_-]?key')


def entropy(s):
    if not s:
        return 0.0
    from collections import Counter
    c = Counter(s)
    n = len(s)
    return -sum(v / n * math.log2(v / n) for v in c.values())


def mask(v):
    if len(v) <= 10:
        return v[:3] + '*' * (len(v) - 3)
    return v[:4] + '*' * (len(v) - 8) + v[-4:]


def fetch(u, timeout=15):
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    req = urllib.request.Request(u, headers={'User-Agent': 'Mozilla/5.0'})
    return urllib.request.urlopen(req, timeout=timeout, context=ctx).read().decode('utf-8', 'ignore')


def is_noise(val):
    if val.startswith(('/', './', '../', 'http://schemas')):
        return True
    if not re.search(r'\d', val) and re.fullmatch(r'[a-z][a-z0-9_\-]{0,}', val):
        return True
    if not re.search(r'\d', val) and re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*', val) and len(val) < 24:
        return True
    return False


def scan(text, src, min_ent, full=False, max_hits=500):
    out, seen = [], set()
    for m in RX.finditer(text):
        key, val = m.group('key'), m.group('val')
        if PLACEHOLDER.search(val) or PLACEHOLDER.search(key):
            continue
        if NEG_KEYS.search(key):
            continue
        if is_noise(val):
            continue
        e = entropy(val)
        if e < min_ent:
            continue
        if (key.lower(), val) in seen:
            continue
        seen.add((key.lower(), val))
        line = text[:m.start()].count('\n') + 1
        out.append({
            'src': src, 'line': line, 'key': key,
            'value': val if full else mask(val),
            'entropy': round(e, 2), 'len': len(val),
        })
        if len(out) >= max_hits:
            break
    return out


def walk(d, exts):
    for root, _, files in os.walk(d):
        for f in files:
            if any(f.endswith(e) for e in exts):
                yield os.path.join(root, f)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('targets', nargs='*')
    ap.add_argument('--dir')
    ap.add_argument('--ext', default='.js,.json,.env,.yml,.yaml,.php,.txt,.map')
    ap.add_argument('--min-entropy', type=float, default=3.0)
    ap.add_argument('--full', action='store_true')
    ap.add_argument('--json', action='store_true')
    a = ap.parse_args()
    srcs = list(a.targets)
    if a.dir:
        srcs += list(walk(a.dir, tuple(x.strip() for x in a.ext.split(','))))
    hits = []
    for s in srcs:
        try:
            if str(s).startswith(('http://', 'https://')):
                text = fetch(s)
            else:
                text = open(s, encoding='utf-8', errors='ignore').read()
        except Exception as ex:
            print('[ERR] %s: %s' % (s, ex), file=sys.stderr)
            continue
        h = scan(text, s, a.min_entropy, a.full)
        hits += h
        if h and not a.json:
            print('[%d hits] %s' % (len(h), s))
            for x in h:
                print('  L%-5s %-28s %s  (H=%.2f,len=%d)' % (
                    x['line'], x['key'], x['value'], x['entropy'], x['len']))
    if a.json:
        print(json.dumps(hits, ensure_ascii=False, indent=1))
    print('TOTAL %d hits / %d sources' % (len(hits), len(srcs)), file=sys.stderr)


if __name__ == '__main__':
    main()

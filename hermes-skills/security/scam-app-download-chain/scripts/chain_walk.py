#!/usr/bin/env python3
"""Walk a CN scam-app download chain: redirect hops, mobileconfig pivot, APK variants, decoy triage.

Usage: python3 chain_walk.py <landing-url>
"""
import sys, re, hashlib, math, collections, zipfile, io
import requests

UA_ANDROID = ('Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 '
              '(KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36')
UA_WECHAT = ('Mozilla/5.0 (Linux; Android 13; V2309A Build/TP1A.220624.014; wv) '
             'AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/122.0.0.0 '
             'Mobile Safari/537.36 MicroMessenger/8.0.49')


def walk(url, ua=UA_ANDROID, max_hops=10):
    print(f'== walk {url}')
    last = None
    for i in range(max_hops):
        try:
            r = requests.get(url, allow_redirects=False, timeout=20, headers={'User-Agent': ua})
        except Exception as e:
            print('  ERR', e)
            return None
        loc = r.headers.get('Location', '')
        print(f'  [{i}] {url} -> {r.status_code} {r.headers.get("Content-Type", "")} {len(r.content)}B')
        if loc:
            print('       Location:', loc)
        last = r
        if not loc:
            return r
        url = requests.compat.urljoin(url, loc)
    return last


def mobileconfig(url):
    print(f'== mobileconfig {url}')
    try:
        r = requests.get(url, timeout=20)
    except Exception as e:
        print('  ERR', e)
        return
    txt = r.content.decode('utf-8', 'replace')
    for m in re.finditer(r'<key>(URL|TARGET_URL|PayloadIdentifier)</key>\s*<string>([^<]+)</string>', txt):
        print('  ', m.group(1), '=', m.group(2))
    urls = sorted(set(re.findall(r'https?://[A-Za-z0-9._~:/?#@!$&()*+,;=%-]{6,120}', txt)))
    for u in urls[:12]:
        print('   url:', u)


def entropy(blob):
    c = collections.Counter(blob)
    n = len(blob)
    return -sum(v / n * math.log2(v / n) for v in c.values())


def triage(data):
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
    except Exception as e:
        print('   not a zip:', e)
        return
    names = z.namelist()
    sig = [n for n in names if re.match(r'META-INF/.*\.(RSA|SF|MF)$', n)]
    print('   signature files:', sig if sig else 'NONE -> unsigned (decoy candidate)')
    cands = [n for n in names if n.startswith(('assets/', 'lib/')) and z.getinfo(n).file_size > 1_000_000]
    if cands:
        best = max(cands, key=lambda n: z.getinfo(n).file_size)
        blob = z.read(best)
        print(f'   largest payload: {best} {len(blob)}B entropy={entropy(blob):.3f} '
              f'(near 8.000 = random filler)')


def apk_probe(url):
    print(f'== apk probe {url}')
    hashes = {}
    for name, ua in [('android', UA_ANDROID), ('wechat', UA_WECHAT)]:
        try:
            r = requests.get(url, headers={'User-Agent': ua}, timeout=90)
        except Exception as e:
            print('  ', name, 'ERR', e)
            continue
        md5 = hashlib.md5(r.content).hexdigest()
        hashes[name] = md5
        print(f'  {name}: {r.status_code} {len(r.content)}B md5={md5} ct={r.headers.get("Content-Type", "")}')
        if r.content[:2] == b'PK':
            triage(r.content)
    if len(set(hashes.values())) > 1:
        print('  [!] md5 differs across UA -> per-visitor/geo payload')


if __name__ == '__main__':
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    landing = sys.argv[1].rstrip('/')
    walk(landing)
    # common siblings served next to the landing
    for p in ('/index.html', '/app', '/down'):
        try:
            x = requests.get(landing + p, allow_redirects=False, timeout=10, headers={'User-Agent': UA_ANDROID})
            if x.status_code not in (301, 302, 404):
                print(f'  extra path {p} -> {x.status_code} {x.headers.get("Content-Type", "")}')
        except Exception:
            pass
    # iOS profile pivot
    for p in ('/ios.mobileconfig', '/app.mobileconfig', '/install.mobileconfig'):
        try:
            x = requests.get(landing + p, allow_redirects=False, timeout=10)
            if x.status_code == 200:
                mobileconfig(landing + p)
                break
        except Exception:
            pass
    # following the chain to the APK and probing it
    r = walk(landing)
    if r is not None and r.content[:2] == b'PK':
        triage(r.content)
    elif r is not None and r.headers.get('Content-Type', '').startswith(('application/vnd.android', 'application/octet')):
        apk_probe(r.url)

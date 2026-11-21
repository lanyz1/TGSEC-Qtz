#!/usr/bin/env python3
"""多 CDN 主机分片拉取二进制资产（KYC 证件图 / 视频 / 附件）。

用法:
  python3 multihost_asset_pull.py \
      --manifest adminloot/verify_logs_all.json \
      --field id_card_front \
      --out kyc_prod \
      --hosts https://a.example.com https://b.example.com https://c.example.com \
      --workers 24 --min-free-gb 1.2

设计要点（每条都对应一次踩坑）:
  * 先抽 20 条算平均字节数 x 总数，打印预估体积 vs 空闲磁盘；装不下直接退出，
    不要边拉边发现盘满。
  * URL 只取路径部分，逐请求在多个 host 间随机轮换——不同 CDN 的静态限速互相独立，
    单域名 5/s 三域名可到 24-40/s。
  * 已存在且 >1024 字节即跳过，断点续跑不依赖额外 state 文件。
  * 每批检查 statvfs，低于 --min-free-gb 记 nospace 并停止，不把盘写满后拖死别的任务。
  * 拉完做单线程补拉：缺失清单逐条串行重试，并优先用 manifest 里那条原始 URL 的 host
    （高并发下的超时漏网只能靠慢速重试捞回；只按规范化 host 拼会一直 404）。
  * 主次两类（证件正面 / 反面）要分两次跑，先跑信息密度高的那一类——交替入队会在
    两类都拉一半时耗尽磁盘，最重要的一面反而拿不到全集。
"""
import argparse
import json
import os
import random
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

import requests
import urllib3

urllib3.disable_warnings()
UA = {'User-Agent': 'Mozilla/5.0'}


def load_items(path, field):
    d = json.load(open(path, encoding='utf-8'))
    rows = d.get('data') if isinstance(d, dict) else d
    if isinstance(rows, dict):
        rows = rows.get('list') or rows.get('data') or []
    items, seen = [], set()
    for r in rows:
        v = r.get(field)
        if not v or not isinstance(v, str) or '/' not in v:
            continue
        url = v if v.startswith('http') else '/' + v.lstrip('/')
        name = url.rsplit('/', 1)[-1]
        if name in seen:
            continue
        seen.add(name)
        items.append((name, url))
    return items


def path_of(url):
    i = url.find('/storage/')
    return url[i:] if i >= 0 else '/' + url.lstrip('/')


def free_gb():
    st = os.statvfs('/')
    return st.f_bavail * st.f_frsize / 1024 ** 3


def estimate(items, hosts, reserve_gb=1.5):
    sample = random.sample(items, min(20, len(items)))
    tot = 0
    for _name, url in sample:
        for h in hosts:
            try:
                r = requests.get(h + path_of(url), timeout=30, verify=False, headers=UA)
                if r.status_code == 200 and len(r.content) > 1024:
                    tot += len(r.content)
                    break
            except Exception:
                continue
    avg = tot // max(1, len(sample))
    est = avg * len(items) / 1024 ** 3
    print('[estimate] %d items, avg %.0f B -> %.2f GB, free %.2f GB'
          % (len(items), avg, est, free_gb()), flush=True)
    if est > free_gb() - reserve_gb:
        print('[estimate] NOT ENOUGH DISK — narrow the field set or free space first', flush=True)
        return False
    return True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--manifest', required=True)
    ap.add_argument('--field', required=True, help='e.g. id_card_front / id_card_back')
    ap.add_argument('--out', required=True)
    ap.add_argument('--hosts', nargs='+', required=True)
    ap.add_argument('--workers', type=int, default=24)
    ap.add_argument('--min-free-gb', type=float, default=1.2)
    ap.add_argument('--skip-estimate', action='store_true')
    a = ap.parse_args()

    os.makedirs(a.out, exist_ok=True)
    items = load_items(a.manifest, a.field)
    print('[load] %d unique items from %s:%s' % (len(items), a.manifest, a.field), flush=True)
    if not items:
        sys.exit('no items — check --field name')
    if not a.skip_estimate and not estimate(items, a.hosts):
        sys.exit(2)

    lock = threading.Lock()
    st = {'ok': 0, 'skip': 0, 'fail': 0, 'nospace': 0, 'bytes': 0}
    t0 = time.time()

    def fetch(item):
        name, url = item
        dst = os.path.join(a.out, name)
        if os.path.exists(dst) and os.path.getsize(dst) > 1024:
            with lock:
                st['skip'] += 1
            return
        if free_gb() < a.min_free_gb:
            with lock:
                st['nospace'] += 1
            return
        hosts = a.hosts[:]
        random.shuffle(hosts)
        for h in hosts:
            try:
                r = requests.get(h + path_of(url), timeout=45, verify=False, headers=UA)
                if r.status_code == 200 and len(r.content) > 1024:
                    with open(dst, 'wb') as f:
                        f.write(r.content)
                    with lock:
                        st['ok'] += 1
                        st['bytes'] += len(r.content)
                    return
            except Exception:
                continue
        with lock:
            st['fail'] += 1

    n = 0
    with ThreadPoolExecutor(max_workers=a.workers) as ex:
        futs = [ex.submit(fetch, i) for i in items]
        for f in as_completed(futs):
            n += 1
            if n % 1000 == 0:
                el = time.time() - t0
                print('[pull] %d/%d ok=%d skip=%d fail=%d nospace=%d %.0f/s %.2fGB free=%.1fG'
                      % (n, len(items), st['ok'], st['skip'], st['fail'], st['nospace'],
                         n / max(el, 1), st['bytes'] / 1024 ** 3, free_gb()), flush=True)
            if st['nospace'] > 50:
                print('[pull] disk guard tripped, stopping', flush=True)
                for ff in futs:
                    ff.cancel()
                break

    have = set(os.listdir(a.out))
    missing = [i for i in items if i[0] not in have]
    cov = len(items) - len(missing)
    print('[verify] coverage %d/%d = %.2f%%, missing %d'
          % (cov, len(items), cov / len(items) * 100, len(missing)), flush=True)

    ok2, still = 0, []
    for name, url in missing:
        dst = os.path.join(a.out, name)
        got = False
        cands = ([url] if url.startswith('http') else []) + [h + path_of(url) for h in a.hosts]
        for u in cands:
            try:
                r = requests.get(u, timeout=50, verify=False, headers=UA)
                if r.status_code == 200 and len(r.content) > 1024:
                    with open(dst, 'wb') as f:
                        f.write(r.content)
                    ok2 += 1
                    got = True
                    break
            except Exception:
                continue
        if not got:
            still.append({'file': name, 'url': url})
        time.sleep(0.15)
    print('[retry] recovered %d, still missing %d' % (ok2, len(still)), flush=True)
    json.dump(still, open(os.path.join(a.out, '_MISSING.json'), 'w'),
              ensure_ascii=False, indent=1)

    final_cov = len([i for i in items if i[0] in set(os.listdir(a.out))])
    print('[final] coverage %d/%d = %.2f%% — report this number, not "full"'
          % (final_cov, len(items), final_cov / len(items) * 100), flush=True)


if __name__ == '__main__':
    main()

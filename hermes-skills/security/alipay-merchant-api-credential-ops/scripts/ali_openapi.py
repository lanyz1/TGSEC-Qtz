#!/usr/bin/env python3
"""支付宝商户 OpenAPI 凭据作业器 — 证书模式签名 / 零资金权限探针 / 官方账单下载。

依赖: requests, cryptography, urllib3

用法:
  # 1) 探针: 验签是否有效 + 该 app 是否有转账权限（零资金、零副作用）
  python3 ali_openapi.py probe --app-id 2021006xxxxxxxxx \
      --key-file key.txt --app-cert app.crt --root-cert root.crt

  # 2) 拉官方对账单（含买家姓名尾字+手机号）
  python3 ali_openapi.py bill --app-id 2021006xxxxxxxxx \
      --key-file key.txt --app-cert app.crt --root-cert root.crt \
      --date 2026-10-27 --outdir bills/

  # 3) 查一笔真实转账
  python3 ali_openapi.py transfer-query --out-biz-no db8105... \
      --app-id ... --key-file ... --app-cert ... --root-cert ...

  # 4) 批量探针（list 每行 id,app_id,keyfile,appcert,rootcert）
  python3 ali_openapi.py batch --list apps.txt --out ali_batch.jsonl --workers 8

key-file 支持两种格式：裸 base64（PKCS#8，后台里那种 1624 字符的串）或完整 PEM。
"""
import argparse, base64, datetime, hashlib, json, os, re, threading, time, zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed

import requests, urllib3
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding

urllib3.disable_warnings()
GATEWAY = 'https://openapi.alipay.com/gateway.do'
OID_SHA256_RSA = '1.2.840.113549.1.1.11'
FAKE_PAYEE = 'zzz_not_exist_9911@nowhere.example'


# ---------- 密钥 / 证书 ----------
def load_private_key(path_or_b64, is_path=True):
    s = open(path_or_b64).read() if is_path else path_or_b64
    s = s.strip()
    if 'BEGIN' in s:
        pem = s.encode()
    else:
        body = ''.join(s.split())
        pem = ('-----BEGIN PRIVATE KEY-----\n'
               + '\n'.join(body[i:i + 64] for i in range(0, len(body), 64))
               + '\n-----END PRIVATE KEY-----\n').encode()
    return serialization.load_pem_private_key(pem, password=None)


def cert_sn(cert):
    """app_cert_sn = md5(issuer 的 RFC4514 串 + 序列号十进制)"""
    return hashlib.md5((cert.issuer.rfc4514_string() + str(cert.serial_number)).encode()).hexdigest()


def root_cert_sn(path):
    """根证书包：只取 SHA256WithRSA 那些证书的 SN，用 _ 拼接；SM2 等一律跳过。"""
    raw = open(path, 'rb').read().decode('utf-8', 'ignore')
    blocks = re.findall(r'-----BEGIN CERTIFICATE-----.*?-----END CERTIFICATE-----', raw, re.S)
    sns = []
    for b in blocks:
        try:
            c = x509.load_pem_x509_certificate(b.encode())
        except Exception:
            continue                       # 国密/畸形证书直接跳
        if c.signature_algorithm_oid.dotted_string != OID_SHA256_RSA:
            continue
        sns.append(cert_sn(c))
    return '_'.join(sns)


def sign_params(params, key):
    items = sorted((k, v) for k, v in params.items() if v not in (None, '') and k != 'sign')
    content = '&'.join('%s=%s' % (k, v) for k, v in items)
    sig = key.sign(content.encode('utf-8'), padding.PKCS1v15(), hashes.SHA256())
    return base64.b64encode(sig).decode()


# ---------- 客户端 ----------
class AliClient:
    def __init__(self, app_id, key, app_cert_sn, root_sn, timeout=25):
        self.app_id = app_id
        self.key = key
        self.extra = {'app_cert_sn': app_cert_sn, 'alipay_root_cert_sn': root_sn}
        self.timeout = timeout
        self.s = requests.Session()
        self.s.trust_env = False          # 别让本机 http_proxy 把请求搅了

    @classmethod
    def from_files(cls, app_id, key_file, app_cert, root_cert):
        key = load_private_key(key_file, is_path=True)
        app = x509.load_pem_x509_certificate(open(app_cert, 'rb').read())
        return cls(app_id, key, cert_sn(app), root_cert_sn(root_cert))

    def call(self, method, biz, extra=None):
        p = {
            'app_id': self.app_id, 'method': method, 'format': 'JSON', 'charset': 'utf-8',
            'sign_type': 'RSA2', 'version': '1.0',
            'timestamp': (datetime.datetime.utcnow() + datetime.timedelta(hours=8))
                          .strftime('%Y-%m-%d %H:%M:%S'),
            'biz_content': json.dumps(biz, ensure_ascii=False, separators=(',', ':')),
        }
        p.update(self.extra)
        if extra:
            p.update(extra)
        p['sign'] = sign_params(p, self.key)
        try:
            r = self.s.post(GATEWAY, data=p, timeout=self.timeout, verify=False)
            return json.loads(r.text)
        except Exception as e:
            return {'_error': '%s: %s' % (type(e).__name__, e)}

    def _resp(self, raw):
        if '_error' in raw:
            return {'code': 'NET', 'sub_code': '', 'sub_msg': raw['_error'], 'body': {}}
        body = list(raw.values())[0] if isinstance(raw, dict) else {}
        return {'code': body.get('code', ''), 'sub_code': body.get('sub_code', ''),
                'sub_msg': (body.get('sub_msg') or body.get('msg') or '')[:120], 'body': body}

    # ---- 三步阶梯 ----
    def probe(self):
        out = {}
        q = self._resp(self.call('alipay.trade.query', {'out_trade_no': '99887766554433'}))
        out['liveness'] = {'sub_code': q['sub_code'], 'sub_msg': q['sub_msg'],
                           'live': q['sub_code'] == 'ACQ.TRADE_NOT_EXIST'}
        if not out['liveness']['live']:
            out['transfer'] = {'tested': False}
            return out
        biz = {
            'out_biz_no': 'PRB%013d' % (int(time.time() * 1000) % 10 ** 13),
            'trans_amount': '0.01', 'product_code': 'TRANS_ACCOUNT_NO_PWD',
            'biz_scene': 'DIRECT_TRANSFER', 'order_title': 'probe',
            'payee_info': {'identity': FAKE_PAYEE, 'identity_type': 'ALIPAY_LOGON_ID', 'name': '测试'},
            'remark': 'probe',
        }
        t = self._resp(self.call('alipay.fund.trans.uni.transfer', biz))
        out['transfer'] = {'tested': True, 'sub_code': t['sub_code'], 'sub_msg': t['sub_msg'],
                           'can_pay': t['sub_code'] in ('PAYEE_NOT_EXIST', 'ORDER_NOT_EXIST')}
        return out

    def transfer_query(self, out_biz_no):
        biz = {'out_biz_no': out_biz_no, 'product_code': 'TRANS_ACCOUNT_NO_PWD',
               'biz_scene': 'DIRECT_TRANSFER'}
        return self._resp(self.call('alipay.fund.trans.common.query', biz))

    # ---- 官方账单 ----
    def bill(self, date, outdir='bills', bill_type='trade'):
        r = self._resp(self.call('alipay.data.dataservice.bill.downloadurl.query',
                                 {'bill_type': bill_type, 'bill_date': date}))
        url = (r.get('body') or {}).get('bill_download_url')
        if not url:
            return {'date': date, 'ok': False, 'sub_code': r['sub_code'], 'sub_msg': r['sub_msg']}
        resp = self.s.get(url, timeout=60, verify=False)   # token 一次性，立刻下
        os.makedirs(outdir, exist_ok=True)
        fn = os.path.join(outdir, '%s_%s.csv.zip' % (self.app_id, date.replace('-', '')))
        open(fn, 'wb').write(resp.content)
        rows, headers = parse_bill_zip(fn)
        return {'date': date, 'ok': True, 'file': fn, 'bytes': len(resp.content),
                'rows': len(rows), 'headers': headers, 'sample': rows[:2]}


def parse_bill_zip(path):
    """支付宝账单 zip -> 明细行。字段 tab 分隔、值尾常带逗号。"""
    z = zipfile.ZipFile(path)
    rows, headers = [], []
    for name in z.namelist():
        if not name.lower().endswith('.csv'):
            continue
        text = z.read(name).decode('gbk', 'ignore')
        for line in text.splitlines():
            if not line or line.startswith('#'):
                continue
            cols = [c.strip().strip(',').strip() for c in line.split('\t')]
            if cols and '支付宝交易号' in cols[0]:
                headers = cols
                continue
            if cols and re.match(r'^\d{18,}$', cols[0]):
                rows.append(dict(zip(headers, cols)) if headers else cols)
    return rows, headers


# ---------- CLI ----------
def _client(a):
    return AliClient.from_files(a.app_id, a.key_file, a.app_cert, a.root_cert)


def main():
    ap = argparse.ArgumentParser(description='支付宝商户 OpenAPI 凭据作业器')
    sub = ap.add_subparsers(dest='cmd', required=True)

    def common(p):
        p.add_argument('--app-id', required=True)
        p.add_argument('--key-file', required=True, help='裸 base64 或 PEM 文件')
        p.add_argument('--app-cert', required=True)
        p.add_argument('--root-cert', required=True)

    p = sub.add_parser('probe', help='验签 + 转账权限（零资金）'); common(p)
    p = sub.add_parser('bill', help='拉官方对账单'); common(p)
    p.add_argument('--date', required=True); p.add_argument('--outdir', default='bills')
    p = sub.add_parser('transfer-query'); common(p); p.add_argument('--out-biz-no', required=True)
    p = sub.add_parser('batch', help='批量探针，list 每行 id,app_id,keyfile,appcert,rootcert')
    p.add_argument('--list', required=True); p.add_argument('--out', default='ali_batch.jsonl')
    p.add_argument('--workers', type=int, default=8)

    a = ap.parse_args()
    if a.cmd == 'probe':
        print(json.dumps(_client(a).probe(), ensure_ascii=False, indent=2))
    elif a.cmd == 'transfer-query':
        print(json.dumps(_client(a).transfer_query(a.out_biz_no), ensure_ascii=False, indent=2))
    elif a.cmd == 'bill':
        r = _client(a).bill(a.date, a.outdir); r.pop('sample', None)
        print(json.dumps(r, ensure_ascii=False, indent=2))
    elif a.cmd == 'batch':
        tasks = [l.strip().split(',') for l in open(a.list) if l.strip() and not l.startswith('#')]
        done = set()
        if os.path.exists(a.out):
            for l in open(a.out):
                try: done.add(json.loads(l)['id'])
                except Exception: pass
        todo = [t for t in tasks if t[0] not in done]
        lock = threading.Lock(); fh = open(a.out, 'a')
        print('todo', len(todo), 'workers', a.workers, flush=True)

        def work(t):
            cid, app_id, kf, ac, rc = t[:5]
            try:
                r = AliClient.from_files(app_id, kf, ac, rc).probe()
                r = {'id': cid, 'app_id': app_id, **r}
            except Exception as e:
                r = {'id': cid, 'app_id': app_id, 'error': '%s: %s' % (type(e).__name__, e)}
            with lock:
                fh.write(json.dumps(r, ensure_ascii=False) + '\n'); fh.flush()
            return r

        live = pay = 0
        with ThreadPoolExecutor(max_workers=a.workers) as ex:
            for f in as_completed([ex.submit(work, t) for t in todo]):
                r = f.result()
                live += 1 if r.get('liveness', {}).get('live') else 0
                pay += 1 if r.get('transfer', {}).get('can_pay') else 0
        print(json.dumps({'total': len(todo), 'live': live, 'can_pay': pay}, ensure_ascii=False))


if __name__ == '__main__':
    main()

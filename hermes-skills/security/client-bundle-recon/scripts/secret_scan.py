#!/usr/bin/env python3
# secret_scan.py — 通用凭据 + AI 厂商 key 扫描器（双通道）
# 通道1: 变量名上下文 KV；通道2: 裸 key 前缀（无变量名也能抓）
# 用法:
#   python3 secret_scan.py --dir ./client_dump --ext .js,.map,.json --full
#   python3 secret_scan.py https://target/static/app.js --ai-only
import re, sys, os, json, math, argparse, urllib.request, ssl
from collections import Counter

SENS = (
 r'(?:(?:db|redis|mongo|mongodb|mysql|postgres|postgresql|amqp|smtp|ftp|ldap|rabbitmq|kafka)[_-]?url|'
 r'conn(?:ection)?[_-]?string|connectionstring|dsn|'
 r'access[_-]?key|api[_-]?key|apikey|app[_-]?key|appkey|app[_-]?secret|appsecret|client[_-]?secret|secret[_-]?key|'
 r'key|keys|secret|secrets|token|tokens|passw(?:or)?d|passphrase|pass|pwd|credential|credentials|auth)'
)
V = r'[A-Za-z0-9_\-\.=+/:@!$%^&*#~]{8,200}'
RX = re.compile(
    r'(?i)[\'"\s,{;(]?(?P<key>[A-Za-z0-9_.\-]{0,40}?' + SENS + r'[A-Za-z0-9_.\-]{0,24})'
    r'[\'"]?\s*(?P<sep>:=|\|\|:|=>|<=|[:=])\s*'
    r'(?:(?P<q>[\'"`])(?P<v1>' + V + r')(?P=q)|(?P<v2>' + V + r'))'
)

AI_PATTERNS = [
    ('anthropic',      re.compile(r'sk-ant-(?:api|admin|sid)\d{2}-[A-Za-z0-9_\-]{40,200}')),
    ('openrouter',     re.compile(r'sk-or-v1-[a-f0-9]{64}')),
    ('openai-proj',    re.compile(r'sk-proj-[A-Za-z0-9_\-]{40,200}')),
    ('openai-svc',     re.compile(r'sk-svcacct-[A-Za-z0-9_\-]{40,200}')),
    ('openai-admin',   re.compile(r'sk-admin-[A-Za-z0-9_\-]{40,200}')),
    ('perplexity',     re.compile(r'pplx-[A-Za-z0-9]{40,60}')),
    ('xai',            re.compile(r'xai-[A-Za-z0-9]{60,200}')),
    ('groq',           re.compile(r'gsk_[A-Za-z0-9]{40,60}')),
    ('replicate',      re.compile(r'r8_[A-Za-z0-9]{30,45}')),
    ('huggingface',    re.compile(r'hf_[A-Za-z0-9]{30,40}')),
    ('google',         re.compile(r'AIza[0-9A-Za-z_\-]{35}')),
    ('fireworks',      re.compile(r'fw_[A-Za-z0-9]{20,40}')),
    ('elevenlabs',     re.compile(r'sk_[a-f0-9]{40,64}')),
    ('openai-legacy',  re.compile(r'sk-[A-Za-z0-9]{40,60}')),
    ('aws-akid',       re.compile(r'(?:AKIA|ASIA)[0-9A-Z]{16}')),
    ('github-pat',     re.compile(r'gh[pousr]_[A-Za-z0-9]{36,255}')),
    ('slack',          re.compile(r'xox[baprs]-[0-9A-Za-z\-]{10,72}')),
    ('stripe',         re.compile(r'(?:sk|rk|pk)_(?:live|test)_[0-9A-Za-z]{20,99}')),
    ('telegram-bot',   re.compile(r'\d{8,10}:[A-Za-z0-9_\-]{35}')),
]

PLACEHOLDER = re.compile(r'(?i)example|xxxx|changeme|change[_-]?me|your[_-]|todo|null|undefined|'
                         r'placeholder|sample|dummy|test|fake|redacted|\*\*\*|^0+$|^1+$')
NEG_KEYS = re.compile(r'(?i)public[_-]?key|publishable[_-]?key|captcha|recaptcha|site[_-]?key')
KEY_TAIL = re.compile(r'(?i)(key|keys|secret|secrets|token|tokens|passw(?:or)?d|passphrase|pass|pwd|'
                      r'credential|credentials|auth|url|dsn|string)$')
NAME_PROV = [(r'deepseek', 'deepseek'), (r'moonshot|kimi', 'moonshot'), (r'dashscope|qwen|bailian', 'dashscope'),
             (r'zhipu|glm|bigmodel', 'zhipu'), (r'minimax', 'minimax'), (r'doubao|volc|ark', 'volcengine'),
             (r'hunyuan', 'tencent'), (r'qianfan|ernie|baidu', 'baidu'), (r'azure', 'azure-openai'),
             (r'together', 'together'), (r'mistral', 'mistral'), (r'cohere', 'cohere'),
             (r'stability', 'stability'), (r'assemblyai', 'assemblyai'), (r'deepinfra', 'deepinfra'),
             (r'ollama|lmstudio|vllm', 'self-hosted')]


def entropy(s):
    if not s:
        return 0.0
    n = len(s)
    return -sum(v / n * math.log2(v / n) for v in Counter(s).values())


def mask(v):
    if len(v) <= 10:
        return v[:3] + '*' * (len(v) - 3)
    return v[:4] + '*' * (len(v) - 8) + v[-4:]


def fetch(u, timeout=15):
    ctx = ssl.create_default_context(); ctx.check_hostname = False; ctx.verify_mode = ssl.CERT_NONE
    req = urllib.request.Request(u, headers={'User-Agent': 'Mozilla/5.0'})
    return urllib.request.urlopen(req, timeout=timeout, context=ctx).read().decode('utf-8', 'ignore')


def is_noise(val):
    if val.startswith(('/', './', '../', 'http://schemas', '=')):
        return True
    if re.search(r'&&|\|\||===|!==|=>', val):
        return True
    if re.fullmatch(r'[A-Za-z_$][\w$]*(?:\.[A-Za-z_$][\w$]*)+', val):
        return True
    if not re.search(r'\d', val) and re.fullmatch(r'[a-z][a-z0-9_\-]{0,}', val):
        return True
    if not re.search(r'\d', val) and re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*', val) and len(val) < 24:
        return True
    return False


def infer_prov(key):
    kl = key.lower()
    for pat, prov in NAME_PROV:
        if re.search(pat, kl):
            return prov
    return ''


def scan(text, src, min_ent=3.0, full=False, max_hits=1000):
    out, seen, spans = [], set(), []
    for prov, rx in AI_PATTERNS:
        for m in rx.finditer(text):
            s, e = m.span()
            if any(s < e2 and e > s2 for s2, e2 in spans):
                continue
            val = m.group(0)
            if PLACEHOLDER.search(val):
                continue
            spans.append((s, e))
            k = (prov, val)
            if k in seen:
                continue
            seen.add(k)
            back = text[max(0, s - 120):s]
            mm = re.findall(r'([A-Za-z_][A-Za-z0-9_]{1,40})\s*[:=]\s*[\'"`]?\s*$', back)
            label = mm[-1] if mm else '[%s]' % prov
            out.append({'src': src, 'line': text[:s].count('\n') + 1, 'key': label, 'provider': prov,
                        'value': val if full else mask(val), 'entropy': round(entropy(val), 2), 'len': len(val)})
    for m in RX.finditer(text):
        s, e = m.span()
        if any(s < e2 and e > s2 for s2, e2 in spans):
            continue
        key = m.group('key')
        val = m.group('v1') or m.group('v2')
        if not val:
            continue
        if not KEY_TAIL.search(key):
            continue
        if PLACEHOLDER.search(val) or PLACEHOLDER.search(key):
            continue
        if NEG_KEYS.search(key):
            continue
        if is_noise(val):
            continue
        ev = entropy(val)
        if ev < min_ent:
            continue
        k = (key.lower(), val)
        if k in seen:
            continue
        seen.add(k)
        out.append({'src': src, 'line': text[:m.start('key')].count('\n') + 1, 'key': key,
                    'provider': infer_prov(key), 'value': val if full else mask(val),
                    'entropy': round(ev, 2), 'len': len(val)})
    out.sort(key=lambda x: x['line'])
    return out[:max_hits]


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
    ap.add_argument('--ai-only', action='store_true')
    a = ap.parse_args()
    srcs = list(a.targets)
    if a.dir:
        srcs += list(walk(a.dir, tuple(x.strip() for x in a.ext.split(','))))
    hits = []
    for s in srcs:
        try:
            text = fetch(s) if str(s).startswith(('http://', 'https://')) else open(s, encoding='utf-8', errors='ignore').read()
        except Exception as ex:
            print('[ERR] %s: %s' % (s, ex), file=sys.stderr)
            continue
        h = scan(text, s, a.min_entropy, a.full)
        if a.ai_only:
            h = [x for x in h if x['provider']]
        hits += h
        if h and not a.json:
            print('[%d hits] %s' % (len(h), s))
            for x in h:
                print('  L%-5s %-16s %-26s %s  (H=%.2f,len=%d)' % (x['line'], x['provider'] or 'kv', x['key'], x['value'], x['entropy'], x['len']))
    if a.json:
        print(json.dumps(hits, ensure_ascii=False, indent=1))
    print('TOTAL %d hits / %d sources' % (len(hits), len(srcs)), file=sys.stderr)


if __name__ == '__main__':
    main()

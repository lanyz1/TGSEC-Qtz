#!/usr/bin/env python3
# 增量验证 masscan 结果：JSON 指纹命中落盘去重，可重启追新行
# 用法: python3 verify_incr.py <masscan_oG.txt> [out.jsonl]
import sys, json, re, time, concurrent.futures, subprocess
from collections import Counter

src = sys.argv[1]
out = sys.argv[2] if len(sys.argv) > 2 else src.replace('.txt', '_verified.jsonl')
done = set()
try:
    with open(out) as f:
        for line in f:
            try: done.add(tuple(json.loads(line)['t']))
            except Exception: pass
except Exception: pass

_pat = re.compile(r'Host:\s*(\S+)\s*\(\S*\)\s*Ports:\s*(\d+)/open')

def read_targets():
    seen = []
    with open(src) as f:
        for line in f:
            m = _pat.search(line)
            if m:
                t = (m.group(1), int(m.group(2)))
                if t not in done and t not in seen:
                    seen.append(t)
    return seen

def probe(t):
    ip, port = t
    p = f"/tmp/hp_{ip}_{port}"
    try:
        r = subprocess.run(
            ['curl','-sk','--max-time','6','--connect-timeout','4','-L',
             '-A','Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/125.0',
             '-D','-','-o',p, f'http://{ip}:{port}/'],
            capture_output=True, text=True, timeout=12)
        hdr = r.stdout
        body = ''
        try: body = open(p,'rb').read(8000).decode('utf-8','ignore')
        except Exception: pass
        m = re.search(r'HTTP/\S+ (\d{3})', hdr)
        code = m.group(1) if m else 'NONE'
        low = (body + hdr).lower()
        fp = []
        if 'jupyter' in low: fp.append('JUPYTER')
        if '/api/kernels' in low: fp.append('KERNELS')
        if 'jupyterhub' in low: fp.append('HUB')
        if 'gradio' in low: fp.append('GRADIO')
        if 'stable-diffusion' in low or 'sd-webui' in low: fp.append('SD')
        if 'kubeflow' in low: fp.append('KUBEFLOW')
        if 'ray' in low and 'dashboard' in low: fp.append('RAY')
        if 'tensorboard' in low: fp.append('TB')
        if 'gpustack' in low: fp.append('GPUSTACK')
        if 'open-webui' in low or 'openwebui' in low: fp.append('OPENWEBUI')
        if 'mlflow' in low: fp.append('MLFLOW')
        if 'comfy' in low: fp.append('COMFY')
        if 'fooocus' in low: fp.append('FOOOCUS')
        if 'kohya' in low or 'sd-trainer' in low or 'lora-scripts' in low: fp.append('KOYHA')
        if 'ollama' in low: fp.append('OLLAMA')
        if 'text-generation' in low and 'webui' in low: fp.append('TGWUI')
        if 'vllm' in low: fp.append('VLLM')
        if 'langflow' in low: fp.append('LANGFLOW')
        if 'flowise' in low: fp.append('FLOWISE')
        if 'litellm' in low: fp.append('LITELLM')
        return {'t': t, 'code': code, 'fp': fp, 'snip': re.sub(r'\s+',' ',body)[:100]}
    except Exception as e:
        return {'t': t, 'code': 'ERR', 'fp': [], 'snip': str(e)[:50]}

fout = open(out, 'a')
hits = 0
while True:
    ts = read_targets()
    if not ts:
        print("[*] no new targets, sleep 60", flush=True)
        time.sleep(60)
        continue
    print(f"[*] batch {len(ts)}", flush=True)
    with concurrent.futures.ThreadPoolExecutor(max_workers=60) as ex:
        for r in ex.map(probe, ts):
            fout.write(json.dumps(r, ensure_ascii=False) + '\n')
            done.add(tuple(r['t']))
            if r['fp']:
                hits += 1
                print(f"[+] {r['t'][0]}:{r['t'][1]} HTTP{r['code']} {'/'.join(r['fp'])} :: {r['snip'][:80]}", flush=True)
    fout.flush()
    time.sleep(10)

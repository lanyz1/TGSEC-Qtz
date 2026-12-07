#!/usr/bin/env python3
# jprobe: 判别真 Jupyter（蜜罐过滤）。判据：
#   kernel POST 201 + id 是 uuid + GET /api/kernels 能列出它
#   或 terminal POST 201 + GET /api/terminals 能列出
#   或 contents PUT 后 GET 时间戳为动态(非固定)
# 用法: python3 jprobe.py <verified.jsonl>   （读 verify_incr.py 产出的命中文件）
import sys, json, time, urllib.request, urllib.error, uuid as uuidlib

def req(base, path, method="GET", data=None, headers=None, timeout=12):
    h = {"User-Agent": "Mozilla/5.0", "Accept": "application/json"}
    if headers: h.update(headers)
    body = json.dumps(data).encode() if data is not None else None
    r = urllib.request.Request(base + path, data=body, headers=h, method=method)
    try:
        resp = urllib.request.urlopen(r, timeout=timeout)
        return resp.status, resp.read().decode("utf-8", "ignore")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "ignore")
    except Exception as e:
        return 0, str(e)[:100]

def is_uuid(s):
    try:
        uuidlib.UUID(s); return True
    except Exception:
        return False

def probe(ip, port):
    base = f"http://{ip}:{port}"
    verdicts = []
    st, body = req(base, "/api")
    if st != 200:
        return None
    # 1) kernel
    st, body = req(base, "/api/kernels", "POST", {"name": "python3"})
    if st == 201:
        try:
            j = json.loads(body)
            kid = j.get("id")
            st2, body2 = req(base, "/api/kernels")
            listed = kid in body2 if is_uuid(kid or "") else False
            if is_uuid(kid or ""):
                verdicts.append(f"kernel201(listed={listed})")
        except Exception:
            pass
    elif st == 200:
        try:
            j = json.loads(body)
            if isinstance(j, dict) and is_uuid(j.get("id", "")):
                verdicts.append("kernel200obj")
        except Exception:
            pass
    # 2) terminal
    st, body = req(base, "/api/terminals", "POST")
    if st == 201:
        st2, body2 = req(base, "/api/terminals")
        verdicts.append(f"term201(listed={body2})")
    # 3) contents 时间戳动态性
    tag = f"tgsec_{int(time.time())}"
    st, body = req(base, f"/api/contents/{tag}.txt", "PUT", {"type": "file", "format": "text", "content": "x"})
    if st in (200, 201):
        try:
            j = json.loads(body)
            verdicts.append(f"put201(lm={j.get('last_modified', '')[:19]})")
        except Exception:
            pass
    return (ip, port, verdicts)

def main():
    src = sys.argv[1] if len(sys.argv) > 1 else 'overseas_verified.jsonl'
    cands = []
    with open(src) as f:
        for line in f:
            try:
                r = json.loads(line)
            except Exception:
                continue
            if 'JUPYTER' in r.get('fp', []):
                cands.append((r['t'][0], r['t'][1]))
    print(f"[*] candidates {len(cands)}")
    import concurrent.futures
    with concurrent.futures.ThreadPoolExecutor(max_workers=10) as ex:
        for res in ex.map(lambda t: probe(*t), cands):
            if res:
                ip, port, v = res
                print(f"{ip}:{port} -> {v}")
    # 蜜罐判读：kernel201(listed=False)+term201(listed=[]) 或 put201 固定时间戳 => 假
    print("[*] 判读：listed=True 或时间戳为当前时间 = 真；其余 = 蜜罐/带token")

if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""中国住宅代理池（dmdaili 接口）——取批 / 筛活 / 轮换取用。

需要环境变量:
    export DMDAILI_APIKEY=<apikey>
    export DMDAILI_PWD=<pwd>
（账号在用户 memory / 案卷备注里，别写进仓库）

用法:
    python3 cn_proxy_pool.py build https://target/health     # 取 50 条，筛出能打到目标的
    python3 cn_proxy_pool.py get  https://target/v1/captcha  # 轮换取一个页面

注意:
  * 代理分钟级失效 —— build 完立刻用，不要屯
  * GET 通 ≠ POST 通，注册/登录要单独验
  * 共享出口 IP，别打带账号锁定的接口
"""
import os, sys, json, random, subprocess

API = ("http://need1.dmdaili.com:7771/dmgetip.asp"
       "?apikey={k}&pwd={p}&getnum={n}&httptype=1")
POOL = os.path.expanduser("~/.cache/cn_proxy_pool.json")
UA = ("Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) "
      "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1")


def creds():
    k, p = os.environ.get("DMDAILI_APIKEY"), os.environ.get("DMDAILI_PWD")
    if not k or not p:
        sys.exit("缺少 DMDAILI_APIKEY / DMDAILI_PWD 环境变量")
    return k, p


def fetch(n=50):
    k, p = creds()
    out = subprocess.run(["curl", "-s", "-m", "30", API.format(k=k, p=p, n=n)],
                         capture_output=True, text=True).stdout
    try:
        return [f"{x['ip']}:{x['port']}" for x in json.loads(out).get("data", [])]
    except Exception:
        return []


def test(proxy, url, timeout=12):
    try:
        r = subprocess.run(["curl", "-s", "-k", "-m", str(timeout), "-x", f"http://{proxy}",
                            "-A", UA, "-o", "/dev/null", "-w", "%{http_code}", url],
                           capture_output=True, text=True, timeout=timeout + 5)
        return r.stdout.strip()
    except Exception:
        return "ERR"


def build(url, n=50):
    import concurrent.futures
    ps = fetch(n)
    good = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=12) as ex:
        for proxy, code in zip(ps, ex.map(lambda p: test(p, url), ps)):
            if code.startswith("2"):
                good.append(proxy)
    os.makedirs(os.path.dirname(POOL), exist_ok=True)
    json.dump(good, open(POOL, "w"))
    print(f"[*] 取 {len(ps)} 条，可用 {len(good)} 条 -> {POOL}")
    for g in good[:10]:
        print("   ", g)
    return good


def get(url, method="GET", data=None, tries=12):
    """轮换代理取内容；POST 不通时会继续换（GET≠POST 用这个验证）"""
    pool = json.load(open(POOL)) if os.path.exists(POOL) else build(url)
    random.shuffle(pool)
    for proxy in pool[:tries]:
        cmd = ["curl", "-s", "-k", "-m", "25", "-x", f"http://{proxy}", "-A", UA,
               "-H", "Content-Type: application/json", "-w", "\n__C__%{http_code}"]
        if method.upper() == "POST":
            cmd += ["-X", "POST", "-d", data or "{}"]
        cmd.append(url)
        try:
            out = subprocess.run(cmd, capture_output=True, text=True, timeout=35).stdout
        except Exception:
            continue
        if "__C__" not in out:
            continue
        body, code = out.rsplit("\n__C__", 1)
        if code.strip().startswith("2"):
            print(f"[*] via {proxy} [{code.strip()}]", file=sys.stderr)
            return body
    return ""


if __name__ == "__main__":
    if len(sys.argv) < 3 or sys.argv[1] not in ("build", "get"):
        sys.exit(__doc__)
    if sys.argv[1] == "build":
        build(sys.argv[2])
    else:
        print(get(sys.argv[2])[:3000])

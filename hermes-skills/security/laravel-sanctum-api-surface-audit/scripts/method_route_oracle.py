#!/usr/bin/env python3
"""Method-aware route oracle for Laravel-style APIs.

用法:
  python3 method_route_oracle.py http://IP:PORT api.example.com words.txt [--bearer TOKEN]

输出三类:
  BOTH       POST 与 GET 都不是 404/502 -> 路由存在
  POST_ONLY  POST 有响应(非404/502)，GET 回 404 -> 只收 POST
  NONE       两侧都 404/502 -> 判无(必须带 Host，否则 502 会污染全表)

判据依据: Laravel 对已存在路由的错误方法回 405；nginx 对未知路径回 404；
upstream 未命中回 502。只信 body 长度+状态码的组合，别只看状态码。
"""
import sys, json, http.client


def probe(host, port, path, method, hosthdr, bearer=None, timeout=8):
    try:
        c = http.client.HTTPConnection(host, port, timeout=timeout)
        h = {"Host": hosthdr, "Content-Type": "application/json", "Accept": "*/*"}
        if bearer:
            h["Authorization"] = "Bearer " + bearer
        body = "{}" if method == "POST" else None
        c.request(method, path, body=body, headers=h)
        r = c.getresponse()
        data = r.read(600)
        c.close()
        return r.status, len(data)
    except Exception as e:
        return 0, str(e)[:60]


def cls(code, size):
    if code in (404, 502, 0):
        return "NONE"
    return "LIVE"


def main():
    base, hosthdr, wordfile = sys.argv[1], sys.argv[2], sys.argv[3]
    bearer = None
    if "--bearer" in sys.argv:
        bearer = sys.argv[sys.argv.index("--bearer") + 1]
    hostport = base.split("//", 1)[1]
    host, _, port = hostport.partition(":")
    port = int(port or 80)
    words = [w.strip() for w in open(wordfile) if w.strip() and not w.startswith("#")]
    out = []
    for w in words:
        for path in (w,) if w.startswith("/") else ("/api/" + w, "/" + w):
            pc, ps = probe(host, port, path, "POST", hosthdr, bearer)
            gc, gs = probe(host, port, path, "GET", hosthdr, bearer)
            a, b = cls(pc, ps), cls(gc, gs)
            tag = "BOTH" if a == b == "LIVE" else ("POST_ONLY" if a == "LIVE" else "NONE")
            if tag != "NONE":
                out.append({"path": path, "tag": tag, "post": [pc, ps], "get": [gc, gs]})
    json.dump(out, open("oracle_out.json", "w"), ensure_ascii=False, indent=1)
    for o in out:
        print(o["tag"], o["path"], "post", o["post"], "get", o["get"])
    print("hits", len(out), "/ words", len(words))


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""边缘 WAF JS 挑战求解器 —— 轻量变体 (var arg1 / acw_sc__v2)，2026-11-12 实测跑通。

指纹: body 2.6-4.3KB, `<html><script>var arg1='<40hex>';`。
      必须 --compressed 抓，否则是 gzip 乱码。
原理: 挑战脚本自包含（无 renderData、无反 vm 检查），直接丢 node 的 vm 里跑，
      用带 setter 的 document 桩截下它自己写的 acw_sc__v2。不用逆向。

用法:
  python3 acw_sc_v2_solver.py https://host/obj.bin [Host头]
  # 或 import
  from acw_sc_v2_solver import get
  r, sess = get("https://host/path", "host")
"""
import json
import os
import re
import subprocess
import sys
import tempfile
from urllib.parse import urlparse

import requests
import urllib3

urllib3.disable_warnings()

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0 Safari/537.36")
NODE = os.environ.get("NODE_BIN", "node")

# ★ node -e "<code>" A B  =>  process.argv = [execPath, A, B]
#   脚本路径是 argv[1]，UA 是 argv[2]。读成 argv[2]/argv[3] 会静默失败（拿不到 cookie）。
RUNNER = r"""
const fs = require('fs'), vm = require('vm');
const src = fs.readFileSync(process.argv[1], 'utf8');
const UA  = process.argv[2] || 'Mozilla/5.0';
let out = [];
const doc = {
  get cookie() { return out.join('; '); },
  set cookie(v) { out.push(v); }
};
const sb = {
  document: doc,
  location: {
    href: 'http://x/', protocol: 'http:', host: 'x', hostname: 'x', pathname: '/',
    reload() {}, replace() {}, assign() {}
  },
  navigator: { userAgent: UA, platform: 'Win32', language: 'zh-CN',
               languages: ['zh-CN', 'zh'], webdriver: false, cookieEnabled: true },
  screen: { width: 1920, height: 1080, availWidth: 1920, availHeight: 1040, colorDepth: 24 },
  setTimeout: (fn) => { try { fn(); } catch (e) {} },
  setInterval: () => {},
  console: console,
  Date: Date, Math: Math, parseInt: parseInt, parseFloat: parseFloat, isNaN: isNaN,
  RegExp: RegExp, String: String, Array: Array, Object: Object, Function: Function,
  Error: Error,
  encodeURIComponent: encodeURIComponent, decodeURIComponent: decodeURIComponent,
  escape: escape, unescape: unescape
};
sb.window = sb; sb.self = sb; sb.globalThis = sb; sb.top = sb; sb.parent = sb;
try { vm.createContext(sb); vm.runInContext(src, sb, { timeout: 15000 }); }
catch (e) { console.error('vm-err: ' + e.message); }
console.log(JSON.stringify(out));
"""


def solve(chal_body, ua=UA):
    """chal_body = 含 var arg1 的完整 <script>...</script> 文本。
    返回 acw_sc__v2 的 hex 值；None = 没解出（先查 argv 偏移）。"""
    fd, path = tempfile.mkstemp(suffix=".js")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(chal_body)
        p = subprocess.run([NODE, "-e", RUNNER, path, ua],
                           capture_output=True, text=True, timeout=45)
        lines = [x for x in (p.stdout or "").strip().splitlines() if x.strip()]
        arr = json.loads(lines[-1]) if lines else []
    except Exception:
        return None
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass
    for c in arr:
        m = re.match(r"acw_sc__v2=([0-9a-f]+)", c)
        if m:
            return m.group(1)
    return None


def get(url, host=None, ua=UA, tries=3, session=None, **kw):
    """带自动挑战的 GET，返回 (response, session)。"""
    s = session or requests.Session()
    hdr = {"User-Agent": ua, "Accept": "text/html,application/json,*/*",
           "Accept-Language": "zh-CN,zh;q=0.9"}
    if host:
        hdr["Host"] = host
    s.headers.update(hdr)
    r = None
    for _ in range(tries):
        r = s.get(url, verify=False, timeout=25, allow_redirects=False, **kw)
        txt = r.text or ""
        if "arg1=" not in txt:
            return r, s
        m = re.search(r"arg1='([0-9A-Fa-f]+)'", txt)
        if not m:
            return r, s
        i, j = txt.find("<script>"), txt.rfind("</script>")
        body = txt[i + 8:j] if 0 <= i < j else txt
        val = solve(body, ua)
        if not val:
            return r, s
        s.cookies.set("acw_sc__v2", val, domain=host or urlparse(url).hostname)
    return r, s


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    _url = sys.argv[1]
    _host = sys.argv[2] if len(sys.argv) > 2 else None
    _r, _s = get(_url, _host)
    print("status", _r.status_code, "len", len(_r.content))
    print("cookies", dict(_s.cookies))
    print((_r.text or "")[:800])

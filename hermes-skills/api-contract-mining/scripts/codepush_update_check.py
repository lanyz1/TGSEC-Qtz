#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""CodePush 热更通道探针 —— 零鉴权读当前生产发布包。

用法:
    python3 codepush_update_check.py <codepush_base> <deploymentKey> [appVersion]
例:
    python3 codepush_update_check.py http://40.89.214.158:4848 l3cSRO9... 1.0.0

两种参数拼写都会试（deployment_key / deploymentKey），命中即打印
version / size / download_url。拿到 download_url 后:
    curl -o cp.zip "<download_url>" && unzip -q cp.zip -d cp && ls cp/CodePush/
"""
import json
import sys
import urllib.parse
import urllib.request

PATHS = [
    "/v0.1/public/codepush/update_check",
    "/v0.1/public/codepush/updateCheck",
]
PARAM_SETS = [
    {"deployment_key": None, "app_version": None},
    {"deploymentKey": None, "appVersion": None},
]


def probe(base, key, version="1.0.0", timeout=15):
    base = base.rstrip("/")
    for path in PATHS:
        for params in PARAM_SETS:
            q = {}
            for name in params:
                q[name] = key if "key" in name.lower() or "deployment" in name.lower() else version
            url = base + path + "?" + urllib.parse.urlencode(q)
            req = urllib.request.Request(url, headers={
                "User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 16_6 like Mac OS X)",
                "Accept": "application/json",
            })
            try:
                with urllib.request.urlopen(req, timeout=timeout) as r:
                    body = r.read(4000).decode("utf-8", "replace")
                    code = r.status
            except Exception as exc:  # noqa: BLE001
                print("[ERR ] %s -> %s" % (url, exc))
                continue
            print("[%s] %s" % (code, url))
            print("      %s" % body[:400].replace("\n", " "))
            try:
                data = json.loads(body)
            except Exception:  # noqa: BLE001
                continue
            info = data.get("update_info") or data.get("updateInfo") or {}
            if info:
                print("\n== 当前发布 ==")
                print("  version      : %s" % info.get("version"))
                print("  size         : %s" % info.get("size"))
                print("  download_url : %s" % info.get("download_url") or info.get("downloadUrl"))
                print("  is_mandatory : %s" % info.get("is_mandatory"))
                return info
    return None


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        return 1
    base, key = sys.argv[1], sys.argv[2]
    version = sys.argv[3] if len(sys.argv) > 3 else "1.0.0"
    info = probe(base, key, version)
    if not info:
        print("\n未取到 update_info。检查:")
        print("  - 参数名拼写（错误响应会明说 please input deploymentKey and appVersion）")
        print("  - app_version 是否为已发布过的版本号")
        print("  - 该服务器是否只是静态分发节点（换 TXT 里的另一台）")
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

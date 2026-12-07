#!/usr/bin/env python3
"""CN H5 白标盘（资金盘/博彩）API 工具：响应信封 unwrap / 密码加密 / 图形码解析。

用法:
  python3 h5_envelope.py unwrap '<base64>'
  python3 h5_envelope.py pwd 'MyPass123' --key j7NjOxTTWFzoEu0I
  python3 h5_envelope.py captcha --api https://hcapial.example.cn --key j7NjOxTTWFzoEu0I

依赖: cryptography；captcha 子命令还需 ddddocr。
"""
import argparse
import base64
import json
import os
import subprocess
import sys
import time


def unwrap(data, max_off=40):
    """解 base64(随机前缀 + base64(JSON)) 信封；失败返回 None。

    这类盘的 data 字段先解一次会得到「随机 ASCII 前缀 + 又一层 base64」，
    且前缀长度不固定（16~32+），所以必须逐偏移试探。
    """
    if not isinstance(data, str):
        return data
    try:
        b1 = base64.b64decode(data + "=" * ((4 - len(data) % 4) % 4)).decode("ascii", "ignore")
    except Exception:
        return None
    for off in range(max_off):
        p = b1[off:]
        try:
            t = base64.b64decode(p + "=" * ((4 - len(p) % 4) % 4)).decode("utf-8", "ignore")
        except Exception:
            continue
        k = t.find('{"')
        if k >= 0:
            try:
                return json.loads(t[k:t.rfind("}") + 1])
            except Exception:
                continue
    return None


def enc_pwd(pwd, key, prefix="#PWD_BROWSER"):
    """生成前端同款密码：<prefix>:<ms>:<b64(iv||AES-CBC-PKCS7(pwd))>。"""
    from cryptography.hazmat.primitives import padding
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

    kb = key.encode() if isinstance(key, str) else key
    iv = os.urandom(16)
    pad = padding.PKCS7(128).padder()
    body = pad.update(pwd.encode()) + pad.finalize()
    enc = Cipher(algorithms.AES(kb), modes.CBC(iv)).encryptor()
    ct = enc.update(body) + enc.finalize()
    return "%s:%d:%s" % (prefix, int(time.time() * 1000), base64.b64encode(iv + ct).decode())


def get_captcha(api, out="captcha.png"):
    """GET /v1/captcha -> (uuid, png path)。"""
    url = api.rstrip("/") + "/v1/captcha"
    r = subprocess.run(["curl", "-s", "-k", "-m", "15", url], capture_output=True, text=True)
    j = json.loads(r.stdout)
    inner = unwrap(j["data"])
    if not inner or "base64" not in inner:
        raise RuntimeError("captcha envelope parse fail: %s" % r.stdout[:120])
    raw = inner["base64"].split(",", 1)[1] if "," in inner["base64"] else inner["base64"]
    with open(out, "wb") as f:
        f.write(base64.b64decode(raw))
    return inner.get("uuid"), out


def ocr(path):
    import ddddocr
    return ddddocr.DdddOcr(show_ad=False).classification(open(path, "rb").read())


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    u = sub.add_parser("unwrap")
    u.add_argument("data")
    p = sub.add_parser("pwd")
    p.add_argument("password")
    p.add_argument("--key", required=True)
    p.add_argument("--prefix", default="#PWD_BROWSER")
    c = sub.add_parser("captcha")
    c.add_argument("--api", required=True)
    c.add_argument("--out", default="captcha.png")
    a = ap.parse_args()
    if a.cmd == "unwrap":
        print(json.dumps(unwrap(a.data), ensure_ascii=False, indent=1))
    elif a.cmd == "pwd":
        print(enc_pwd(a.password, a.key, a.prefix))
    else:
        uuid, path = get_captcha(a.api, a.out)
        print(json.dumps({"uuid": uuid, "png": path, "ocr": ocr(path)}, ensure_ascii=False))


if __name__ == "__main__":
    sys.exit(main())

"""AES-256-GCM 加密 API 客户端模板(后台/SPA 场景)

线格式: base64( iv[12] || ciphertext || tag[16] )
按目标改 KEY / BASE / 头部名。KEY 从 bundle 的 key$1 字节数组或 _secondGcmKeyBase64 取。
"""
import base64
import json
import os

import requests
from Crypto.Cipher import AES

KEY = bytes.fromhex("00" * 32)          # ← 换成恢复出来的 32 字节 key
BASE = "https://admin.example.com"      # ← 后台域
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")


def b64d(s):
    """服务端常返回带引号的 base64、且可能缺 padding / 用 urlsafe 变体。"""
    s = str(s).strip().strip('"').replace("-", "+").replace("_", "/")
    return base64.b64decode(s + "=" * ((4 - len(s) % 4) % 4))


def enc(obj):
    pt = obj.encode() if isinstance(obj, str) else json.dumps(obj, separators=(",", ":")).encode()
    iv = os.urandom(12)                      # GCM 是 12,不是 16
    ct, tag = AES.new(KEY, AES.MODE_GCM, nonce=iv).encrypt_and_digest(pt)
    return base64.b64encode(iv + ct + tag).decode()


def dec(body):
    raw = b64d(body)
    if len(raw) < 28:
        raise ValueError("ciphertext too short")
    iv, ct, tag = raw[:12], raw[12:-16], raw[-16:]
    return json.loads(AES.new(KEY, AES.MODE_GCM, nonce=iv).decrypt_and_verify(ct, tag))


def call(path, body=None, token=None, method=None):
    """body 为 None => GET;否则 POST(加密体)。返回 (http_code, dict)。"""
    h = {
        "User-Agent": UA,
        "Content-Type": "application/json",
        "Accept": "application/json, text/plain, */*",
        "Origin": BASE,
        "Referer": BASE + "/",
    }
    if token:
        h["Authorization"] = token
        h["token"] = token
    m = method or ("POST" if body is not None else "GET")
    if m == "POST":
        r = requests.post(BASE + path, data=enc(body), headers=h, timeout=20)
    else:
        r = requests.get(BASE + path, headers=h, timeout=20)
    try:
        return r.status_code, dec(r.text)
    except Exception as e:                     # 解密失败时保留原文,别丢证据
        return r.status_code, {"_raw": r.text[:300], "_err": str(e)}


if __name__ == "__main__":
    # 第一步永远是解一个未授权端点:解出 login.token.invalid 之类 = 信封层已过
    print(call("/admin-api/system/common/getAllOptions"))

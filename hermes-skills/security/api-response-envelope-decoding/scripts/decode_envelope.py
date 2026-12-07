#!/usr/bin/env python3
"""通用 API 响应包络解码器。

支持：
  1) base64(JSON)
  2) base64(<N 字节随机前缀> + base64(JSON))   # N 不固定，offset 扫描
  3) base64(gzip(JSON))
  4) AES 请调用方自己处理（本文件不管）

用法：
    from decode_envelope import decode_data, calibrate
    d = decode_data(resp.json()["data"])
    if d is None: ...   # 解码失败，不要当成「无数据」
    ok, detail = calibrate(samples, expect=("userId", "username"))
"""
import base64
import gzip
import json

MAX_OFF = 48


def _b64(t):
    if isinstance(t, (bytes, bytearray)):
        return bytes(t)
    t = t.strip().replace("-", "+").replace("_", "/")
    return base64.b64decode(t + "=" * (-len(t) % 4))


def _as_json(b):
    i = b.find(b'{')
    while i >= 0:
        try:
            obj = json.loads(b[i:])
            if isinstance(obj, (dict, list)):
                return obj
        except Exception:
            pass
        i = b.find(b'{', i + 1)
    return None


def decode_layer(raw, max_off=MAX_OFF):
    """解一层，返回 (obj, off)。obj 为 None 表示这层解不出来。"""
    if isinstance(raw, (dict, list)):
        return raw, 0
    if not isinstance(raw, str):
        return None, -1

    if raw.lstrip().startswith(("{", "[")):
        try:
            return json.loads(raw), 0
        except Exception:
            pass

    try:
        b = _b64(raw)
    except Exception:
        return None, -1

    obj = _as_json(b)
    if obj is not None:
        return obj, 0

    if b[:2] == b"\x1f\x8b":
        try:
            return _as_json(gzip.decompress(b)), 0
        except Exception:
            pass

    # 前缀长度不定：offset 扫描，内层通常是 base64 文本
    for off in range(0, min(max_off, len(b) - 1) + 1):
        seg = b[off:]
        try:
            t = _b64(seg)
        except Exception:
            continue
        obj = _as_json(t)
        if obj is not None:
            return obj, off
    return None, -1


def decode_data(raw, layers=2, max_off=MAX_OFF):
    """递归解最多 layers 层。返回 dict/list 或 None。

    None = 解码失败，绝不要当作「数据为空」。
    """
    cur = raw
    for _ in range(layers):
        obj, _off = decode_layer(cur, max_off)
        if obj is None:
            break
        if isinstance(obj, (dict, list)):
            return obj
    return None


def calibrate(samples, key="data", expect=()):
    """用已知成功请求校准解码器。

    samples: [response_json, ...]
    expect : 必须出现的字段名元组，如 ("userId", "username")
    返回 (ok, detail)。ok=False 时不要下任何阴性结论。
    """
    rows = []
    for s in samples:
        raw = s.get(key) if isinstance(s, dict) else None
        obj, off = decode_layer(raw)
        rows.append({"off": off, "ok": obj is not None,
                     "keys": len(obj) if isinstance(obj, dict) else None})
        if obj is None:
            return False, {"reason": "decode_failed", "rows": rows}
        if expect and isinstance(obj, dict):
            miss = [k for k in expect if k not in obj]
            if miss:
                return False, {"reason": "missing_fields", "miss": miss, "rows": rows}
    return True, {"rows": rows}


if __name__ == "__main__":
    import sys
    print(json.dumps(decode_data(sys.stdin.read().strip()), ensure_ascii=False, indent=2))

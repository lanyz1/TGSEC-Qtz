#!/usr/bin/env python3
"""Canvas 滑块：init -> 竖边配对定位缺口 -> 合成轨迹 -> verify -> captchaPassToken

用法:
  python3 slider_movex.py --base https://webh5.example.com --scene login --phone 13800000000
  python3 slider_movex.py ... --tries 5        # 失败自动换新 captcha

依赖: opencv-python, numpy
输出: 最后一行打印 captchaId / captchaPassToken / deviceId（JSON），直接喂 login/register。
"""
import argparse, base64, json, ssl, time, uuid
import numpy as np
import cv2
import urllib.request

CTX = ssl.create_default_context(); CTX.check_hostname = False; CTX.verify_mode = ssl.CERT_NONE

def post(base, path, body, timeout=15):
    req = urllib.request.Request(base + path, data=json.dumps(body).encode(), method="POST",
        headers={"Content-Type": "application/json", "Accept": "application/json",
                 "User-Agent": "Mozilla/5.0"})
    op = urllib.request.build_opener(urllib.request.HTTPSHandler(context=CTX))
    try:
        with op.open(req, timeout=timeout) as r:
            raw = r.read().decode("utf-8", "replace")
            try: return r.getcode(), json.loads(raw)
            except Exception: return r.getcode(), {"raw": raw[:200]}
    except Exception as e:
        return 0, {"_err": type(e).__name__}

def detect_movex(bg_b64, slider_y, sw, sh):
    """竖向边缘配对：候选峰里找相距≈sliderWidth 的一对，取左峰。"""
    raw = base64.b64decode(bg_b64.split(",", 1)[-1])
    img = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY).astype(np.float32)
    y0 = int(slider_y or 0); y1 = min(gray.shape[0], y0 + sh)
    band = gray[y0:y1, :]
    gx = np.abs(cv2.Sobel(band, cv2.CV_32F, 1, 0, ksize=3)).sum(axis=0)
    gxs = np.convolve(gx, np.ones(5) / 5, mode="same")
    cands = [(float(gxs[x]), x) for x in range(6, len(gxs) - 6)
             if gxs[x] == gxs[max(0, x - 6):x + 7].max() and gxs[x] > np.percentile(gxs, 80)]
    cands.sort(reverse=True)
    best = None
    for s1, x1 in cands[:12]:
        for s2, x2 in cands[:12]:
            if abs((x2 - x1) - sw) <= 4:
                score = s1 + s2
                if best is None or score > best[0]:
                    best = (score, min(x1, x2))
    if best: return best[1]
    return cands[0][1] if cands else 0

def synth_track(move_x, duration_ms=2400, steps=40):
    tr = []
    for i in range(steps + 1):
        p = i / steps
        x = int(round(move_x * (1 - (1 - p) ** 3)))
        t = int(duration_ms * p)
        if tr: t = max(t, tr[-1]["t"] + 12)
        tr.append({"x": x, "y": 0, "t": t})
    tr[-1]["x"] = int(move_x); tr[-1]["t"] = int(duration_ms)
    return tr

def solve_once(base, scene, phone, device_id, delta):
    code, init = post(base, "/api/client/auth/captcha/init",
                      {"scene": scene, "phone": phone, "deviceId": device_id})
    d = (init or {}).get("data") or {}
    if (init or {}).get("code") != 200 or "backgroundImage" not in d:
        return None, {"stage": "init", "resp": init}
    movex = detect_movex(d["backgroundImage"], d.get("sliderY"),
                         int(d.get("sliderWidth") or 54), int(d.get("sliderHeight") or 54)) + delta
    if movex < 0: movex = 0
    body = {"captchaId": d["captchaId"], "scene": scene, "phone": phone, "deviceId": device_id,
            "moveX": movex, "dragTrack": synth_track(movex)}
    code, ver = post(base, "/api/client/auth/captcha/verify", body)
    if (ver or {}).get("code") == 200:
        return (ver.get("data") or {"captchaId": d["captchaId"]}), {"stage": "ok", "moveX": movex}
    return None, {"stage": "verify", "moveX": movex, "resp": ver}

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True)
    ap.add_argument("--scene", default="login")
    ap.add_argument("--phone", required=True)
    ap.add_argument("--tries", type=int, default=5)
    ap.add_argument("--device-id", default=None)
    a = ap.parse_args()
    dev = a.device_id or str(uuid.uuid4())
    for i in range(a.tries):
        for delta in (0, -1, 1):
            cap, meta = solve_once(a.base, a.scene, a.phone, dev, delta)
            print(json.dumps({"try": i, "delta": delta, **meta}, ensure_ascii=False)[:400], flush=True)
            if cap:
                print(json.dumps({"captchaId": cap.get("captchaId"),
                                  "captchaPassToken": cap.get("captchaPassToken"),
                                  "deviceId": dev}, ensure_ascii=False))
                return
            if (meta.get("resp") or {}).get("code") not in (20007, None):
                break
        time.sleep(0.5)
    raise SystemExit("captcha not solved")

if __name__ == "__main__":
    main()

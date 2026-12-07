#!/usr/bin/env python3
"""滑块拼图验证码：handshake -> init -> Sobel 竖边对检测 -> synth_track -> verify
复用：改 BASE / SCENE / PHONE / 签名与 handshake 路径（如果不是 X-XL 家族）。
依赖：requests, opencv-python, numpy, pycryptodome, cryptography
"""
import base64, json, uuid, time, secrets, hmac, hashlib
import numpy as np, cv2, requests, urllib3
from Crypto.PublicKey import RSA
from Crypto.Cipher import AES, PKCS1_v1_5
from Crypto.Util.Padding import pad
urllib3.disable_warnings()

BASE = "https://TARGET"       # 改成目标
SCENE = "login"              # login | register
PHONE = "13800000000"

s = requests.Session(); s.trust_env = False; s.verify = False
DEV = str(uuid.uuid4())
HDR = {"User-Agent": "Mozilla/5.0 (Linux; Android 13) Mobile",
       "Accept": "application/json", "Content-Type": "application/json",
       "X-Client-Info": f"t=APP&p=android&d={DEV}"}

def b64(b): return base64.b64encode(b).decode()
def b64d(x): return base64.b64decode(x)
def sha256_hex(x): return hashlib.sha256((x or "").encode()).hexdigest()
def rid(): return str(uuid.uuid4())

SESS = {}
def handshake():
    pk = s.post(BASE + "/api/client/secure/public-key", json={}, headers=HDR, timeout=15).json()
    d = pk["data"]; pub = d["publicKey"]
    pem = "-----BEGIN PUBLIC KEY-----\n" + "\n".join(pub[i:i+64] for i in range(0, len(pub), 64)) + "\n-----END PUBLIC KEY-----"
    aes_key = secrets.token_bytes(32); aes_b64 = b64(aes_key)
    enc = b64(PKCS1_v1_5.new(RSA.import_key(pem)).encrypt(aes_b64.encode()))
    t0 = int(time.time() * 1000)
    hs = s.post(BASE + "/api/client/secure/handshake", headers=HDR, timeout=15, json={
        "keyVersion": d["keyVersion"], "deviceId": DEV, "platform": "app",
        "encryptedAesKey": enc, "clientNonce": rid()}).json()
    assert hs.get("code") == 200, hs
    t1 = int(time.time() * 1000); dd = hs["data"]
    SESS.update({"aesKey": aes_b64, "sessionId": dd["sessionId"],
                 "keyVersion": dd.get("keyVersion", d["keyVersion"]),
                 "offset": int(dd["serverTime"]) - (t0 + t1) // 2})
    return SESS

def plain(path, body):
    return s.post(BASE + path, json=body, headers=HDR, timeout=15).json()

def detect(bg_b64, slider_y, sw=54, sh=54):
    raw = b64d(bg_b64.split(",", 1)[-1])
    img = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY).astype(np.float32)
    y0 = int(slider_y); y1 = min(gray.shape[0], y0 + sh)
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
                if best is None or score > best[0]: best = (score, min(x1, x2))
    return best[1] if best else (cands[0][1] if cands else 0)

def synth_track(move_x, duration_ms=2400, steps=40):
    track = []
    for i in range(steps + 1):
        p = i / steps; ease = 1 - (1 - p) ** 3
        t = int(duration_ms * p); t = max(0 if i == 0 else track[-1]["t"] + 12, t)
        track.append({"x": int(round(move_x * ease)), "y": 0, "t": t})
    track[-1]["x"] = int(move_x); track[-1]["t"] = int(duration_ms)
    return track

def pass_captcha(scene=SCENE, phone=PHONE):
    if not SESS: handshake()
    init = plain("/api/client/auth/captcha/init", {"scene": scene, "phone": phone, "deviceId": DEV})
    assert init.get("code") == 200, init
    d = init["data"]
    off = detect(d["backgroundImage"], d.get("sliderY") or 0,
                 d.get("sliderWidth", 54), d.get("sliderHeight", 54))
    for delta in (0, -1, 1, -2, 2):
        v = plain("/api/client/auth/captcha/verify", {
            "captchaId": d["captchaId"], "scene": scene, "phone": phone, "deviceId": DEV,
            "moveX": off + delta, "dragTrack": synth_track(off + delta)})
        if v.get("code") == 200:
            return v["data"]          # {captchaId, captchaPassToken}
        if v.get("code") != 20007:     # 非「位置不对」= 不能重试 同 captchaId
            break
    return None

if __name__ == "__main__":
    cap = pass_captcha()
    print(json.dumps(cap, ensure_ascii=False))
    # 下一步：把 captchaId/captchaPassToken 立刻带进 register/login（一次性，300s）

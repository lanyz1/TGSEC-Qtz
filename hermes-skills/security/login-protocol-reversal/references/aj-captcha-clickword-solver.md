# AJ-Captcha clickWord: protocol, solver, and measured gate semantics

Validated 2026-10 against a Go API behind SafeLine (login endpoint). Applies to anji-plus AJ-Captcha `clickWord`
and any implementation returning `{captchaType, token, secretKey, originalImageBase64, wordList}`.

## 1. Protocol

```
POST /api/.../auth/getCaptcha   {"phoneCountryCode":"86","phoneNumber":"..."}
  -> {"data":{"captchaType":"clickWord","token":"...","secretKey":"<b64url 32B>",
            "originalImageBase64":"<png>","wordList":["哪","头","此"],"expiresInSeconds":120}}

POST /api/.../auth/checkCaptcha {"phoneCountryCode":"86","phoneNumber":"...",
                                 "token":"...","pointJson":"<b64url(iv||ct)>"}
  -> {"data":{"captchaVerificationToken":"...","expiresInSeconds":300}}

POST /api/.../auth/login        {"phoneCountryCode":"86","phoneNumber":"...","password":"...",
                                 "captchaVerificationToken":"..."}
```

## 2. Encryption (the step everyone gets wrong)

```python
import os, json, base64
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

def b64d(s):                       # secretKey is base64url, often unpadded
    s = s.replace('-', '+').replace('_', '/')
    return base64.b64decode(s + '=' * (-len(s) % 4))

def point_json(secret_key_b64, pts):
    key = b64d(secret_key_b64)                 # must be 32 bytes
    iv = os.urandom(12)
    pt = json.dumps({"points": [{"x": x, "y": y} for x, y in pts]},
                    separators=(',', ':')).encode()      # compact, no spaces
    return base64.urlsafe_b64encode(iv + AESGCM(key).encrypt(iv, pt, None)).decode().rstrip('=')
```

Coordinate space is **fixed 320x160**, independent of actual image pixels (frontend does
`round((clientX-left)/width*320)`). If the image is 384x192, scale by 320/384 (=160/192).

## 3. Image solving with ddddocr (det + cls, ~85%)

```python
import io, collections, ddddocr
from PIL import Image, ImageOps

det = ddddocr.DdddOcr(det=True, show_ad=False)
ocr = ddddocr.DdddOcr(show_ad=False)
ocr_beta = ddddocr.DdddOcr(beta=True, show_ad=False)

def ocr_variants(crop):
    big = crop.resize((crop.width * 4, crop.height * 4), Image.LANCZOS)
    outs = []
    for v in (big, ImageOps.autocontrast(big.convert('RGB')), ImageOps.grayscale(big)):
        buf = io.BytesIO(); v.save(buf, format='PNG')
        for m in (ocr, ocr_beta):
            try: outs.append(m.classification(buf.getvalue()).strip())
            except Exception: pass
    outs = [o for o in outs if o]
    return collections.Counter(outs).most_common(1)[0][0] if outs else ''

def solve(img_bytes, words):
    img = Image.open(io.BytesIO(img_bytes)).convert('RGB')
    boxes = det.detection(img_bytes)
    big = ImageOps.autocontrast(img.resize((img.width*2, img.height*2), Image.LANCZOS))
    buf = io.BytesIO(); big.save(buf, format='PNG')
    for b in det.detection(buf.getvalue()):          # second pass on 2x upscale
        boxes.append([b[0]//2, b[1]//2, b[2]//2, b[3]//2])
    cands, merged = [], []
    for x1, y1, x2, y2 in boxes:
        cx, cy = (x1+x2)//2, (y1+y2)//2
        if any(abs(cx-m[0]) < 12 and abs(cy-m[1]) < 12 for m in merged): continue
        merged.append((cx, cy))
        crop = img.crop((max(0,x1-1), max(0,y1-1), min(img.width,x2+1), min(img.height,y2+1)))
        cands.append({'cx': cx, 'cy': cy, 'lbl': ocr_variants(crop)})
    used, pts = set(), []
    for w in words:                                  # wordList order = click order
        pick = next((i for i, c in enumerate(cands) if i not in used and c['lbl'] == w), None)
        if pick is None:
            pick = next((i for i, c in enumerate(cands) if i not in used and w in (c['lbl'] or '')), None)
        if pick is None:
            return None                              # missing char -> discard captcha, never guess
        used.add(pick); pts.append((cands[pick]['cx'], cands[pick]['cy']))
    return pts
```

Rules learned the hard way:

- **Never submit when a target char is missing/mismatched** - a wrong submission invalidates the captcha (`验证码已过期`),
  there is no second attempt on the same token.
- Do **not** enumerate point permutations (4 boxes choose 3 = 24): one wrong set kills the token.
- `det` is accurate on 30-40 px CJK glyphs; `classification` misreads (任 -> 伍). Multi-variant voting lifts single-model
  accuracy from ~60% to ~85%; the 2x-upscale second detection pass catches small low-contrast glyphs.

## 4. Measured gate semantics (this is what decides feasibility)

| Observation | Conclusion |
|---|---|
| fresh phone: 3 free attempts, 4th returns `state: captchaRequired` | gate is failure-count driven, not per-request |
| 6 different egress IPs still return `captchaRequired` for that phone | account-level flag; new IP does not help |
| after enough failures from one IP, untouched phones also require captcha | **IP dimension is flagged too** |
| `captchaVerificationToken` accepted for 1-2 logins, 3rd returns `LOGIN_CAPTCHA_INVALID` | one captcha ~= 1-2 passwords |
| 4 workers -> 0.65 attempts/s; 10 workers -> 1.3 attempts/s | throughput bound by captcha solving; scales ~linearly with workers |

Pipeline shape: each worker fetches/solves its own captcha and uses it immediately; tokens coexist but are never
shared across workers mid-flight. Treat "token spent" as a normal branch (solve a new one), not an error.

## 5. Pitfalls

- Field-name drift (`countryCode` vs `phoneCountryCode`) yields `BAD_REQUEST`, which looks like a WAF/captcha issue but
  is a contract bug - always verify you reach `INVALID_CREDENTIALS` before running a dictionary.
- `secretKey` may be unpadded base64url; `b64decode` throws `Incorrect padding` if you forget.
- Image size is not always 320x160 (384x192 seen); wrong scaling = permanent "验证失败".
- `wordList` is the required click **order**, not a set.

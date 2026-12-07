#!/usr/bin/env python3
"""Generate a plausible CN ID card front+back with MIXED fonts.

Why: some CJK fonts render ASCII digits as tofu boxes. This renders digits with
DejaVuSans and Chinese with a CJK font, per character.

Usage: gen_cn_idcard.py [name] [area] [YYYY-M-D] [seq] [outdir]
Example: gen_cn_idcard.py 刘洋 320102 1988-11-23 217 ./out
"""
import sys, os, math
from PIL import Image, ImageDraw, ImageFont, ImageFilter

F_CJK = "/usr/share/fonts/truetype/droid/DroidSansFallbackFull.ttf"
F_NUM = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
W, H = 856, 540
_cache = {}


def fk(sz):
    k = ("c", sz)
    if k not in _cache:
        _cache[k] = ImageFont.truetype(F_CJK, sz)
    return _cache[k]


def fn(sz):
    k = ("n", sz)
    if k not in _cache:
        _cache[k] = ImageFont.truetype(F_NUM, sz)
    return _cache[k]


def mixed(d, xy, txt, sz, fill, center_w=None):
    width = sum(d.textlength(c, font=(fn(sz) if ord(c) < 128 else fk(sz))) for c in txt)
    x, y = xy
    if center_w:
        x = (center_w - width) / 2
    for ch in txt:
        f = fn(sz) if ord(ch) < 128 else fk(sz)
        d.text((x, y), ch, font=f, fill=fill)
        x += d.textlength(ch, font=f)
    return width


def bg():
    im = Image.new("RGB", (W, H), (240, 245, 250))
    d = ImageDraw.Draw(im)
    for y in range(H):
        c = int(238 + 14 * y / H)
        d.line([(0, y), (W, y)], fill=(c, c + 3, min(255, c + 8)))
    for i in range(28):
        d.line([(x, int(H / 2 + (H / 3.4) * math.sin(x / 80.0 + i))) for x in range(0, W, 8)],
               fill=(205 + i % 20, 215 + i % 15, 230 + i % 10), width=1)
    return im


def portrait():
    w, h = 190, 250
    im = Image.new("RGB", (w, h), (206, 224, 238))
    d = ImageDraw.Draw(im)
    for y in range(h):
        c = int(206 + 18 * y / h)
        d.line([(0, y), (w, y)], fill=(c, c + 6, min(255, c + 14)))
    cx, cy = w // 2, int(h * 0.42)
    d.ellipse([cx - 85, cy + 95, cx + 85, cy + 260], fill=(70, 86, 110))
    d.rectangle([cx - 24, cy + 45, cx + 24, cy + 120], fill=(226, 186, 160))
    d.ellipse([cx - 58, cy - 78, cx + 58, cy + 78], fill=(238, 200, 172))
    d.chord([cx - 62, cy - 92, cx + 62, cy + 30], 180, 360, fill=(38, 32, 30))
    d.rectangle([cx - 62, cy - 46, cx - 44, cy + 10], fill=(38, 32, 30))
    d.rectangle([cx + 44, cy - 46, cx + 62, cy + 10], fill=(38, 32, 30))
    d.ellipse([cx - 34, cy - 24, cx - 14, cy - 8], fill=(255, 255, 255))
    d.ellipse([cx - 28, cy - 20, cx - 18, cy - 10], fill=(45, 40, 38))
    d.ellipse([cx + 14, cy - 24, cx + 34, cy - 8], fill=(255, 255, 255))
    d.ellipse([cx + 18, cy - 20, cx + 28, cy - 10], fill=(45, 40, 38))
    d.line([cx - 36, cy - 32, cx - 12, cy - 34], fill=(50, 42, 38), width=3)
    d.line([cx + 12, cy - 34, cx + 36, cy - 32], fill=(50, 42, 38), width=3)
    d.line([cx, cy - 14, cx - 6, cy + 14], fill=(214, 170, 142), width=3)
    d.arc([cx - 18, cy + 22, cx + 18, cy + 48], 20, 160, fill=(150, 90, 80), width=3)
    d.polygon([(cx - 34, cy + 112), (cx, cy + 70), (cx + 34, cy + 112)], fill=(240, 244, 248))
    return im.filter(ImageFilter.SMOOTH)


def mk_front(name, sex, birth, addr, idno):
    im = bg()
    d = ImageDraw.Draw(im)
    mixed(d, (40, 26), "中华人民共和国", 30, (150, 30, 30))
    mixed(d, (40, 68), "居民身份证", 46, (150, 30, 30))
    im.paste(portrait(), (W - 230, 150))
    d = ImageDraw.Draw(im)
    d.rectangle([W - 232, 148, W - 38, 402], outline=(120, 140, 160), width=2)
    rows = [("姓　名", name), ("性　别", sex), ("民　族", "汉"),
            ("出　生", birth), ("住　址", addr), ("公民身份号码", idno)]
    y = 150
    for lab, val in rows:
        mixed(d, (44, y), lab, 22, (70, 70, 70))
        if lab == "住　址":
            line, yy = "", y
            for ch in val:
                tw = sum(d.textlength(c, font=(fn(25) if ord(c) < 128 else fk(25))) for c in line + ch)
                if tw > 380:
                    mixed(d, (190, yy), line, 25, (25, 25, 25))
                    line, yy = ch, yy + 32
                else:
                    line += ch
            mixed(d, (190, yy), line, 25, (25, 25, 25))
            y = yy + 60
        elif lab == "公民身份号码":
            mixed(d, (44, y + 6), lab, 20, (70, 70, 70))
            mixed(d, (190, y), val, 30, (25, 25, 25))
            y += 52
        else:
            mixed(d, (190, y), val, 25, (25, 25, 25))
            y += 46
    return im


def mk_back(issue, valid):
    im = bg()
    d = ImageDraw.Draw(im)
    cx, cy = W // 2, 120
    d.ellipse([cx - 70, cy - 70, cx + 70, cy + 70], fill=(200, 30, 30))
    d.ellipse([cx - 58, cy - 58, cx + 58, cy + 58], fill=(220, 60, 60))
    pts = []
    for i in range(10):
        ang = math.radians(-90 + i * 36)
        r = 42 if i % 2 == 0 else 17
        pts.append((cx + r * math.cos(ang), cy + r * math.sin(ang)))
    d.polygon(pts, fill=(255, 215, 0))
    mixed(d, (0, 215), "中华人民共和国", 40, (180, 30, 30), center_w=W)
    mixed(d, (0, 275), "居民身份证", 46, (180, 30, 30), center_w=W)
    mixed(d, (90, 390), "签发机关", 24, (60, 60, 60))
    mixed(d, (240, 388), issue, 26, (25, 25, 25))
    mixed(d, (90, 450), "有效期限", 24, (60, 60, 60))
    mixed(d, (240, 448), valid, 26, (25, 25, 25))
    return im


W_ = [7, 9, 10, 5, 8, 4, 2, 1, 6, 3, 7, 9, 10, 5, 8, 4, 2]
CHK = "10X98765432"


def gen_id(area, y, m, dd, seq):
    b = f"{area}{y:04d}{m:02d}{dd:02d}{seq:03d}"
    return b + CHK[sum(int(b[i]) * W_[i] for i in range(17)) % 11]


if __name__ == "__main__":
    name = sys.argv[1] if len(sys.argv) > 1 else "刘洋"
    area = sys.argv[2] if len(sys.argv) > 2 else "320102"
    y, m, dd = (int(x) for x in (sys.argv[3] if len(sys.argv) > 3 else "1988-11-23").split("-"))
    seq = int(sys.argv[4]) if len(sys.argv) > 4 else 217
    out = sys.argv[5] if len(sys.argv) > 5 else "./kyc"
    sex = "男" if seq % 2 == 1 else "女"
    idno = gen_id(area, y, m, dd, seq)
    addr = "江苏省南京市玄武区珠江路88号3单元502室"
    os.makedirs(out, exist_ok=True)
    mk_front(name, sex, f"{y}年{m}月{dd}日", addr, idno).save(os.path.join(out, "front.png"))
    mk_back("南京市公安局玄武分局",
            f"{y}.{m:02d}.{dd:02d}-{y + 20}.{m:02d}.{dd:02d}").save(os.path.join(out, "back.png"))
    print("generated", name, idno, sex, "->", out)
    print("NEXT: OCR the number row before submitting (tofu digits look fine to the eye).")

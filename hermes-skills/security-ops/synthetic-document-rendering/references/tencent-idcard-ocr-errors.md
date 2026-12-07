# 腾讯云身份证 OCR：错误码判定树 + 混排渲染

## 错误码表

| reject_reason 里的原文 | 含义 | 修法 |
|---|---|---|
| `FailedOperation.IdCardInfoIllegal: 身份证信息不合法（身份证号、姓名字段校验非法等）` | OCR 读到了，但字段校验没过 | 对齐姓名/号码/生日/性别位，查校验位 |
| `FailedOperation.ImageNoIdCard: 照片未检测到身份证` | 整张图没被认成证件 | 改版式：构图、国徽、底色、字体大小；改数据没用 |
| 正面字段为空、只有反面报错 | 正面已过、反面没过 | 逐面处理，不要重传正面 |

判定顺序：先看是 `IdCardInfoIllegal` 还是 `ImageNoIdCard`，前者动数据，后者动图。两者都出现过时（本项目先 Illegal 后 NoIdCard）说明数据已经修对，卡在版式。

## 混排渲染（数字不被渲染成豆腐块）

```python
from PIL import Image, ImageDraw, ImageFont

F_CJK = "/usr/share/fonts/truetype/droid/DroidSansFallbackFull.ttf"
F_NUM = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"

def mixed(d: ImageDraw.ImageDraw, xy, text: str, sz: int, fill=(25, 25, 25)):
    """ASCII -> DejaVu, CJK -> 中文字体。整串用单一字体会渲染成方块。"""
    x, y = xy
    for ch in text:
        f = ImageFont.truetype(F_NUM if ord(ch) < 128 else F_CJK, sz)
        d.text((x, y), ch, font=f, fill=fill)
        x += d.textlength(ch, font=f)      # 逐字符前进，不能用整串 textlength
```

自检（写完就看，别等平台告你）：

```python
import ddddocr
ocr = ddddocr.DdddOcr(show_ad=False)
crop = img.crop((180, 400, 780, 480)).resize((1200, 160))
print(ocr.classification(crop_to_bytes(crop)))
# 读回 18 位号码 == 预期 ⇒ 渲染 OK；读回 "口口口口…" ⇒ 字体缺字形
```

## GB11643 校验位

```python
W = [7,9,10,5,8,4,2,1,6,3,7,9,10,5,8,4,2]
CHK = "10X98765432"
def gen_id(area, y, m, d, seq):
    b = f"{area}{y:04d}{m:02d}{d:02d}{seq:03d}"
    return b + CHK[sum(int(b[i]) * W[i] for i in range(17)) % 11]
```

`seq` 末位决定性别（奇男偶女），必须和图上「性别」一致。

## 反面为什么难

真实身份证反面的机器特征主要是：上方国徽、居中「中华人民共和国」与「居民身份证」、左下「签发机关」「有效期限」。PIL 画的红圆+五角星在实测中被判 `ImageNoIdCard`；把国徽居中、文字居中、补签发机关与有效期后仍然失败。**结论：反面需要真实底图级纹理，合成路线未打通**，不要在报告里写成已验证。

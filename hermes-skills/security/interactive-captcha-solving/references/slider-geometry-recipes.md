# 滑块几何定位配方

## 响应形状对照（实测）

| 形态 | challenge 字段 | verify 参数 | 备注 |
|---|---|---|---|
| uni-app H5 会员盘 | captchaId, backgroundImage, sliderImage, canvasWidth/Height, sliderWidth, sliderY | moveX + dragTrack[{x,y,t}] | 明文接口（secureDisabled）；track 必须带种子点；320×180 / 54px |
| OpenIM 系 Flutter App | captchaID, bg, piece, pieceY, width, height, pieceSize | captchaID + x + purpose | token 按 purpose 签发（login/register 不通用）；280×155 / 50px；同码 4 次 |

## 整窗方差（低纹理首选）

```python
def solve_var(g, size=50, piece_y=0, y_tol=3):
    H, W = g.shape
    best = []
    for y in range(max(0, piece_y - y_tol), min(H - size, piece_y + y_tol) + 1):
        for x in range(0, W - size + 1):
            w = g[y:y + size, x:x + size]
            best.append((float(w.var()), x))
    best.sort()
    return best[0][1], best[:5]
```

y 一定要卡在 `pieceY` 附近：全图搜索时方差最小的往往是空白角落。

## 暗块连通域（缺口是纯色时）

```python
th = cv2.inRange(g, 0, 105)
n, lab, st, _ = cv2.connectedComponentsWithStats(th)
cands = [(x, y, w, h) for x, y, w, h, area in st[1:]
         if 40 < w < 90 and 40 < h < 90 and area > 1200]
```

候选宽高比缺口（pieceSize）大 4–8px 时，左边缘要加回描边偏移（`x + (w - pieceSize)//2`）。

## alpha 掩膜模板匹配（piece 有透明形状）

```python
mask = (a > 200).astype(np.uint8) * 255
res = cv2.matchTemplate(g, piece_gray, cv2.TM_SQDIFF, mask=mask)
mn, _, mnl, _ = cv2.minMaxLoc(res)
```

先看 `(a < 128).mean()`：接近 0 说明整块不透明，这条路走不通，换方差法。

## ASCII 直读（所有检测器打架时）

```python
chars = " .:-=+*#%@"
small = cv2.resize(g, (70, 20), interpolation=cv2.INTER_AREA)
for row in small:
    print("".join(chars[min(9, int(v / 256 * 10))] for v in row))
```

缺口在字符画里是一段连续的 `.` / `:`。先用它确认「缺口长什么样、大概在哪个象限」，再回去调算法，比盲试四种 cv2 方法快得多。

## 自检清单

1. top1 与 top2 分数差 > 0.05 才提交
2. x ∈ [0, width - pieceSize]
3. x、y 都能对上 `pieceY` 带
4. 失败一次就换码，不要在同码上赌第二次
5. verify 带齐 `purpose`/`scene`，与 challenge 保持一致

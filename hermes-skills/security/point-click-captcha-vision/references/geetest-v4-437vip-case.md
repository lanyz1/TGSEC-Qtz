# 437.VIP 极验 v4 点选实战（2026-11）

目标 `https://23.101.13.71:4991`（多租户博彩 H5，注册页 banner 为 `437 DDD VIP`，
site-config 里 `companyPageName: 48.VIP`）。验证码为极验 v4 `product:'bind'` 点选题。

## 结果

- **真通过一轮**：3.7 秒，`超过 62% 用户`，面板关闭
- 但注册接口返回 `500 {"message":"服务器异常 code:1001"}` → **注册已关**，此路判死

## DOM 选择器

```js
'.geetest_ques_tips img'   // 提示图标，顺序 = 点击顺序
'.geetest_bg'              // 背景（computed style 的 backgroundImage）
'.geetest_refresh'         // 换题
'.geetest_submit'          // 提交
'.geetest_result_tips'     // 结果条（成功文案）
'.geetest_box'             // 容器，成功时 display:none
```

## 抓图（Python + websocket-client）

```python
cdp("Network.enable")
# ... 触发验证码 ...
for ev in events:
    if ev["method"] == "Network.responseReceived":
        p = ev["params"]
        if p["type"] == "Image" and "static.geetest.com" in p["response"]["url"]:
            rid = p["requestId"]
            body = cdp("Network.getResponseBody", requestId=rid)
            raw = base64.b64decode(body["body"])   # base64Encoded=True
```

## 画圈自证（PIL）

```python
from PIL import Image, ImageDraw
im = Image.open("bg.jpg").resize((1800, 1200), Image.LANCZOS)   # 300x200 → 6x
d = ImageDraw.Draw(im)
for i, (px, py) in enumerate(pts):      # 百分比 0..1
    x, y = px * 1800, py * 1200
    d.ellipse([x-40, y-40, x+40, y+40], outline=(0,255,0), width=5)
    d.text((x+45, y-10), str(i+1), fill=(0,255,0))
im.save("marked.png")
```

→ 把 `marked.png` 再交视觉模型判「准 / 不准」→ 修正。

## 坐标 → 视口

```python
rect = js("document.querySelector('.geetest_bg').getBoundingClientRect().toJSON()")
x = rect["x"] + pct_x * rect["width"]
y = rect["y"] + pct_y * rect["height"]
for t in ("mouseMoved", "mousePressed", "mouseReleased"):
    kw = {"type": t, "x": x, "y": y}
    if t != "mouseMoved":
        kw.update(button="left", clickCount=1)
    cdp("Input.dispatchMouseEvent", **kw)
    time.sleep(0.05)
```

## 实测过的题面（证明类别确实随机）

| 轮次 | 提示类别 | 结果 |
|---|---|---|
| 1 | 听诊器 / 蛋糕 / 创可贴 | 坐标读错 → 失败 |
| 2 | 手机充电 / 工厂 / 画笔 | **通过（3.7s）** |
| 3 | 树 / 手工具 / 月亮 | 视觉描述矛盾 → 失败 |
| 4 | 座椅 / 时钟 / 飞机 | 反复漏检 → 放弃 |

## 坑清单

- 提示图标的原 URL 含中文（极验 CDN 路径），**必须 btoa 回传**，否则 404
- 素材会被服务端清空：`NO DATA` 时重开一轮（刷新 → 填表 → 点注册）
- 题目刷新很快，抓图到点击要连贯，别中间做重活
- 这个站的 `verificationId` 每次动态下发，极验通过与否与业务层完全解耦

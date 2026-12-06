---
name: interactive-captcha-solving
aliases: ["登录卡在滑块验证", "滑块拖不过去怎么办", "注册要拖拼图验证", "这个拖拽验证码怎么过"]
description: "Use when a drag-slider captcha gates login or signup."
version: 1.0.0
tags: [captcha, slider, drag, puzzle, uni-app, openim, register, login]
---

# 拖动式验证码（滑块/拼图）过码

滑块不是 OCR 问题，是**契约复刻**问题。像素算准了但轨迹格式不对，服务端只回一句通用的「验证未通过」，很容易被误判成定位算法不行，然后白换几小时 cv2 方法。

## 1. 先摸契约，再动图像

从 H5 bundle 或 APK 里抽出两处调用，缺一不可：

- **challenge**（`/captcha/challenge` 或 `/captcha/init`）：记下响应字段全集 —— `captchaId / bg / backgroundImage / piece / sliderImage / pieceY / sliderY / width / canvasWidth / pieceSize / sliderWidth`。
- **verify**：记下参数名 —— `moveX`（拖动距离）还是 `x`（画布坐标）、是否需要 `scene`/`purpose`、`dragTrack` 的数组形态。

同时确认这条接口是否走业务加密：有的平台给验证码接口显式加了 `secureDisabled`（明文），用业务加密打过去只会得到「参数为空」；反过来，回「缺少安全请求头」说明它是加密接口。两个分支各试一次再下结论。

同一平台的 login / register 可能是**两套 purpose**，token 不通用。

## 2. 轨迹必须原样复刻（最高频的假阴性）

前端如果写 `F.value = [{x:0,y:0,t:0}]` 再往后 push，你生成的 track **必须把 `{x:0,y:0,t:0}` 作为第一个点**。少了这个种子点，x 算得再准也一律「验证未通过」。这是滑块题最常见的一小时的来源。

```python
def track(dx, n=22):
    o = [{"x": 0, "y": 0, "t": 0}]          # 种子点，缺了必失败
    t = 0
    for i in range(n):
        p = (i + 1) / n
        xx = dx * (1 - (1 - p) ** 2.1) + random.uniform(-1.2, 1.2)
        t += random.randint(9, 25)
        o.append({"x": int(max(0, min(dx, round(xx)))), "y": random.randint(0, 1), "t": t})
    o.append({"x": int(dx), "y": 0, "t": t + random.randint(20, 50)})
    return o
```

- 时间戳毫秒、单调递增、起点 0；末点 x 与 `moveX` 一致。
- 不要造完美直线：一两像素抖动 + 末段减速就够。

## 3. 缺口定位：按背景纹理选方法

| 背景特征 | 方法 | 命中判据 |
|---|---|---|
| 低纹理 / 渐变大色块 / piece 整块不透明 | **整窗方差最小**，窗口 = pieceSize，y 限死 `pieceY±3` | top1 方差显著低于 top2 |
| 缺口是暗/亮纯色块 | `connectedComponentsWithStats` 取 40–90px 候选 bbox | 候选 x 与 `pieceY` 同带 |
| 有真实纹理、piece 带 alpha 形状 | `matchTemplate(TM_SQDIFF, mask=alpha>200)` | min 明显低于其它峰 |
| 纹理重复、各检测器互相矛盾 | **灰度缩到 70×20 打成 ASCII 直接看** | 缺口在字符画里是成片的 `.`/`:` |

判据纪律：
- 永远打印 **top5 候选 + 分数**。最高分与次高分差 < 0.05 ⇒ 背景没有区分特征，换方法，不要把猜测当结果。
- 低纹理背景上 `matchTemplate` 会给 0.6 的假峰（每个位置都长得一样），这时只有方差法可用。
- y 用 `pieceY` 卡住，不要全图搜 —— 全图方差最小常落在无关的空白角落。

## 4. 一次一码，四次预算，三种失败语义

- 同一个 captchaId 通常只给 **4 次** verify，超了回「尝试次数过多」；失败即**重新 challenge**，不能复用同一个码。
- 三种错误分开读：
  - `验证未通过 / verification failed` → 几何错（x 不准）
  - `已过期 / expired` → 码被消费或超时
  - `purpose mismatch` → **几何已经被接受**，只是 token 的 purpose 与接口期望不符。这是最有价值的一条：看到它就说明定位算法是对的，去修 purpose 参数，别再调 cv2。
- verify 必须带与 challenge 相同的 `purpose`/`scene`；只 challenge 传、verify 不传，同样报 purpose mismatch。

## 5. 过码之后立刻做的事

- token 一次性（常见 180s），拿到就**立刻**打业务接口，中间不要插调试请求。
- 业务接口的必填字段用**「一次补一个，读报错」**摸：框架会明确回 `X 不能为空` / `cannot unmarshal string into ... int32`，据此定类型（如 `platform` 是 int32 不是 "android"）和嵌套层级（`user.password` 而不是顶层 `password`）。
- 报错文案常被网关脱敏成 `[PWD]`；用 `base64.b64encode(msg.encode())` 打印再本地解码，否则会把「password is empty」误读成字段缺失。

## Pitfalls

- **不要在同一 host 上连打几百次滑块**：实测会把出口 IP 拉黑，主/备两条线路同时空响应，之后连正常页面都打不开。批量枚举前先算配额。
- 不要把 `piece` 当作一定有透明通道：先看 alpha 分布 `(a<128).mean()`，全不透明就按整窗处理。
- 前端做了缩放换算时，`moveX` 用**画布坐标**，不是鼠标位移像素。
- 同一码第二次 verify 容易回「已过期」而不是「未通过」——这是消费语义，不是算法失败。
- 具体 cv2 片段、ASCII 调试法和各平台响应形状见 `references/slider-geometry-recipes.md`。

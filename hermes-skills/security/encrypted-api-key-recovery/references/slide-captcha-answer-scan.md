# Slide captcha: 扫坐标，不要解图

登录/注册闸用 go-captcha 系滑块时（生成接口返回 `{key, image, thumb, thumbX, thumbY, thumbWidth, thumbHeight, width, height}`，`captchaType:"slide"`），**答案空间只有几百个整数**，直接扫比任何图像方法都稳。

## 协议（从 bundle 里确认，不要猜）

```js
confirm({ x: parseInt(T), y: e.thumbY })   // T = 拼图块左边缘，原图坐标
```
→ `POST .../captcha/check` body `{key, x, y}`；成功回 `{"payload":{"token":"<uuid>"}}`。

- `y` 恒等于生成接口的 `thumbY`（块只水平移动）。
- `x ∈ [0, width - thumbWidth]`，整数。
- **失败的尝试不消耗 key**（实测同一 key 连试 150 次仍能命中）。
- **签发出来的 token 是一次性的**：拿它去登录第二次 → "验证码已过期"。

## 解法

```python
def solve(S, BASE):
    p = dec(S.get(BASE + "/api/user/captcha").json()["payload"])["payload"]
    key, ty, tw, w = p["key"], p["thumbY"], p["thumbWidth"], p["width"]
    for x in range(0, w - tw + 1, 2):
        d = dec(S.post(BASE + "/api/user/captcha/check",
                       json={"payload": enc({"key": key, "x": x, "y": ty})}).json()["payload"])
        if d.get("code") == 200:
            return d["payload"]["token"], x
```

约 150 次请求 / ~14 秒（10 req/s），实测命中率 100%。

## 为什么不要解图

- **vision 读缺口会给很自信的错值**：实测报 x=181，真值 132。
- **cv2 模板匹配分数高≠位置对**：alpha 掩码 TM_CCORR_NORMED 峰值 0.92–0.98，但相邻多个候选并列（平顶），选 top1 反复失败。
- **Playwright 拖拽可能完全不动**：React Aria / 自定义事件拦截下，`mouse.down` 后 `[class*=dragBlock]` 手柄不移位，mouseup 也不发 check 请求——表现为"拖了没反应"。而且验证码弹窗本身可能时而是注册页签、时而登录页签，UI 自动化极不稳定。

**判断标准**：答案空间可枚举（< ~500）且失败尝试免费 → 直接扫。

## 确认字段名的位置

验证码封装 chunk 里有字面量 confirm 调用，例如
`confirm:async(r,a)=>{let o=await n({key:t.key,x:Number(r.x.toFixed(0)),y:Number(r.y.toFixed(0))})...}`。
在**解压后**的 bundle 里 grep `captcha/check`、`thumbX`、`thumbY` 即可定位（未解压的 gzip chunk 会 grep 不到）。

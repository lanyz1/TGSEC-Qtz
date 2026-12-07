# go-captcha slide：接口暴力扫描法（免视觉，实测 100%）

适用：登录/注册前挂 go-captcha 滑块，且校验端点对同一 key 允许多次尝试（go-captcha 默认不消费 key，实测 150+ 次无锁）。

## 报文形态（实测）

```
GET  /api/user/captcha
 -> {"payload":"<b64>"}  # 解开后：
    {captchaType:"slide", key:"<uuid>", width:300, height:220,
     thumbWidth:63, thumbHeight:63, thumbX:25, thumbY:107, angle:0,
     image:"data:image/jpeg;base64,...", thumb:"data:image/png;base64,..."}

POST /api/user/captcha/check  {"key":"<uuid>","x":<int>,"y":<int>}
 -> 成功 {"token":"<uuid>"}   # 一次性，用完即废
 -> 失败 {"code":20001,"message":"人机验证失败，请重试"}
```

## 暴力扫描（首选）

```python
p = get_captcha()
key, ty, tw, w = p["key"], p["thumbY"], p["thumbWidth"], p["width"]
for x in range(0, w - tw + 1, 2):            # 步长 2 足够
    d = call("/api/user/captcha/check", {"key": key, "x": x, "y": ty})
    if d.get("code") == 200:
        token = d["payload"]["token"]; break
```

- **y 必须 = `thumbY`**（拼图块固定竖直位置）。传 0 或缺口 y 都会全扫失败。
- 150 次 × ~0.1s ≈ **14 秒必中**；命中用例约每 10 次里 10 次成功（步长 2 时）。
- token 一次性：一次登录一次解；失败后重开 captcha 换 key。

## 为什么不用解图

1. **vision 读缺口不稳**：同一张图可给出 165 / 181 两个相距 16px 的答案；偏差远超容差。
2. **cv2 模板匹配“高分错位”**：alpha>128 掩码 + `TM_CCORR_NORMED` 分数 0.96~0.98，但真值差 1~70px。go-captcha 容差常在 ±2px，**差 1px 也 FAIL**。拿 131、真值 132 就是失败。
3. 接口可重试时，扫描的期望请求数（~110）比“猜图 + 重开”稳定得多。

## 如果只能走 UI 拖拽

- 拖拽比例：`thumb位移 / 手柄位移 = (imgW - thumbW) / (barW - handleW)`，实测 ≈1.05–1.08，不是 1:1。
- React / React Aria 页面：`mouse.down` 在 `.gc-drag-block` 上可能拖不动（合成 click、`element.click()` 都不触发 confirm）。先验证手柄 rect 是否真的移动，没动就别继续。
- 拖完没发 check 请求 = 事件没绑上，换接口路径。

## 与登录联调

- 拿到 token 立刻用（同 session cookie），登录 body 形如 `{username, password, captchaToken, deviceInfo}`。
- token 与 session 绑定；跨 session/跨 IP 复用会报 `验证码已过期，请重试`。
- 登录接口缺设备头会返回 200 空 body（见 SKILL.md §8.6），别把空 body 当验证码失败。

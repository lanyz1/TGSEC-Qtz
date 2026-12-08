---
name: slider-captcha-dragtrack-bypass
aliases: ["滑块要交轨迹怎么过", "拖动轨迹怎么伪造", "滑块要移动距离和轨迹"]
description: Use when a slider captcha needs moveX + dragTrack. 口语：滑块验证码要提交移动距离和拖动轨迹
version: 1.0.0
tags: [captcha, slider, drag-track, registration, cn-app, opencv]
---

# 滑块拼图验证码（moveX + dragTrack）程序化通过

适用：CN 会员/App 后端把登录、注册挂在「拼图滑块」上，`captcha/init` 返回 `backgroundImage`/`sliderImage`（base64）+ `sliderWidth/sliderHeight/sliderY`，`captcha/verify` 收 `moveX` + `dragTrack`，通过后发 `captchaPassToken`。

实测战绩：同一套接口连续通过 2 次，并直接用于完成注册拿 token。

## 1. 接口契约（典型形状）

```
POST /api/client/auth/captcha/init   {scene:"login|register", phone, deviceId}
  -> {captchaId, backgroundImage, sliderImage, canvasWidth, canvasHeight,
      sliderWidth:54, sliderHeight:54, sliderY, expireSeconds:120}

POST /api/client/auth/captcha/verify {captchaId, scene, phone, deviceId, moveX, dragTrack:[{x,y,t}...]}
  -> 200 {captchaId, captchaPassToken, expireSeconds:300}
     20006 请先完成滑动验证 / 20007 滑动验证未通过 / 20008 验证已过期
```

- `scene` 必须与后续调用的接口一致（`login` 的 token 不能给 `register` 用）。
- `phone`/`deviceId` 在 init 与 verify 两侧都要一致。
- **captchaPassToken 一次性**：一个 token 只能配一次 register/login，第二个请求回 `20008 已过期`。想枚举/连打就必须每次重新 init+verify。

## 2. 缺口定位：Sobel 竖边对 + 宽度约束（比轮廓匹配稳）

轮廓/暗块匹配会退化（实测 `sil=0`、`edge=208 vs 260` 互相矛盾）。可靠做法：

1. 取 `sliderY .. sliderY+sliderHeight` 这一条带；
2. 对灰度图做 x 方向 Sobel，按列求和并 5 点平滑；
3. 取局部极大值作为候选竖边；
4. **找相距 ≈ sliderWidth（±4px）的一对峰**，取靠左的那个作为 `moveX`。

实测 `moveX=137` 与目视缺口位置误差 1–2px，一次通过。代码见 `scripts/slider_solve.py`。

## 3. 轨迹合成（dragTrack）

```python
def synth_track(move_x, duration_ms=2400, steps=40):
    track=[]
    for i in range(steps+1):
        p=i/steps; ease=1-(1-p)**3
        t=int(duration_ms*p); t=max(0 if i==0 else track[-1]['t']+12, t)
        track.append({'x':int(round(move_x*ease)),'y':0,'t':t})
    track[-1]['x']=int(move_x); track[-1]['t']=int(duration_ms)
    return track
```

缓出曲线 + 单调递增时间戳 + 末点精确对齐；duration 在 2.2–2.8s 间随机即可。

## 4. 标准流程

1. `secure/handshake`（很多实现要求先建会话，否则 init 回 20015 缺安全头）；
2. `captcha/init` → 存 `captchaId`、解出两张图；
3. 检测 `moveX`；
4. `captcha/verify` → 拿 `captchaPassToken`；
5. 立刻用同一个 token 发目标请求（注册/登录），超 300s 或二次使用都作废。

## 5. 过了验证码之后：注册/登录门的字段阶梯

滑块只是第一段，后面还有字段校验。实测顺序与话术：

```
缺 payPwd            -> 10006 支付密码不能为空
payPwd 非 6 位数字    -> 10006 确认支付密码必须为 6 位数字
未过滑块             -> 20006 请先完成滑动验证
缺邀请码             -> 10006 邀请码不能为空
邀请码不存在         -> 10007 邀请码不存在
```

- 字段名从页面 chunk 里读，不要猜：注册页 chunk 里 `{phone, loginPwd, payPwd, confirmPayPwd, inviteCode, deviceId, captchaId, captchaPassToken}`。
- **错误顺序本身是信息**：`payPwd → captcha → invite`，说明邀请码校验在最后，可以用「有效码 + 已存在手机号」探码而不建号（回「手机号已存在」）。
- **邀请码门可枚举**：实测 6 位数字码从 `100000` 起扫，第 2 个（`100001`）即有效并直接注册成功。低号段优先（`100000-100200`），每次尝试要重过一次滑块，约 3–4s/次，200 个码 ≈ 10 分钟。

## Pitfalls

- **错了就作废**：`moveX` 偏 ±5px 以上回 20007，同一 `captchaId` 再试也没用，必须重新 init。
- **token 一次性**：拿一个 passToken 连打两次 register，第二次必 20008。
- **GET 与 POST**：这类后端常只接受 POST，GET 回 500「系统繁忙」——别把 500 当成接口不存在（实测同一路径 POST 正常返回数据）。
- **探测存在性别用真号**：注册接口在邀请码有效 + 手机号未注册时会**真的建号**（污染）。用已知存在的号或干脆别探。
- 验证码图是 base64 带 `data:image/png;base64,` 前缀，解码前要 `split(',',1)[-1]`。

## 支持文件
- `scripts/slider_solve.py` — 开箱即用：handshake → init → Sobel 竖边对检测 → synth_track → verify，打印 `captchaPassToken`。改 BASE/scene/phone 即可复用。
- `references/member-register-gate-chain-2026-11.md` — 一次完整实操链：POST-only 后端（GET 回 500 不等于路径不存在）、注册字段阶梯、低号段邀请码枚举（`100000→100001` 命中）、注册后的接口面与全阴性 IDOR 矩阵、会员 JWT 形状（HS256 + sess JSON）与跨系统不复用、客服 IM 访客会话保持 token+conversationId 的坑。

---

## 脚本清单

本卡自带 1 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `slider_solve.py` | 滑块拼图验证码：handshake -> init -> Sobel 竖边对检测 -> synth_track -> verify |

```bash
cd /root/.hermes/skills/security/slider-captcha-dragtrack-bypass/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```

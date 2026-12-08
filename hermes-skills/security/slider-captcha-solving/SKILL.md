---
name: slider-captcha-solving
aliases: ["滑块验证码怎么破", "登录被滑块挡住了", "图片滑块识别不出来"]
description: "Use when a canvas slider captcha blocks login."
version: 1.0.0
tags: [captcha, slider, canvas, auth, registration, bypass]
---

# Canvas 滑块验证码：缺口定位 + 轨迹合成 + 换 token

> 实战来源：2026-11 国投六网/国梦族（`/api/client/auth/captcha/init` + `verify`，canvas 320×180、slider 54×54、`sliderY` 随机）。
> 本卡只讲**已验证跑通**的路径：竖边配对定位缺口 → 合成拖拽轨迹 → 拿 `captchaPassToken` → 登录/注册。

## 何时用

- 登录/注册返回 `20006 请先完成滑动验证` / `20007 滑动验证未通过` / `20008 滑动验证已过期`
- init 接口回了 `captchaId` + `backgroundImage`(base64 PNG) + `sliderImage`(base64 PNG) + `sliderY` + `canvasWidth/Height` + `sliderWidth/Height` + `expireSeconds`
- 后续请求需要 `captchaId` + `captchaPassToken`

## 1. 先摸契约（一次 init 就够，别猜）

```
POST /api/client/auth/captcha/init    {"scene":"login|register","phone":"<手机号>","deviceId":"<uuid>"}
 → data: {captchaId, backgroundImage, sliderImage, sliderY, canvasWidth:320, canvasHeight:180,
          sliderWidth:54, sliderHeight:54, expireSeconds:120}

POST /api/client/auth/captcha/verify  {"captchaId","scene","phone","deviceId","moveX","dragTrack":[{"x","y","t"}...]}
 → 200  {captchaId, captchaPassToken:"cps_…", expireSeconds:300}
 → 20007 滑动验证未通过（x 偏了）
 → 20008 滑动验证已过期（token 已用/超时）
```

**captchaPassToken 是单次消耗品**：每次 login/register 前都要重新过一次滑块；一个 token 只能配一次业务请求。
因此枚举/喷洒类流程的速率上限 ≈ 1 发 / 2–3 秒，排期时按这个算，别按纯 HTTP 速率算。

## 2. 缺口定位：竖向边缘配对（实测一次过）

**失败过的做法先记住**：用滑块图的 alpha 轮廓/模板匹配去背景里找缺口，在「滑块块是实心方块」时
会稳定退化成 `x=0, score=1.0`，拿它提交必回 `20007`。不要在这个方向上反复调阈值。

可靠做法：

1. 背景图转灰度，只取 `y = sliderY .. sliderY+sliderHeight` 这一条横带
2. `Sobel(dx)` 取绝对值，按列求和 → 竖向边缘能量
3. 5 点滑动平均去噪
4. 取「局部极大且 > P80」的列作候选峰
5. **在候选峰里找相距 ≈ sliderWidth 的一对**，取**左峰**作为 `moveX`
6. 视觉核验一次（把图给多模态看一眼缺口左边缘），误差应在 1–2px 内

脚本 `scripts/slider_movex.py` 把 init → 检测 → 轨迹 → verify 串成一条命令。

## 3. 轨迹合成

- 步数 40；ease-out：`x = moveX * (1-(1-p)^3)`；`t` 单调递增；末点精确等于 `moveX`
- 时长 2.0–3.0s；`y` 恒 0
- 校验值允许 ±1–2px 误差时，可用检测值做 `0/±1/±2` 小步重试，但**多数实现一次失败就作废该 captchaId**，重试通常要重新 init

```python
def synth_track(move_x, duration_ms=2400, steps=40):
    tr=[]
    for i in range(steps+1):
        p=i/steps; x=int(round(move_x*(1-(1-p)**3)))
        t=int(duration_ms*p)
        if tr: t=max(t, tr[-1]['t']+12)
        tr.append({'x':x,'y':0,'t':t})
    tr[-1]['x']=int(move_x); tr[-1]['t']=int(duration_ms)
    return tr
```

## 4. 接到登录/注册

字段名**从页面 chunk 读**，不要猜：`grep -o 'register({[^}]*}' assets/pages-register-*.js` / `grep payPwd`。

一例（同类实现可直接套）：

```
register: {phone, loginPwd, payPwd(6位数字), confirmPayPwd, inviteCode, deviceId, captchaId, captchaPassToken}
login:    {phone, loginPwd, deviceId, captchaId, captchaPassToken}
```

错误阶梯也是探测工具：先回 `支付密码不能为空` → 再回 `请先完成滑动验证` → 过滑块后回 `邀请码不能为空`，
逐级补齐字段即可，不用一次猜全。

## 5. 注册门：邀请码先枚举低段

- 邀请码常见 **6 位纯数字 + 顺序生成**（同批账号只差末几位：`…7401/7402/7403/7404`）
- 实测：某盘 `100000` → `邀请码不存在`，**`100001` → 注册直接 200**（低于 6 位的码也可能存在）
- 判定只用错误串：`邀请码不存在` / `已停用` / `不能为空`；**用无效码探测不会建号**
- 速率受滑块限制（1 发 / 2–3 秒），先扫 `100000–100100` 这类低段，再考虑按已知码的末几位扩

## 坑

- **实心滑块块别用轮廓/模板匹配** → 会稳定返回 0；改竖向边缘配对（§2）
- **`GET` 打这类 API 可能回 `500 系统繁忙`，不是 405/404** → 「GET 500 ≠ 接口不存在」，换 POST 再判；本族实测所有业务接口只认 POST
- **captchaPassToken 单次使用**，拿到后立刻配业务请求；过期窗口常写 300s，但用过一次就废
- **一个 captchaId 失败一次通常就作废**，重试要重新 init；±1px 微调重试只在少数实现上值得
- 滑块失败计数有的会进风控（账号/手机号维度），枚举时每个号每轮别超过个位数次

## 支持文件

- `scripts/slider_movex.py` —— init → 竖边配对定位 → 合成轨迹 → verify，一条命令拿 `captchaPassToken`（参数化 base/scene/phone，失败自动换新 captcha）
- `references/zglw-gtgm-2026-11.md` —— 国投六网/国梦族实战记录：captcha 契约、注册/登录字段、邀请码枚举命中 `100001`、会员 API 95 端点与 POST-only 判据

---

## 脚本清单

本卡自带 1 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `slider_movex.py` | Canvas 滑块：init -> 竖边配对定位缺口 -> 合成轨迹 -> verify -> captchaPassToken |

```bash
cd /root/.hermes/skills/security/slider-captcha-solving/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```

---
name: cn-member-slider-register-gate
aliases: ["滑块验证过不去", "注册非要邀请码", "登进去先拉滑块", "没邀请码注册不了"]
description: "Use when CN member app slider+invite-code gates login."
version: 1.0.0
tags: [captcha, slider, register, invite-code, uni-app, cn-member, signed-api]
---

# CN 会员 App：自绘滑块 × 邀请码注册门 × 签名 API

适用：国投六网 / 国梦资产 这类白标会员盘（uni-app / Vite H5 + `/api/client/*` 签名接口）。
特征：登录/注册前挂**自绘滑块**（不是 AJ-Captcha），注册另加 `inviteCode`，业务接口走 `X-XL-*` 签名信封。

## 1. 自绘滑块：竖边对 + 宽度约束（实测稳定）

接口（这套模板通用）：
```
POST /api/client/auth/captcha/init   {scene:"login|register", phone, deviceId}
  -> {captchaId, backgroundImage, sliderImage, sliderY, canvasWidth:320, canvasHeight:180, sliderWidth:54, sliderHeight:54, expireSeconds}
POST /api/client/auth/captcha/verify {captchaId, scene, phone, deviceId, moveX, dragTrack:[{x,y,t}...]}
  -> 200 + {captchaPassToken:"cps_...", expireSeconds:300}
```

解法（不要用 alpha 轮廓 matchTemplate，该族实测 `sil=0`）：
```python
gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY).astype(np.float32)
band = gray[sliderY:sliderY+54, :]
gxs  = np.convolve(np.abs(cv2.Sobel(band, cv2.CV_32F, 1, 0, ksize=3)).sum(axis=0), np.ones(5)/5, mode="same")
cands = [(gxs[x], x) for x in range(6, len(gxs)-6)
         if gxs[x] == gxs[x-6:x+7].max() and gxs[x] > np.percentile(gxs, 80)]
# 取峰对：|x2-x1| ≈ sliderWidth(54)，左边即 moveX
moveX = best_pair_min_x
```
轨迹：`ease = 1-(1-p)**3`，40 步，`t` 递增 ≥12ms、末点对齐 moveX。

硬规矩：
1. **captchaPassToken 单次用**（二次提交 → `20008 滑动验证已过期`）⇒ 每次尝试都要重新 init+solve。
2. `scene` 要与业务一致（login/register），`phone` 一并带；不合法回 `10006 滑块验证场景非法`。
3. 同一后端 **GET 一律 500 系统繁忙**，不是接口不存在；全部用 POST。
4. 图片分辨率/缺口语义固定（320×180、54×54），换站先打印 `canvasWidth/sliderWidth` 校准。

## 2. 注册字段阶梯（错误就是 schema）

拿空 body 起步，逐次按 10006 报的字段补：
```
{}                                -> 10006 支付密码不能为空
{phone,loginPwd,payPwd:"123456"} -> 10006 确认支付密码必须为 6 位数字
{...confirmPayPwd}                -> 20006 请先完成滑动验证
{...captchaId,captchaPassToken}   -> 10006 邀请码不能为空
```
结论：`phone + loginPwd + payPwd(6位数字) + confirmPayPwd + inviteCode + captchaId + captchaPassToken`。
登录：`phone + loginPwd + deviceId + captchaId + captchaPassToken`。

## 3. 邀请码：枚举 + 存在性 oracle

- 邀请码通常是 **6 位数字且按用户递增**（实测同一批账号 7401/7402/7403/7404，前 2 位随机）。
- **按顺序枚低段很划算**：`100000` 报「邀请码不存在」，`100001` 直接注册成功 → 先扫 `100000-100200`，别一上来就扫 1e6。
- **手机号存在性 oracle**：用已确定存在的手机号 + 任意码提交注册 —— 无效码先报「邀请码不存在」，有效码才会进到手机号校验（「手机号已存在」/直接建号）。想只探测不建号，就用已存在的手机号。
- 跨站不通用：同一运营方不同白标（国梦 vs 国投六网）邀请码空间**各自独立**，A 站的码在 B 站报「不存在」。

## 4. 注册成功之后（带证据的产出）

- token 是 HS256 JWT：payload 常含 `uid / typ:"client" / sess:"{deviceId,kycStatus,...}" / exp`。
- 先枚举 app chunk 里的 `/api/client/*` 全量端点（本族实测 95 条），再逐条测。
- **IDOR 默认是负的**：`team/level-detail`、`message/detail`、`order/detail`、`user/info` 传 `userId/uid/parentId/id/phone` 都只回自己。要点是把「换参数无变化」写成 N 条全否的证据。
- **上传口**：`common/upload` 常 200 但落 COS（`<cdn>/misc/<日期>/<md5>.png`，强制 .png、hash 命名）→ 当图床，不是 getshell。
- **KYC 外链**：`kyc/submit` 多报「图片必须传相对路径」= 外链信标/SSRF 死；但会回「该身份证号已被使用」= 身份证存在性 oracle。
- JWT 伪造（alg=none / 空密钥 / 弱密钥）实测全 401，别当默认突破口。

## Pitfalls

- 不要把 500 当“接口不存在”：这套模板的 `GET` 全部 500，先换 POST 再判。
- 不要拿 silhouette matchTemplate 解这类滑块（缺口语义是“亮边暗块”，不是透明轮廓）。
- 邀请码枚举前先探一个无效码 + 一个已知码，确认错误词汇（不存在 / 已停用 / 不能为空）再开扫。
- 建号前想清楚归属：同一运营方的不同白标库可能独立，别把 A 站账号当 B 站凭证。
- 账号锁是账号维且阀值极低（4–5 发/30 分钟）；用错密去“探锁态”会把窗口烧掉，读上一次响应即可。

## 参考

- `references/zglw-slider-solver-2026-11.md` — 完整滑块求解 + 注册/登录调用代码

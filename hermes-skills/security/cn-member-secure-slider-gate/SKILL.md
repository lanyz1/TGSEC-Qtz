---
name: cn-member-secure-slider-gate
aliases: ["滑块验证怎么过", "XL握手过不去", "接口要滑块怎么绕", "验证码拖不过去"]
description: Use when CN member APIs use X-XL handshake + slider.
tags: [apis]
---

# 中国会员盘：安全信封 + 自研滑块注册关

触发：`20015 缺少安全请求头`、`/api/client/secure/handshake`、`X-XL-Signature`、`20007 滑动验证未通过`/`拖动时间异常`、`scene 不能为空`、gis20x/webh5/guomeng 同栈。

## 总分流

```
打到加密会员 API
  ├─ 缺 X-XL-* → 先做握手（见 api-crypt-handshake-reversal §五）
  ├─ captcha init/verify → 明文（secureDisabled），register → 加密
  ├─ 20007 拖动时间异常 → 加长 dragTrack 时长（guomeng ≈1100ms+）
  ├─ 全 X 步进仍一律 20007 → 环境校验，换同族可过前端（guomeng）或真浏览器同出口
  └─ import 含顶层主流程的脚本突然 REG_OK → 副作用，别当成功手段复用
```

## Captcha 契约

```json
{"captchaId":"cpt_...","scene":"register","phone":"186...","deviceId":"...",
 "moveX":129,"dragTrack":[{"x":0,"y":0,"t":0},{"x":15,"y":0,"t":80},...]}
```

- `t` = **相对毫秒**（按下起算），不是 unix ms
- `moveX` = 画布坐标；UI 缩放后屏幕像素用 `gap/max_move*(trackW-thumbW)` 换算
- Playwright：拖 **`.captcha-thumb`**，别拖 **`.captcha-piece`**

## Register：先看 `secureDisabled`，再决定要不要套信封

同协议两族字段/传输不一致，**禁止默认 `create_envelope`**：

| 族 | 前端标志 | register/login 体 | 典型域名 |
|----|----------|-------------------|----------|
| 国梦/gis20x | 加密默认开 | **加密信封**；字段 `phone,loginPwd,payPwd,confirmPayPwd,inviteCode,deviceId,captchaId,captchaPassToken` | `guomeng.zglw-ops.top` / `gis20x.zglw-ops.top` |
| 智康天工/muxinzx | `Fo={secureDisabled:!0}` | **明文 JSON**；字段 `phone,loginPwd,inviteCode,deviceId,captchaId,captchaPassToken`（**无 payPwd**，支付密后置 `/user/pay-pwd/init`） | `mob.muxinzx.com` / `mobile.zktg365.top` |

判据：APK `app-service.js` 搜 `secureDisabled:!0` / `Fo=`。对明文栈套信封 → 稳定 `10006 手机号不能为空` / `登录密码不能为空`（字段在 ciphertext 里，服务端当空 body）。

邀请码公式（国梦实测）：尾 5 位 − 23456 = uid。智康侧邀请常为 6 位选填，公式不通用。

## Pitfalls（国梦/gis20x/muxinzx 2026-11 实测）

- **`import wave_continue` / 同类脚本会跑顶层主流程**：文件末尾有 `REGISTER`/`ALL_DONE` 副作用，import 即喷密+注号。复用 `find_gap`/`synth_track` 必须**复制函数**或拆成纯库，禁止当 module import。
- **Playwright 拖错元素**：拖 `.captcha-piece`（拼图块）不会发 verify；必须拖 **`.captcha-thumb`**。`moveX` 仍是画布坐标，屏幕像素 = `gap/max_move*(trackW-thumbW)`。
- **gis20x ≠ guomeng 滑块**：同协议同轨迹，guomeng 可过、gis20x 全 X 步进仍一律 `20007` = **环境校验**，换同族可过前端或真浏览器+同出口，别再烧缺口算法。
- **墙钟**：相对 `t` 之外，部分栈还看「按下到提交」墙钟 ≈ `duration_ms`；过短易 `拖动时间异常`。
- **verify=200 但 register 立刻 `20007 滑动验证未通过`（muxinzx 明文栈）**：不是缺口算法坏了，是 **register 二次环境校验**。同 Session + 同 deviceId + 大陆粘出口 + 不重刷 captcha 仍挂 → 停脚本空转，改 **浏览器真拖**（或抓真实 verify→register 差分字段）。captcha 一次性：verify 成功后换 invite 再 POST 会再次 20007。
- **Playwright `locator.drag_to` 可过 muxinzx（2026-11-04）**：对 `.captcha-thumb` → 轨道终点 `drag_to`，verify=`200`；脚本合成轨迹仍常卡 20007。过关后 register 常见 **`10007 邀请码不存在`**（不是环境校验了）。
- **智康邀请码是字母数字 6 位，不是国梦 uid+23456**：实测命中 `111111` / `8BRJ6Q` / `85QHFQ` / `C7PB5S`；数字短字典可先扫，字母数字再扩。邀请码命中后立刻拿 token 挂树——本族 **team/level-detail 仅己树、user/info 忽略外来 userId（无 IDOR）**，别指望挂树出全库。
- **H5 加密 body 可能只有三字段**：浏览器抓到的 secure POST 常是 `{ciphertext, iv, bodySha256}`（无 `alg`/`sessionId`）；签名串仍按 X-XL 九段 HMAC。离线客户端复现时按抓包体形状发，别强塞国梦全字段信封。
- **KYC 字段（muxinzx）**：`realName` / `idCardNo` / `idCardFront` / `idCardBack`；图必须先走 **multipart upload** 拿站内 URL，再 submit。`POST /api/client/common/upload` 塞 JSON 一律 `500 系统开小差`——外链/信标 URL 直接塞 KYC 会被 `请上传身份证正面照片` 挡死。
- **PK hash 必须对账**：`guomeng` / `gis20x` / `mob.muxinzx.com` 三套 RSA publicKey **sha256 前缀不同** = 不同租户密钥，握手客户端不能混用。

## 与伞卡关系

- 握手算法细节 → `api-crypt-handshake-reversal` + `references/x-xl-secure-handshake.md`
- 图形/极验/AJ-Captcha 通用箱 → `captcha-registration-bypass`（用户自有，需 `hermes curator adopt` 才能改）
- 分发链出 APK → `app-sideload-distribution-pentest` §1a / `references/pdoob-admindabao-packaging.md`

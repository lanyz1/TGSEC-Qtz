---
name: slider-captcha-purpose-binding
aliases: ["登录卡在滑块上", "注册要过滑块怎么办", "滑块绑在登录口怎么绕"]
description: "Use when a login or register is gated by a slider captcha."
version: 1.0.0
tags: [pentest, captcha, slider, login, automation, gated]
---

# 滑块验证码：契约先对齐，再谈定位

滑块类验证码（返回 `bg` / `piece` / `pieceY` 三张图）真正耗时间的不是图像识别，是**契约没对齐**：
token 绑定 purpose/scene，verify 少回传一个字段就恒报 `captcha purpose mismatch`，
而你的 x 其实早就对了。定位算法的迭代成本远低于契约的猜测成本。

## 0. 先分类型，不要上来就写识别

| 响应字段 | 类型 | 路线 |
|---|---|---|
| `bg` + `piece` + `pieceY` + `pieceSize` | 滑块 | 本文 |
| 4 位字符的 `img` (base64) | 字符 OCR | ddddocr；带干扰线的彩色图命中率可能为 0，见第 5 节 |

## 1. 契约：purpose/scene 必须双向回传

```
POST /captcha/challenge?purpose=register     # purpose 常在 QUERY，放 body 会被忽略
POST /captcha/verify {captchaID, x, purpose} # verify 少传 purpose -> "captcha purpose mismatch"
```

判据：拿 login 的 token 去打 register 回 `purpose mismatch`，就证明 token 是 purpose 绑定的。
token 内嵌 purpose（JWT 第二段 base64 后能看到 `...register`），先解得出来再往下做。

**先验证 purpose 参数到底生不生效**：同一个 challenge 分别传 `purpose=login` / `purpose=register`，
把 token 第二段解码对比。两者完全一样 = 参数名错了（换 `scene`/`type`）或该路不接受，
接下来多少轮 verify 都是白跑。

`x` 正确但返回 `purpose mismatch` 而非 `verification failed` —— **这是好消息**，说明定位已经对了。

## 2. 定位：最小方差，不是模板匹配

拼图缺口是一块**纯色块**，模板匹配在有背景纹理的图上会漂。用 50×50 滑窗扫「局部方差最低点」：

- **y 必须约束在 `pieceY±3`**。全图搜索会锁到背景暗区（实测一个案例 pieceY=20、全图最低方差落在 y=84）。
  这一约束把命中率从「偶尔对」拉到「大约六成」。
- 命中率不是 100%，按 **2–3 次重试**预算，每次重试都重新 challenge（token 一次性）。
- 边界：x 需要留出 piece 宽度，别把右侧切掉。

`scripts/slide_var.py` 是可直接调用的实现（传 bg/piece base64 + pieceY，回 x）。

## 3. 轨迹不只是 x

很多实现校验轨迹点：

- **起点必须带 `{0,0,0}`**，不带则恒回「滑动验证已过期」。
- 中段加速度曲线、末段回弹、时间戳递增（常见 8–20ms/点），匀速直线容易被判 bot。
- 总时长控制在 500–900ms。

## 4. 一次性 token 与出口 IP

- token 约 180s 过期，且**用一次就废**。每次尝试都必须重新 challenge。
- **高频跑滑块会封源 IP**：整条线路变空响应（甚至 HTTP 000），但 ICMP 仍通——应用层 DROP，不是线路故障。
  多线路备份（如签名过的 `lines.json`）封的是**出口 IP**，换线路不等于换 IP。
  到这一步就停，换出口或转其它攻击面，不要继续打。

## 5. 字符验证码：命中率用错误码量化，别靠感觉

带干扰线的彩色字符验证码，ddddocr（默认/beta）实测可能 **0/20**；
HSV 分离、形态学去线、逐字符分割四版预处理也救不回来。若依这类需要**专用训练模型**。

量化方法（重要）：登录失败回两种不同文案时，可以用它分「验证码错」还是「密码错」：

```
回「验证码错误」   -> OCR 没命中
回「密码错误/用户不存在」 -> OCR 命中了，密码错
```

两种都不出现（回「验证码不能为空」）则参数名或字段位置不对。
**只要 OCR 命中率 > 10%，配上重试就能完成登录尝试**；命中率为 0 就去换模型，
不要在同一个 OCR 上叠第六版预处理。

## 坑

- 把 `purpose mismatch` 当成定位错 → 实际上是 verify 漏传 purpose，白重调算法。
- challenge 的 purpose 放 body → 被忽略，token 永远是默认 purpose。
- 全图求最低方差 → 锁到背景暗区，必须限制 y。
- 轨迹不带 `{0,0,0}` 起点 → 恒报过期，看起来像 token 失效。
- 重试时复用旧 captchaID → 一次性 token，旧的一定失败，以为是定位不准。
- 连续跑几百次滑块把出口 IP 跑封 → 整条线路空响应，误判为「服务挂了」。

---

## 脚本清单

本卡自带 1 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `slide_var.py` | Generic slider captcha solver: minimum local variance inside pieceY band. |

```bash
cd /root/.hermes/skills/security/slider-captcha-purpose-binding/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```

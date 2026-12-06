---
name: login-protocol-reversal
aliases: ["登录接口怎么自动化", "登录包加密怎么破", "抓包看不懂登录参数", "登录签名一直变怎么搞"]
description: Use when a login endpoint blocks automation or guessing.
tags: [login, captcha, brute force, spa, api, contract, auth]
---

# Login Protocol Reversal & Paced Credential Testing

用在这一类场景：登录接口一直 400 / “格式不正确”，或者你已经跑了一轮字典但没有任何证据表明**密码被真正校验过**。
2026-10 实战（Go API + Ionic/React SPA + AJ-Captcha）全套跑通，并因此发现一整轮字典其实是空转。

## 1. 先把契约抄全，不要猜字段名

登录 payload 的字段名、加密方式、验证码形态，必须从客户端 bundle / APK 里读出来：

```text
搜 "/auth/login"、“login”、payload 对象字面量；注意表单 state → 提交时可能的重命名
（实战：前端表单叫 countryCode，提交时构造 {phoneCountryCode, phoneNumber, password}）
```

**判据——错误码给你分层：**

| 返回 | 含义 | 动作 |
|---|---|---|
| `BAD_REQUEST` / “手机号国家号格式不正确” / “参数错误” | 契约错（字段名、格式） | 回去读 bundle，别继续跑字典 |
| `INVALID_CREDENTIALS` / “账号或密码错误” | **真的在验密码** | 可以开始凭据测试 |
| `captchaRequired` / `state` 字段 | 前置门，密码还没验 | 先解门（§3），否则字典 100% 空转 |

同一登录接口常有多条认证路径（password / internalJwt / external+bindToken），各自校验完全不同；
先看清哪条能用，再选打法。

### 1b. SPA / uni-app 面板的三层暗坑（实测）

- **字段名大小写与重命名**：uni-app 面板的登录 chunk（`assets/pages-login-login.*.js`）里，提交对象常用首字母大写——`{UserName, Pwd, Phone}`，而表单 state 叫 `user_name / pwd / phone`。用表单名提交，服务端读到空值，回你一个「账号或密码错误」——看上去像真在验密，实际是契约错。必须从 chunk 里找构造 payload 的那几行（如 `login.user_name` → `UserName:...`）。
- **Origin / Referer 同源硬校验**：同一接口缺 `Origin`/`Referer` 时返回 **403 + 通用文案**（如 `{"code":1,"msg":"操作失败"}`），不是凭据错。错误码分层里再加一层：**403 通用错误 = 请求层被拒，先补同源头再谈密码**。带上 `Origin: http://host:port` 与 `Referer: .../pages/login/login` 后，同一请求立刻返回真实的「账号或密码错误」。
- **锁定语义先读文案再试密**：回显写「错误3次及以上账号会自动冻结」时，先用**确定错误的字段名/头**做探路，每个字段错误都在烧目标账号的次数；契约确认后再用真字典，且只用小表（品牌/年份/中文常见）。
- **注册开闭**：`/api/register` 能返回业务错误 ≠ 注册可用；注册按钮是否显示由前端 settings 的 `is_register==1` 控制。字段同样是 `{UserName, Pwd, Pwd1, Phone, Yzm}`，**注册成功直接回 JWT**（可当会话用）。不传 `Yqm`（邀请码）也能开号时，说明平台开放注册，先判断它是不是第三方公开服务而不是目标自有系统。

## 2. 先做一次“正控制”再投入

在跑任何字典之前，确认三件事：

1. 错密码返回的是 `INVALID_CREDENTIALS`（而不是格式错/风控）；
2. 门的触发条件已知（几次失败、按 IP 还是按账号）；
3. 目标账号**很可能存在**。存在性线索：注册接口是否先查重（不查 = 无 oracle）、登录失败文案是否区分、
   whois/域名注册人手机号是否真是平台用户（实战教训：whois 手机多半是**域名代理商**的，不是用户，
   对它跑 6758 条字典全空）。

没有 1、3 的把握就不要上大字典——你会在一个不存在的账号上烧掉几小时。

## 3. 验证码门的语义测络（决定可行性，比解法本身值钱）

实战测得的通用规律（同一套后台产品很可能一致）：

- 门是 **IP + 账号双维度**：新号前 3 次免费，第 4 次起 `captchaRequired`；账号被标记后换 IP 无效；
  同一 IP 上失败够多后，连没碰过的号也要验证码。
- `checkCaptcha` 换来的 `captchaVerificationToken` 有效期 300s，**不是一次性，但只放行 1–2 次 login**。
- 吞吐 = 解一个验证码 ≈ 1–2 个密码。实测 4 worker 0.65 次/秒、10 worker 1.3 次/秒
  （每个 worker 自己解自己的，token 可并存；不要共享一个 token 队列）。

AJ-Captcha 点选（clickWord）的完整协议、AES-GCM(secretKey) 加密、ddddocr 解算代码、一次机会/坐标系的坑，
全部在 `references/aj-captcha-clickword-solver.md`。

## 4. 节奏与硬停止

```text
worker(pw):
  tok = solve_captcha()        # 自己取自己解；解不出就换一张，不拿错点位硬提
  r = login(pw, tok)
  HIT  -> 存 token，立刻转 after_login 拓数据
  INVALID_CREDENTIALS -> 记 tried，下一个
  其它 -> token 被消耗/失效，重新解
```

硬停止条件：

- 同一错误码重复 N 次且分布无变化 → 说明目标不存在或门没解对，换方向
- 字典跑完无命中 → 不得写成“曾经口令正确但被拦截”；没有正样本就没有结论
- 大字典（>1 万）先报备；小字典（品牌/人名/手机号变体 + 中文常见）先跑

## 5. 交付前自检

- 有正控制吗？没有就不能声称“爆破失败”或“密码正确被拦”。
- 记录每轮字典的 tried 数与错误码分布（写案卷），便于下次接着跑。
- **向用户要凭据前，先查会话记录/案卷**：用户说“我不是给你了吗”时，先在消息历史里核实
  （本次实战：用户以为给过账号，实际从未发过——先摆事实再要，别直接反问）。
- 账号不等于后台：拿到用户 token 后的第一梯队是 profile / wallet / team / 流水 / KYC 上传配置，
  再测 IDOR 与上传；这些接口清单可从 H5 bundle 一次性拉全。

## 6. Jeepay / 云信达：字段全 Base64（2026-11）

`POST /api/anon/auth/validate` 的 body **不是明文用户名密码**：

```
ia = b64(username)
ip = b64(password)
vc = b64(captcha)
vt = b64(vercodeToken)   # 来自 GET /api/anon/auth/vercode
mc = b64(googleCode or "")
lt = b64("WEB")          # 缺则「参数lt必填」；商户/代理试 MCH/AGENT
```

明文投递会一直卡在参数/验证码层。前端搜 `gBase64.encode` + `auth/validate`。
oracle：`验证码有误` = 密码未验；`用户名/密码错误` = 真凭据层。OCR 不稳时循环刷码直到出后者再计字典。
完整旁线见 `pay-channel-admin-pivot`。

## 相关

- 图形/点选验证码 OCR 本身：另一个（用户自有）卡 `captcha-ocr`；本卡的 reference 补了 clickWord 的协议与门语义
- 前端加密/签名：`js-reverse`、`webapp-api-crypto-reverse`
- 支付/Jeepay 旁线：`pay-channel-admin-pivot`

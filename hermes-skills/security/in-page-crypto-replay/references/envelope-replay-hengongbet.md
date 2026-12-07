# 信封重放实战：AES-GCM + RSA-OAEP + HMAC-SHA512

样本：`hengongbet.cc`（白标盘口；Cloudflare + AWS WAF + Next.js/Turbopack + Chakra UI；网关前缀 `/gtw/*`）。
本文件只写可复用结论，密钥值全部省略。

---

## 一、协议形状（`T()` 统一加密函数）

```
o = Math.floor(Date.now()/1000)           // header x-t
n = crypto.randomUUID().replace(/-/g,"")  // header x-n

AES-256-GCM(data, 12B random IV) → b
d = base64(aesKey) + ":" + base64(iv)
y = base64(RSA-OAEP(SHA-256)(d)) → k

body   = {k, b}
sig    = hex(HMAC-SHA512(JSON.stringify(body) + o + n, SEC))
header = {x-t: o, x-n: n, x-s: sig, x-e: "TRUE"}
```

`data === null` 分支只发签名不发 payload —— 服务端照样验签。这条分支是「签名是唯一门槛」的最佳证据链：
加密请求 200 / 空 body 签名 200（只报业务字段缺失）/ 裸请求 400 `Invalid ... Signature`。

---

## 二、密钥获取

`env.ENC_SEC_KEY` / `env.ENC_PUB_KEY` 运行时注入，静态 grep 无果。
`Page.addScriptToEvaluateOnNewDocument` 注入 `crypto.subtle` hook（见 SKILL.md 第 2 节）→ reload，
首页自动发的 `get-*-url` 请求就把 HMAC 密钥、RSA 公钥、AES key、IV、明文 body 全交出来。

hook 抓到的明文上下文（白标/租户参数，注册登录都要带）：
```json
{"prvCode":"MAX","curCode":"MYR","langCode":"EN_MY","domUrl":"https://<host>","gmeCodeVal":"Aggr-MAX-Lobby"}
```

---

## 三、为什么必须页面内重放

| 方式 | 结果 |
|---|---|
| requests + 正确签名 | 405 `Human Verification` |
| curl_cffi chrome131 | 403 `Just a moment...`（cf_clearance 绑 UA+TLS） |
| 页面内 fetch | 200 |

判层证据：405 页面带 `window.gokuProps={key:…}` → AWS WAF Bot Control；
403 带 `Just a moment...` → Cloudflare clearance。两者都不是签名错误。

---

## 四、字段 oracle 全链（从零到完整注册 payload）

链式补字段，每轮只补报错点名的那个：

1. `crt` → `usrnm must not be empty` → 补 usrnm
2. → `pw must not be empty` → 补 pw
3. → 密码规则（≥1 数字 + ≥1 字母，禁空格与特殊字符；`Test@12345` 因 `@` 被拒）
4. → `30033 Invalid Referral Code` → 补 refCode，试 `"0"` / `"null"` 直接过
5. → `170002 Member Otp Not Found` → 进入 OTP 环节

最终 payload（从 bundle 的 onSubmit 还原，比 fuzz 快十倍）：
```json
{"curCode":"MYR","usrnm":"…","pw":"…","ctryCode":"MY","refCode":"0",
 "fp":"<指纹>","fpPlus":"<指纹plus>",
 "phnNum":"198765432","telCode":"+60","otpCode":"123456"}
```

手机号语义（易错点）：
- `telCode` 必须带 `+`；`"60"` → `80038 Invalid Phone number`
- `phnNum` 用本地格式、不带国家码；`60198765432` → 同样 80038
- 两个字段分开传，缺 `telCode` 会让报错锚定在 `phnNum` 上，误导排查方向

OTP 分支叉（后端只用 `== null` 判空）：
```
otpCode 缺失/null        → 170002 Member Otp Not Found
6 位任意数字              → 170002（去查记录，说明进对了分支）
"" / "0" / " "            → 170014 Invalid OTP（进比对分支）
```

---

## 五、OTP key 分域（本例卡点，仍未收口）

`send-phn-otp` 在 `/gtw/prv/public/prtl/`，`crt` 在 `/gtw/ply/public/prtl/` —— **两套服务**。
发码每次成功、注册侧永远 `170002 Member Otp Not Found`；换 `fp`、换号码格式、换带不带 `+` 全试过，都不对齐。
结论：不是格式问题，是两套服务各有独立 OTP 存储。

未验的下一条路：**同前缀**的配套发码/校验 —— `/gtw/ply/public/prtl/send-fp-phn-otp` 与
`/gtw/ply/public/prtl/ver-otp-fp`（action 名 `sendPhoneFingerprintOtp` / `verifyFingerprintOtp`）。

教训：拿到「发码 + 校验」一对接口，**先确认两边网关前缀一致**，再研究参数。

---

## 六、可报漏洞面（此类白标通用）

- 加密密钥硬编码前端、签名可任意伪造 → 全站 API 伪造（严重）
- 未授权 `send-phn-otp` / `send-eml-otp` → 任意号码/邮箱短信邮件轰炸
- 登录响应差分 → 账号存在性枚举（`20007 已锁定` vs `30039 密码错`）
- 邀请码 `"0"` / `"null"` 绕过 → 无邀请即可注册
- 未授权入口接口（`get-*-url` 类）泄露内部跳转与租户配置

---

## 七、IP 封禁处置

被 AWS WAF / CF 按频率打成 IP 级封禁后，挑战页连 turnstile iframe 都不给，浏览器也过不去。
唯一正确动作：**停手**，起守护脚本按 3–5 分钟轮询 CTRL，解封后自动续链，并把结果写日志。
继续打只会延长封禁窗口。

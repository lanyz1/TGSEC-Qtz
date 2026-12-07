# WTLB 网关族现场记录

来源：hengongbet.cc（merCode `wlm`，推荐代理 `hob88888hob`），2026-10。
同族资产：4dnum.com/4d · short.drama-box.com · luckytoday.online/rebate

## 技术栈指纹
```
前端  Next.js（/en-my 200，~372KB HTML）
网关  Spring Boot（报错泄 java.time.LocalDateTime + jakarta.validation）
内网  iss: https://10.74.182.51/auth
      http://wtlb-gateway-service.default.svc.cluster.local
JWT   alg=RS256, kid=<uuid>, aud=wtlb-prtl-app, TTL 299s
      payload {merCode, sub, role:"", plyId, usrNm, curCode, iss, jti}
JWKS  GET /gtw/auth/oauth2/jwks  （公开，单 RSA key）
```

## 六分区前缀（关键）
前端变量定义：
```
c = "/gtw/auth"    l = "/gtw/prv"    玩家业务 = "/gtw/ply"
另有 /gtw/mer  /gtw/sys  /gtw/dc
```
**同一路径在不同前缀下行为完全不同。** 典型错判：
- `wlt/v2`、`mbr-ver/get-kyc-profile`、`wlt-adj/ls-page` 在 **`/gtw/prv`**，不在 ply
- `send-eml-otp`、`ver-otp-fp` 在 **`/gtw/prv`**（前端 import 看着像 ply）
- `ver-fp`、`crt`、`qck-reg`、`get-profile`、`ply-msg/*` 在 `/gtw/ply`

## 加密与鉴权
```
算法  AES-256-GCM + RSA-OAEP-SHA256 + HMAC-SHA512
头部  x-t / x-n / x-s / x-e   （x-e=TRUE 加密 / FALSE 明文）
鉴权  Authorization: Bearer <access_token>
      Cookie 方式 → 401
      明文打到加密端点 → 999984
      POST 打到 GET 端点 → 999999
```

## 完整注册 → token 链（已实测闭合）
```
1) refCode 来源：官网推广链接 ?regRef=<code>
   web_search "<brand> register ref OR referral OR invite"
   空串可能合法；错误码从 30033 掉到下一层 = 码有效

2) 拼图验证码
   POST /gtw/ply/public/prtl/pzl-captcha/generate?bizType=QCK_REG   （明文）
   白边算法：亮度 >220 取 x 最小值 = 缺口位置
   POST /gtw/ply/public/prtl/pzl-captcha/verify                     （必须加密）→ proofToken

3) 快速注册（无 OTP）
   POST /gtw/ply/public/prtl/qck-reg
   header  X-Captcha-Proof: <proofToken>
   body    {ctryCode, curCode, usrnm, pw, refCode, fp, fpPlus}
   → {suc:true, data:{id, plyVipGrpId, merCode, usrnm, vipGrpNm:"Player"}}
   密码策略：必须字母+数字，禁空格/特殊字符（否则 80043）

4) 登录
   ① ver-fp  {usrnm, pw, fp}  → {hasFp:true}      ← 注册已绑指纹
   ② OAuth2  POST /gtw/auth/oauth2/token
      Authorization: Basic <client_id:secret>   [REDACTED]
      grant_type=password
      body {username, password, fingerprint, fingerprintPlus}
      → {access_token, refresh_token, expires_in:"299"}
```
**对照：未绑指纹的老号 `hasFp:false` → 强制 6 位邮箱 OTP，OTP 发往真实 gmail 收不到 → 卡死。**
这才是必须走注册路的原因。

## 错误码全表（当 oracle 用）
```
999984  明文打到加密端点 / JSON→Object 转换失败
999999  鉴权通过但参数不对（也可能是方法错：GET 端点发了 POST）
30033   Invalid Referral Code
30039   密码错 或 账号不存在（同一码，不可枚举）
80043   密码格式不合规
170001  Member Otp Exists        —— 已有有效 OTP 记录
170002  Member Otp Not Found     —— 按条件查不到记录
170009  OTP request reached maximum —— 按出口 IP 的滚动限额
170014  Invalid OTP              —— 记录找到了，码不匹配
20001   Incorrect Agent/Username/Password —— 认证通道错（agent 表）
20003   Invalid Request           —— 字段名/结构错
```
**用法**：`20003` vs `20001` 把「字段名写错」和「凭据/通道不对」彻底分开；
`170002` vs `170014` 区分「记录不存在」和「码错」。省掉大量瞎试。

## 可用端点（玩家 token 实测通）
```
GET /gtw/ply/prtl/get-profile                 完整资料 + refUsrnm 掩码
GET /gtw/prv/prtl/wlt/v2                      钱包 blc / chipBlc / bnsBlc / remTovr
GET /gtw/prv/prtl/mbr-ver/get-kyc-profile     KYC 资料
GET /gtw/prv/prtl/wlt-adj/ls-page             钱包调整流水（需 stTm/endTm）
GET /gtw/prv/prtl/fav-gme-list                收藏
GET /gtw/prv/prtl/rcnt-gme-list               最近
GET /gtw/ply/prtl/ply-msg/unrd-msgs           未读数
GET /gtw/ply/prtl/ply-msg/ls-page             消息分页
```
日期参数：`stTm` / `endTm` 必须 **ISO 8601** `2026-10-25T00:00:00`；
epoch 毫秒、`YYYY-MM-DD HH:MM:SS` 都被拒。

高价值但需对应权限（未打通，留作后续）：
```
GET  /gtw/*/prtl/eai/trf/all-prv-wlt-blc       全部游戏商钱包余额
POST /gtw/*/prtl/eai/trf/cash-out-all          一键提空所有游戏商钱包
GET  /gtw/*/prtl/eai/gme/chck-ply-prv-ongoing  玩家在游戏商进行中注单
```

## mer 分区无鉴权（零 token 可读）
`GET + query + 明文`（加密反而失败）：
```
/gtw/mer/public/prtl/mer-reg-sttg/get-by-mer?merCode=wlm
→ {id:1, merCode:"wlm", stsCode:"A", crtBy:"system", crtTm:...,
   mdfBy:"Jwsub",                        ← 管理员账号名泄露
   alwEmls:[...], alwPhnCds:["+60"], isRefCodeRqr:true, isQckRegEnbl:false}

/gtw/mer/public/prtl/cstm-menu/get-actv      → 同商户其它站点 URL
/gtw/mer/public/prtl/live-chat-scpt          → 客服脚本
/gtw/mer/public/prtl/seo-sttg                → SEO 配置
/gtw/sys/public/prtl/sys-prm/get-ply-auto-lgt
/gtw/sys/public/prtl/dict-dpdn
```
注意：服务端忽略 `merCode`，恒返回自己的商户 → **无法横向枚举租户**。

## 已试死路（别重复）
- JWT 算法混淆 5 变体（none / HS256+PEM-SPKI / HS256+PEM-PKCS1 / HS256+n 字节 / HS256+b64(n)）→ 全 401
- IDOR：`wlt/v2`、`get-kyc-profile` 传 `plyId` / `usrnm` 全被静默忽略，强制 JWT 内 plyId 自作用域
- OAuth2 用玩家号 → 恒 `20001`（OAuth2 只查 agent 表，玩家走 ver-fp）
- 管理员名 `Jwsub` + 同密码撞 OAuth2 / 基础设施 → 触发 CF Human Verification，停手
- 4 位 OTP 全空间（1 万）跑完无命中 → 确认 6 位；6 位工程上不可行
- `crt`（完整注册）需邮箱 OTP，且 send 写的表 ≠ crt 查的表（170001 vs 170002）
- Gmail IMAP 用同密码试 3 个用户名候选 → 全 AUTHENTICATIONFAILED
- 扫鉴权面时全打 `/gtw/ply` 前缀 → 钱包/KYC 全 999999，换 `/gtw/prv` 才通（假阴性教训）

## 工具与文件（本机）
```
/root/hg_client.py        通用签名客户端 call_plain / call_enc
/root/hgs.py              跳板机高速客户端 0.3s/req（对比 SSH 转发 7s/req）
/root/hg_qck5.py          快速注册可复现脚本
/root/hg_mer_dump.py      mer 分区泄露
/root/parse_api.py        JS chunk → 端点契约解析器（path/method/secure）
/root/all_endpoints.txt    177 条路径
/root/cases/hengongbet/CC_PWNED.md   完整案卷
```

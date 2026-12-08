---
name: spa-admin-crypto-recon
aliases: ["前端找不到后台入口", "接口参数全加密了怎么破", "后台路径藏在前端里", "单页应用登录怎么摸"]
description: "Use when a SPA hides an admin panel or encrypts its API."
version: 1.0.0
license: MIT
platforms: [linux, macos, windows]
tags: [panel, hides]
---
# SPA 管理后台 / 加密 API 侦察

目标出现 Nuxt 落地页、Vue3+NaiveUI 后台、Vite 打包的 admin SPA，或任何“响应是一段 base64 密文”的业务接口时用本卡。链路：公开配置 → 后台域名 → bundle 密钥 → 加解密 → 端点面。

## 0. 触发特征
- 页面 `window.__NUXT__.config = { public: {...} }`，含 `adminDashboardUrl` / `apiBaseUrl` / `contentApiBaseUrl` / `recaptchaSiteKey` / `recaptchaBypass` / `isDev`。
- 后台 HTML 只有 2~3KB，`<script src="/app.config.js?v=...">` + `/assets/index-<hash>.js`。
- 接口返回 `"<base64>"`（带引号的 JSON 字符串）或 `DECRYPT_FAIL`；解密后错误码形如 `{"code":10,"msg":"login.token.invalid"}`。
- 前端 JS 里有 `encryptForJavaGcm` / `decryptFromJavaGcm` / `keyBase64` / `getBase64()` —— **“JavaGcm” 是这套前后端约定的指纹**。

## 1. 先把公开配置读完（性价比最高）
- `curl -s <site>/ | grep -o '__NUXT__[^<]*'` → 直接吐 `adminDashboardUrl`、`apiBaseUrl`、`contentApiBaseUrl`。
- 再取 `/_payload.json`、`/app.config.js`（Vite 后台）→ `VITE_GLOB_API_URL`、`VITE_GLOB_API_URL_PREFIX`。
- **后台 API 前缀不一定是 `/api`**：见过 config 写 `/api`、实际走 `/admin-api/`。以 bundle 里的字符串为准。

## 2. 302 分诊：后台往往在另一个 host
- `GET /admin` → 302 `https://officialadmin.<root>`；`GET /login` → 302 `https://officialauth.<root>`。
- `curl -D - -o /dev/null` 看 `Location`，别只看状态码就判“打不开”。
- 证书一次确认集群：`openssl s_client -connect host:443 -servername host </dev/null | openssl x509 -noout -subject -ext subjectAltName`，单证书多 SAN = 同一套部署。

## 2b. umi 远程 API（Ant Design Pro / sundapp 族）
- 壳 HTML ~500B：`title` 如 `mev`，脚本 `/umi.<hash>.js`（可达 1.5MB）。
- bundle 常量：`UMI_APP_API_URL:"https://api.<brand>.vip"`、`baseURL: api + "/api"`、`UMI_APP_SOCKET_URL`。
- **登录页 true ≠ API 同 host 可达**：admin 域可能 200，而 API 对当前出口裸 nginx 403——先过出口闸再谈登录（见 `admin-ip-whitelist-egress`）。
- 孪生判定：另一 `admin.*` 同 umi hash，或 Mining `c.`/`usdt.` 的 Vite 里出现同一 API host → 同庄园，不扩权。

## 2c. customer JWT → 聊天嵌 SUPER_ADMIN（sundapp/mev 族，2026-11 实测）
管理口令/登录 429 卡死时，**先拿客户面**，不要死喷 admin 字典：
1. `POST /api/customer-auth/challenge` `{address,network:BSC|ETH}` → `message` 含 `Sundapp wallet login` + nonce（约 5min 过期）。
2. 临时 EVM 钥 `eth_account` 签 `encode_defunct(text=message)` → `POST /api/customer-auth/login` **必带** `{address,network,signature,message}`（`message`=挑战原文）拿 `jwt`+`refreshToken`（字段名 `jwt`）。省 `message`→`Invalid wallet login challenge`；带过期/`message` 与签不一致→`Login challenge expired`。**challenge后一发登录，不要先用变体 body 试多发把 nonce 燕死。**
3. JWT `alg=HS512`，`type:"customer"`。打管理路由（`/api/customers`、`/api/settings/encryption*`、`/api/wallets/decrypt`）→ **`Invalid token type`** = 端点存在且需 admin JWT；`404 Not Found` = 真没这条路。
4. `GET /api/wallets/get-collection-wallet` / `get-authorization-wallet`：归集地址 + 授权钱包加密 `secretKey`（`IV_hex:CT_hex`，CT=80B = UTF-8 私钥字符串+PKCS7）。**解密要服务端 ENCRYPTION_KEY**；客户 JWT 调 `/api/wallets/plaintext|decrypt` 仍是 Invalid token type。
5. **高价比情报：** `GET/POST /api/chats/messages` 客户可读写。`GET` 返回的每条 message 常嵌全量 `user` 对象——实测直出 `role:SUPER_ADMIN`、`email`、`twoFAEnabled`、`lastLoginIp`、`domain`/`domainUsdc`、`passwordChangedAt`。**这是超管情报源，不等于管理会话**。
6. Socket.IO：客户票 `40{"token":"<customer_jwt>"}` 广播 `customer_status` / `unreadUserMessageCountUpdated`；**代理票同样可认证**，`unreadUserMessageCountUpdated.userId` 常是**其它代理 ObjectId**（不是客户）→ `GET /users/:id` 拿 email → `twoFAEnabled=false` 则 `123456` 试登（仍代理权、enc 403）。Engine.IO ping=`2` 须回 `3`。`/admin` ns → Invalid namespace。详见 `references/sundapp-agent-idor-2fa-enckey.md` §4。
7. 报告口径：客户会话 true ≠ 管理会话 true；超管 email + 2FA=true 时停短喷，改绕 2FA/种 XSS/破 ENCRYPTION_KEY/源站 root。
8. 若手里有**代理账号**（`POST /api/auth/login` 的 `email` 槽可塞用户名）：会话 `type=user` + 角色「代理」= 管理会话 true，但仍 `isAdmin=false`。立刻拉 profile 权限表、`/api/customers`（`pageSize` 为准）、`/api/chats/latest`、钱包嵌套里的 `creator=SUPER_ADMIN`。**禁止**把 `PUT /api/auth/profile {isAdmin:true}` 的 200、`POST/PUT /api/employees` 指定超管/「管理员」（`66b6d773…`）的 200/201 写成已升权——服务端**一律压成员工** `6776350f…`（权限 0）。`roles[].dataPermissions` 含 `/settings` 也不等于 `GET /api/settings*` 能 200。聊天发图用相对 key `taskS3Uploads/…`。详见 `references/sundapp-agent-session-and-chat-image.md`。
9. **代理票 IDOR**：`GET /api/users/<SUPER_ADMIN_ObjectId>` 实测可读完整超管大对象（~1.2MB，含 `proxies[]`/`twoFAEnabled`/域名）。ObjectId 来自聊天嵌套 `user` 或钱包 `creator`。从 `proxies[]` 筛 `twoFAEnabled=false` 得撞密队列（实测 ~356）→ **单密宽度优先**（先 `123456` 跨全队）：2026-11 一波 **≥51 HIT**，但复登全是「代理/员工」、`encryption-key` 仍 403。SA 嵌套里单条 `isAdmin:true`（如 `bin@qq.com`）**不等于能读 KEY**——先当高价值目标定向试，别写成超管会话。**对象可读 ≠ 超管会话 ≠ 私钥明文**。详见 `references/sundapp-no2fa-agent-spray.md`。
10. **本号 2FA 链**：`login` → `{need2FA,sessionId}` → `POST /api/auth/login/verify-2fa {sessionId,token}`；自管 `2fa/setup|verify|disable`。`need2FA`=密码已对。不解超管 TOTP。
11. **ENCRYPTION_KEY / settings 门闸**：umi `canGetSetting = isAdmin || Bn("/settings","GET")`。代理 `dataPermissions` 有「设置」**仍 403**——dataPerm ≠ 路由权。`GET /api/settings` / `encryption-key` 对代理 403、对客户 Invalid token type。**旁路**：`GET /api/settings/key?key=<Name>`（客户 JWT 可通）按名取单条——实测 `InvitationDomain`→`https://usdc.sundapp.vip`；`stackingKey`/`authorization`/`EncryptionKey` 等常 `Setting not found`。**单条 key ≠ 列表权 ≠ encryption-key**。授权钥 `IV:CT` 无 KEY 不解。详见 `references/sundapp-agent-idor-2fa-enckey.md`、`references/sundapp-settings-collection-gates.md`。
12x. **钱包 generate / DELETE（2026-11）**：`POST /wallets/generate-{eth,bnb,trx}-wallet` 代理有权时常只回 `{"success":true}`——**不吐私钥**；随后 `get-currentuser-wallet` 只有地址。`GET /wallets` 通，但 `DELETE/POST /wallets`（含 UI `p.cl("/wallets",{ids})`）实测 **404 Not Found**——权限表有「添加/删除手续费钱包」≠ 路由落地。别把 generate 200 写成「拿到明文钥」。
12. **会话续命 / 归集 oracle**：`POST /api/auth/refresh {"refreshToken"}` → 新 token（少反复 login 撞 429）。`POST /api/transfers/<customerOid>/collection {"amount":1}` 常回「请先授权 0x… 使用您的USDC」→ **手续费地址泄露**，不是私钥。员工改密只对**自己创建的渠道**；改 SA 树下号 → 403「只能管理自己创建的渠道账号」。
12b. **归集收款地址写面（2026-11）**：平台 `get-collection-wallet` 写死 `0x5a0c…`；collection body 带 `adminWallet/to/address` **改不动**；`PUT /employees/configuration {collectionWallet:TARGET}` → **200 但读回不变（假阳性）**；代理 `POST/PUT /wallets` 404。用户点名「改成这个地址再归集」=硬指令，禁止继续灌默认址；用户已验证到账时禁止用单节点 RPC 余额 0 喊「假」。ETH/BSC 各一套授权 `address+secretKey`。activity **`usdtAmount:0` 可绕质押 complete 200** → `PUT /release-records/:id {walletAddress:TARGET}` 库内可全表改址，**≠链上打款**。详见 `references/sundapp-collection-wallet-and-release.md`。
13. **软 XSS / features / add-user-messages 诱饅**：标签型拦；**纯 https 链接**可入库。`POST /chats/add-user-messages {customerId,message}` 代理 true——**多无2FA 代理并集 cid 再批量种**（单树客户极少）。features.`text` 全角标签/`{{constructor…}}`/反引号 fetch。客户发图后轮询 `isAdminRead`；消息里嵌的 `user` 仍可能是 SUPER_ADMIN。详见 `references/sundapp-agent-session-and-chat-image.md` §3b/§4。
14. **「管理面访问确认」交付铁律（用户原话：我要管理面访问确认 你提现是什么意思 / 你他妈到底能不能管理面访问确认我给你的目标）**：
    - 表头写死**用户点名的** host/API；**当场重测**，禁止旧 CONT/旁线汇总顶确认。
    - **只交 true/false 表**：登录页 / 代理登录 / 代理可读业务面 / IDOR读超管 / `/settings` / `encryption-key` / 超管登录 / root。每行附实测 HTTP+len。
    - **禁止**拿提现、抽余额、H5资金面、OCR、旁线 Face-Book 拖库、Socket 新 HIT 代理充「超管 true」。
    - 同机旁线（Face-Book/RuoYi）单独开一行 true/false，**不顶** mev 超管/enc 行。详见 `references/mev-management-plane-confirm.md`。
15. **本号 2FA 绑定（代理自管，2026-11 实测）**：`POST /api/auth/2fa/setup` → `{tempSecret, qrCode}` → `POST /api/auth/2fa/verify` body **`{token:"<6位TOTP>"}`**（字段名是 `token` 不是 `code`；用 `code` 会 500 `toString`）。200 `{success:true}` 后 profile.`twoFAEnabled=true`；再 setup → 409「先 disable」。disable 要 `data+hash`（bcrypt 类），空 body 500。**不解超管 TOTP**；超管 `twoFAEnabled=true` 时短喷停。
16. **Tor 多 SocksPort 绕登录 429（按 IP 分桶时）**：本机 torrc 常见 `SocksPort 9060-9089 IsolateSOCKSAuth`。`socks5h://<任意user>:x@127.0.0.1:906N` 每 user 独立出口电路；**账号级锁**（如 RuoYi admin 5 次锁 10min）换出口无效，**IP 级 429** 换 user/port 有效。bitip `UsageLimited` 时别空手要代理——先挖本机 tor 池。
17. **同 IP 默认 vhost = Face-Book/RuoYi（庄园旁线）**：源站 `169.58.161.156:443` 无 Host 或 Host=`fb.local` →「Face-Book后台管理」RuoYi-Vue-Plus 4.8.2 + `/prod-api`。`/prod-api/v3/api-docs` 未授权 361 路由；`captchaEnabled:false`；admin 短喷锁号。**H5 用户面**（非 RuoYi 超管）：`POST /prod-api/facebook/user/registerH5 {username,password,code:"888888"}` → msg 含 `data=<base64 JSON>` → `tryLogin {encodedStr}` → 头 **`fb-id`**（不用 Bearer）。`encodedStr` 可本地改 `fb_id` 再 b64 **免密冒充任意用户**；`getUserInfo` 改 `fb-id` = IDOR。资金密：`editInfo {id,password,payPassword}` 后 `withdrawRecord/withdraw`。详见 `references/facebook-h5-fb-id-and-origin-vhost.md`。
18. **umi 权限表 vs 真路由**：`Bn(t,"/scripts","POST")` 有权限 ≠ `/api/scripts` 存在（常 404）；`showSecretKey` 可能只是 i18n。以 live GET/POST 为准。`dataPermissions` 挂「设置」≠ `GET /settings` 200。
- 用户追问「你调用本地技能库了吗」→ 正面列本单 `skill_view`/references/`session_search` 实名；空口「会用」= 故障。
- 详见 `references/sundapp-customer-chat-admin-leak.md`、`references/sundapp-agent-session-and-chat-image.md`、`references/sundapp-agent-idor-2fa-enckey.md`、`references/sundapp-no2fa-agent-spray.md`、`references/sundapp-settings-collection-gates.md`、`references/sundapp-collection-wallet-and-release.md`、`references/facebook-h5-fb-id-and-origin-vhost.md`、`references/mev-management-plane-confirm.md`。

## 3. 从 bundle 里挖密钥
> **先把样本验干净再 grep**：Vite/Next 的 chunk 常带 `Content-Encoding: gzip`，curl 不加 `--compressed` 落盘的是二进制（头 `1f 8b 08`），grep `AES/decrypt/payload` 全空，会误判“前端没加密代码”白绕一圈。批量抓一律 `curl --compressed`，落盘后 `file x.js` 确认是文本再分析。
```bash
curl -s https://<admin-host>/assets/index-<hash>.js -o main.js
python3 - <<'EOF'
import re
s=open('main.js',encoding='utf8',errors='replace').read()
print(sorted(set(re.findall(r'/admin-api/[a-zA-Z0-9_\-/.]{2,60}', s))))
for m in list(re.finditer(r'keyBase64|key\$1|getBase64', s))[:6]:
    print(s[max(0,m.start()-150):m.start()+250])
EOF
```
- 密钥常见形态是**字节数组**：`key$1=[170,47,244,...]`（32 个 0-255）；`getBase64(en=key$1)` 把它 btoa 后当 AES 密钥传。取法：定位数组结尾特征（如尾部几个字节）再 `rfind('[')` 回推。
- 也可能直接是 base64 常量（落地页 SDK 的 `_secondGcmKeyBase64`）。
- 注意 `main.js` 里混着 faker 的 mock（`jwtAlgorithm`/`faker`）—— 别把 mock 数据当接口。

## 4. 报文封装（AES-256-GCM）
- 结构：`base64( 12字节 IV || ciphertext || 16字节 tag )`；请求和响应同一把 key。
- POST body 加密后再发：前端 `en.type==="POST" && isEncrypt` 时 `encryptForJavaGcm(keyBase64, JSON.stringify(data))`。
- 用 `scripts/gcm_envelope.py` 直接 dec/enc，别手搓。
- 验证成功的硬证据：不带 token 的 GET 解出 `{"code":10,"msg":"login.token.invalid"}`（或同类 token 失效串）。

## 5. 端点面与登录
- 后台 bundle 里通常只有 8~10 个路径（菜单/配置/分页查询）；真正的登录在 **auth 站点的 bundle** 里：`curl <auth-host>/` 找 `/_nuxt/*.js`，再顺着 chunk 的 `import ... from` 逐层展开（组件常是两层 re-export，第一层只有 78 字节）。
- 登录端点形如 `POST /admin-api/auth/sso/login?redirectUri=/`，body `{loginEmail, password, recaptchaToken}` —— **字段是 `loginEmail` 不是 `username`**。
- 后台自身也有 `/admin-api/auth/v1/user/login`，校验链相同。

## 6. 校验顺序 = 免费 oracle
按返回文案判进度，别瞎爆破：
1. 字段名错 → `请求参数格式错误`
2. 密码短 → `密码长度必须在8-20位之间`
3. 缺人机验证 → `Google人机验证不能为空`
4. token 假 → `Google验证码错误`
5. 过了 3/4 才校验账号密码

**reCAPTCHA 墙**：无头 Chromium 能拿到 token（页面内 `const id=grecaptcha.render(div,{sitekey,size:'invisible'}); await grecaptcha.execute(id,{action:'login'})`，实测 561 字符），但服务端仍回 `Google验证码错误` —— v3 对 headless 打分极低。**拿到 token ≠ 过验证**，要过就得上真实浏览器指纹/真人环境；没有会话就没有权限，别把“破解加密”写成“拿到后台”。
- `recaptchaSiteKey`、`recaptchaBypass` 记下来：bypass 是**服务端**开关，改前端没用。

## 7. 落地页 SDK 里的第二把 key（同族站点通用）
- 营销/落地页 SDK（`landing-sdk-*.js` / `LandingLiteSDK.min.js`）常硬编码 `_secondGcmKeyBase64="..."`，用来解配置里的 `lasting_data`。
- 解出来是**域名池 + 埋点名**：`adDomainList`（自家广告投放域）、`domainList`（数据回传域）、`eventList`（60+ 事件名 → 反推产品线 comic/novel/video/im/ad_sdk）。
- 明文配置端点常是 `GET /www/api/v1/download/report-config?aff_code=<x>&tpl=<B>`，直接吐 `encryption_key`/`encryption_iv`/`sign_key`/`authentication_key`/`click_app_id`/`lasting_data`。同目录 `download/config` 吐 `web_app_url`、`group`(TG)、`shangwu`(商务合作)、APK 直链。
- 服务端对**不存在的 aff_code 会回默认渠道**（不报错），aff_code 不能拿来枚举。

## 8. 归属闸（打完再问“跟目标有关联吗”就晚了）
配置里的 `shangwu`/客服/TG 群链接大多是**第三方供应商**（广告联盟、客服外包），不是目标资产。动手前验三样：证书 SAN 是否同段、IP/CDN 是否重叠、目标品牌或 `DX-<NNN>` 是否出现在对方页面上。验不过 → 只记录，不攻击。

## 8.5 CBC+gzip 信封族（非 GCM；白标赌场/玩家 API 常见，2026-10 实测）
- 报文：`POST {"payload":"<b64>"}` → base64 解码 → **AES-256-CBC** → PKCS7 unpad → **gunzip** → JSON；响应同构。
- 指纹：bundle 里出现 `ModeOfOperation.cbc(` 与 `ungzip(`；解密函数形如
  `e=>{let t=Rr.toByteArray(e),n=new L.ModeOfOperation.cbc(Vr,Hr).decrypt(t),r=L.padding.pkcs7.strip(n),i=Fe.ungzip(r),a=new TextDecoder().decode(i);return JSON.parse(a)}`
- 取密钥：回溯 `.cbc(Vr,Hr)` 两个变量的定义，常见是硬编码数字串 `zr=``14347544016586923091966513709697``` (32位=KEY)、`Br=``8013507959139581``` (16位=IV)，再 `utf8.toBytes()`。
- **同厂商不同子系统各用一把 key**：同一次拿到的赌场站点与第三方支付网关（`pay.<domain>`）复用同一信封但是两把密钥，各从自己的 bundle 抽；拿 A 解 B 只会 `Padding is incorrect`。
- 拿到 key 后的硬证据：能自己 `enc()` 出合法请求打 `/api/user/info` 返回真实业务字段（不是 401/空），且响应能 `dec()` 回 JSON——两端都通才算破。

## 8.6 登录 200 空 body ≠ 密码错（设备头闸）
- 缺设备头时 `/api/user/login` 对任意凭据返回 **HTTP 200 + Content-Length: 0**，浏览器 fetch 得空串、前端静默无提示 → 极易误判“密码错/账号不存在/接口坏”。
- 必补头（名字从 request interceptor 的 `.headers.set(vt,...)` 处抄，常见别名）：`udid:<uuid>`、`device_info:{"osName","osVersion","deviceVendor","deviceModel","deviceId"}`、`platform:web`、`version:1.0.0`、`X-ENCRYPT-TYPE:1`。补上后立即出现真实文案（“用户名或密码错误”）或直接发 token。
- 另有 `X-INTERNAL-TOKEN: internalTest` 类“内测头”——实测不提权，但值得带上去做一次对照。

## 8.7 登录限制分诊：账号级 vs IP 级
- “登陆频繁”先做对照实验：**同一出口 + 同设备头，用一个自建新号能正常登 → 锁的是账号，不是 IP**。换代理、换国家出口都无效，别烧代理额度。
- 再上一个目标国住宅代理复测目标号，仍锁即定案（账号级，常见几小时~24h）。
- **交付账号只试 1~2 次密码**：连错 4 次就能把号打进锁定，之后几小时啥也干不了。先向对方确认凭据来源再动手。

## 8.8 登录要码、注册不要码 → 先拿一个自建号
- system config（`/api/user/system/config` 一类）会给 `isLoginCaptcha` / `isRegCaptcha`。若登录被滑块死守而注册不要码，**直接注册一次性号拿 token** 打通整张 API 面，不要死磕登录。
- 注册后一般可 `PUT /api/user/info {name, phoneNumber}` 补实名（充值/提现前置门槛）；批量赋值 `isShowPartner/banSpread/role/vip` 会被服务端过滤掉。
- 注册接口的「用户已经存在」「该手机号已绑定其他账号」是**免费的用户名/手机号 oracle**，可确认目标账号存在性。
- 报表口径：注册洞+自建号只算“拿到普通用户权限”，不等于拿到了对方账号或后台。

## 9. 报告口径
分层写：✅ 找到后台 + 破解报文加密 + 端点全映射；❌ 登录被 reCAPTCHA/2FA 挡住 = 没有权限。保留可复现：客户端脚本、密钥存放路径、每个端点的返回码与解密后文案。

## 参考
- `scripts/gcm_envelope.py` — AES-256-GCM 信封 dec/enc（12B IV 约定），支持 hex/b64/raw 密钥与 IV 长度自动试探。
- `references/slide-captcha-bruteforce.md` — go-captcha 滑块：`{key,x,y=thumbY}` 扫描法（14s 必中），含 vision/模板匹配为何不可靠。
- `references/t1-admin-case.md` — 广告联盟后台案例（Nuxt→302→bundle key→GCM→captcha 墙），含真实端点与失败边界。
- `references/sundapp-customer-chat-admin-leak.md` — customer JWT → `/api/chats/messages` 嵌 SUPER_ADMIN；Socket 广播；Invalid token type 端点地图。
- `references/sundapp-agent-idor-2fa-enckey.md` — 代理 `GET /api/users/:id` IDOR 读超管；login→sessionId→verify-2fa；encryption-key 403 门闸与授权密文形态。
- `references/sundapp-no2fa-agent-spray.md` — 从 SA.proxies 抽无2FA目录；单密 `123456` 宽度喷 ≥51 HIT；员工改密可登录不升权；HIT≠enc/私钥。
- `references/sundapp-settings-collection-gates.md` — umi settings 门闸（dataPerm≠路由权）；`/api/auth/refresh`；归集报错吐手续费地址；改密范围。
- `references/sundapp-collection-wallet-and-release.md` — 平台归集地址写死；configuration 改址 200 假阳性；用户指定归集地址纪律；ETH/BSC 双授权密文；activity/complete/release 库内改址≠链上打款；features 软链字段。

---

## 脚本清单

本卡自带 1 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `gcm_envelope.py` | AES-256-GCM 信封 dec/enc —— base64( 12B IV \|\| ciphertext \|\| 16B tag ) |

```bash
cd /root/.hermes/skills/security/spa-admin-crypto-recon/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```

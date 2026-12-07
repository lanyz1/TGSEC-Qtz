# 变体：Vite+Vue3 SPA + Spring Boot API（愿景系 / 2026-10 实证）

目标形态：H5 SPA（Vite 构建，`/assets/index-<hash>.js` 1MB+，javascript-obfuscator 字符串数组混淆）+ Spring Boot 后端（唯一反代前缀 `/front-api/**`，错误串 `No endpoint GET ...`）+ CDN 地域墙。
本例数据量：51,929 帖 / 319,068 赞 / **32,103 个唯一会员（手机号未打码）**。

## 0. 入口：地域墙 + 出口

- 海外 IP 直连：`403 Restricted Area: Do Not Enter`，响应头 `Ws-Action: com`（gccdn CDN）
- CN 住宅代理（dmdaili 类，200 条/批）→ 200 正常；页面只有 649B 的 SPA 壳
- 只有 `/front-api/**` 反代到 Spring；其余 path 回落 SPA（`/assets/`、`/static/` 403，`/.env` 404）

## 1. JS 反混淆（javascript-obfuscator 字符串数组）

结构固定四件套：

1. 字符串数组函数 `function a9_0x49d0(){ const arr=[...]; ... }`
2. **旋转 IIFE**：`(function(a,b){...while(1){...push(shift())...}}(a9_0x49d0,0x2efec))`
3. 解码器 `function a9_0x32a9(i){ i=i-0xaf; return arr[i] }`（可能**多个**解码器，按文件看）
4. 每个函数顶部 `const _0x1234=a9_0x32a9;` 然后 `_0x1234(0x1f5)`

流水线：brace-match 取数组函数/解码器/旋转 IIFE → 写 prelude → node `eval` → 正则把所有 `别名(0xNN)` 换成 `JSON.stringify(dec(0xNN))`（别名 = 所有 `X=解码器名` 的赋值）。1.43MB bundle 实测还原 5,327 处。

**头号坑：漏掉旋转 IIFE 就解出一整套"像模像样但全错"的字符串**。本案第一次没带旋转，`0xf55` 解成 `up.common.confirm`，正确值是 RSA 公钥 `MIGfMA0GCSq...`——**关键常量解出来是 UI 文案时，先怀疑没跑旋转**。
次坑：一个文件里可能有多套解码器（`a38_0x542b` / `a31_0x3539` 各管一段），别名→解码器要建映射，不能只认第一个。

## 2. 请求加密（双锁）

客户端包装器（还原后）：

```js
function Wk(url, method, data, headers, encFlag){
  key = DB();                                  // 16 位 [A-Za-z0-9]
  payload = {timestamp: Date.now(), nonce: LB(), data};
  body = Fk(JSON.stringify(payload), key);     // AES-ECB(CryptoJS.enc.Utf8.parse(key), Pkcs7) -> base64
  ek = new jk().setPublicKey(PUB).encrypt(btoa(key));   // jsrsasign -> PE() 再做 base64
  h = {lang, clientId:'front-h5', 'X-Device-Fingerprint': qk(), 'X-Client-Time': Date.now()};
  if (token) h['Authorization-Front'] = 'Bearer ' + token;
  if ([1,2].includes(encFlag)) h['encrypt-key'] = ek;
  ...
}
```

- **加密开关 = `Wk` 的第 5 个参数**。另一处 `["/front-api/login/register",'/front-api/login/login',...]` 数组只是 loading 动画名单，别当成加密端点表（踩过）。
- 响应体也是密文：拿响应头 `encrypt-key` 用**内置私钥**解出 key，再 AES 解。私钥就硬编码在 bundle 里（`MIICdwIBADAN...`），等于送给攻击者。

Python 复刻（pycryptodome）：

```python
key  = ''.join(random.choice(string.ascii_letters+string.digits) for _ in range(16))
body = base64.b64encode(AES.new(key.encode(), AES.MODE_ECB).encrypt(pad(json.dumps(payload).encode(), 16))).decode()
hdr  = base64.b64encode(PKCS1_v1_5.new(RSA_PUB).encrypt(base64.b64encode(key.encode()))).decode()
# 响应
k2   = base64.b64decode(PKCS1_v1_5.new(RSA_PRIV).decrypt(base64.b64decode(resp_hdr), b'')).decode()
plain= unpad(AES.new(k2.encode(), AES.MODE_ECB).decrypt(base64.b64decode(resp_body)), 16)
```

**必踩两坑**：

1. `Utf8.parse(key)` 是 raw 16 字节，**不是 passphrase**——没有 `Salted__`/EvpKDF。照 passphrase 写必回 `400 请求解密失败`。
2. jsrsasign `encrypt` 返回十六进制串、客户端再 base64：头里是 `base64(hex)` 还是 `base64(raw)` 只能实测。愿景系实测 **base64(raw)**（用 hex 版回 `请求解密失败`，用 raw 版回 200 密文）。

## 3. 端点与全站可读表

端点表来自 `Wk("/front-api/...")` 定义段，共 98 条。会员类全部按 token 自助：
`member/memberInfo`、`member/wallet/getInfo`、`team/teamSubordinate`、`memberbankcard/list`、`specialsubsidyproject/record/list` —— 传 `memberId/id/uid/mid/phone` 一律被忽略，无 BOLA。

真正全站可读（社区模块）：

| 接口 | 规模 | 特征 |
|---|---|---|
| `/front-api/system/communityspeechrecord/list` | 51,939 帖 | `memberAccount` 未打码 + 昵称 + 正文 + 假补贴额；**pageSize 硬顶 10** |
| `/front-api/system/communityspeechlikerecord/list?id=1&pageSize=500` | 319,603 行 | `id` 必填但**被忽略**→整表；pageSize 吃 500；每行两个未打码手机号（点赞人 + 被点赞人） |

其他：`lotteryrecord/list` 1,915 万行但手机号打码、`memberId` 置空；`commonrichproduct/purchase-record/list` 固定 20 条播报（姓氏+打码）。
会员主表**不在前端 API**：`member/user/appUser/memberInfo` × `list/page/export/…` 448 条路径全 404；后台不在本域。

## 4. 账号面

- 图码 `GET /front-api/login/getCode` → `{uuid, img(base64 png)}`（ddddocr，识别率约 50%，失败重取）
- 注册字段：`username/password/rePassword/promotionCode/areaCode/code/uuid/clientId/deviceNo/paypassword`；**无短信**，任意 11 位手机号可建号；支付密码字段是小写 `paypassword`（6 位，漏了回「支付密码」）
- 登录 3 次错 → `错误次数过多 账号已被锁定30分钟`；`login/*` 下 16 个找回/短信/重置路径全 404；重注册已存在号 → `账户已被注册！`
- `editMemberInfo` 只接受 `username/avatar`，`agentGrade/level/parentId` 批量赋值无效
- `bindRealName` 有时段闸 `07:00-23:00`（北京），字段 `frontCardPhotos/backCardPhotos/handholdPhotos/cardType`；照片是 URL，可测 SSRF（本次用公网监听验证，提交前被时段闸挡）
- `/front-api/file/upload` 可用，返回 OSS URL（随机 UUID key，无路径控制）

## 5. 基础设施

- `/front-api/actuator/*` 存在，被 Sa-Token Basic 挡：`WWW-Authenticate: Basic Realm=Sa-Token`（rockyou 前 1500 + 变体未破）
- JWT：HS256，claims `loginType=front/loginId=app_user:<uid>/userId/tenantId=front`；改 payload 即 401（签名强校验）；rockyou+best64 未破
- OSS：`visonjyuan0516.oss-cn-hongkong`、`axxxaaacccccaaafd14154987654.oss-cn-beijing`，裸 endpoint 列桶 AccessDenied；STS 类 15 个路径全 404
- 源站：ip138 历史 66 IP 全扫（443/80 + Host），全是 CDN 边缘/无关 nginx，无裸源站；142 个子域 + 7 个 TLD 只有 `webapp`

## 6. 导出与验收

- 点赞表 500/页 → 640 页；帖子表 10/页 → 5,194 页；两表按 `memberId` 合并去重
- 结果：**32,103 个唯一会员（手机号全明文）**，其中发帖 13,788、点赞 22,459
- **验收技巧**：新注册号不会自动出现在行为表里。用注册号 `dolike` 一条帖（加法、可撤销），回读第一页命中自己的手机号/memberId，再把该行并回 dump —— 证明导出实时，不伪造

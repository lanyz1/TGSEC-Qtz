---
name: encrypted-api-key-recovery
aliases: ["前端拿着密钥怎么找出来", "请求体全是密文怎么解", "密钥藏在客户端哪里", "抓到包解不开怎么办"]
description: "Use when API bodies are ciphertext and client holds key."
---

# Encrypted API Key Recovery(客户端加密 → 拿回密钥 → 直接驱动 API)

适用:后台/APP/落地页的接口请求体或响应体是密文,加密发生在客户端(JS bundle / .so / SDK),
而**密钥是硬编码或由免鉴权配置接口下发**的。目标是拿到 key 后用 Python 直接读写整条 API,不再靠页面。

## 何时用

- 响应形如 `{"data":"<base64>","errcode":0,"sign":"<32hex>","timestamp":...}`
- 登录接口回 `DECRYPT_FAIL` / `MAC check failed` / `unauthorized` 但 HTTP 200
- bundle 里有 `crypto.subtle`、`CryptoJS`、`encryptForJavaGcm`、`keyBase64`
- 想拿管理后台/APP 的完整数据面,但每个请求都被加密挡着

## 第一步:判型(决定后面所有事)

base64 解开看长度:

| 特征 | 结论 | 布局 |
|---|---|---|
| `len % 16 == 0`,且每块独立 | CBC/ECB | 前 **16** 字节 IV + 密文 |
| `len % 16 != 0`,`len >= 28` | 流式 / GCM | 前 **12** 字节 IV + 密文 + 末 **16** 字节 tag |
| 所有响应前 N 字节完全一致 | 固定 IV 或 ECB | 同 key 同 IV,非每请求派生 |

**把 GCM 的 12 当 16 是最高频错误**,症状永远是 `MAC check failed` —— 别急着怀疑 key。

## 第二步:找 key(命中率从高到低)

### 1. bundle 里明文硬编码(最常见)

grep 顺序:`decrypt` → `encrypt` → `subtle.importKey` → `AES-GCM` → `keyBase64` → `getBase64` → `_secondGcmKeyBase64` → `secretKey`

三种典型形态:

```js
_secondGcmKeyBase64 = "<44字符base64>"        // 直接是 32 字节 key
keyBase64 = getBase64()
function getBase64(en = key$1) { ... }
const key$1 = [170,47,244,184, ...]           // 32 个字节的数组字面量
```

数组被压缩断行时,用尾部特征片段定位再向前配平:

```python
end = s.find('222,193,219,12,51]'); start = s.rfind('[', max(0, end-600), end)
key = bytes(int(x) for x in re.findall(r'\d+', s[start:end+20])[:32])
```

报错文案是线索:"密钥必须是 64 位十六进制字符" ⇒ 64 hex;"Key must be 32 bytes" ⇒ 32 字节。

### 2. 免鉴权配置接口下发

落地页/投放 SDK 的 `report-config`、`config`、`mobileconfig` 类端点常直接吐:

```json
{"is_encryption":1,"encryption_key":"<16hex>","encryption_iv":"<16hex>",
 "sign_key":"<32hex>","authentication_key":"<32hex>","click_app_id":"DX-<n>",
 "click_transit_path":"https://.../api/eventTracking/batchReport.json","lasting_data":"<base64>"}
```

`lasting_data` 一般用 SDK 里那个硬编码 GCM key 解,解出来是投放域列表 / 事件表 —— 直接指出下一批目标。
**注意:`encryption_key`(16 hex)是回传 SDK 的 key,不是业务 API 的 key,别硬套。**

### 3. 客户端二进制兜底

JS 扒完没有 ⇒ 扫 .so / .dll / ELF:`scripts/aes_key_scan.c`(16MB 约 20 秒扫 1600 万候选)。
原理:CBC 与 GCM 下第二块都满足 `P2 = D(C2) XOR C1`(与 IV 无关),用每个 32 字节窗口当 AES-256 key 判可打印。

命中必带噪声(随机 16 字节全可打印概率 ~1e-7),**逐个看明文像不像 JSON**。

## 第三步:自证(必须有这一步)

拿一个**未授权端点**的响应去解。解出 `{"code":10,"msg":"login.token.invalid"}` 这种才算破了;
"看起来像密文"不算,拿到块大小也不算。

模板:`scripts/gcm_api_client.py`(改 KEY/BASE 即可,自带 padding 修复与 urlsafe 兼容)。

## 第四步:映射 API 面

Vue3/NaiveUI/Vite(Vben 家族)后台:

```
/admin        302 → admin.<域>            # 后台本体
/login        302 → auth.<域>             # 登录/注册常在独立域
/app.config.js          → VITE_GLOB_API_URL_PREFIX   # 真正的 API 前缀
/assets/index-*.js      → 全量路由 + /admin-api/... 端点
```

- bundle 里 `proxyPrefixes:["/admin-api/system/","/admin-api/payment/","/admin-api/report/"]` 直接暴露后端有几套服务
- **POST-only 的加密接口用 GET 打会漏明文中间件错误**(`{"code":400,"message":"业务接口只支持 POST","needLogin":true}`)⇒ 端点存在性 oracle,比目录爆破便宜
- 同类线索:`_payload.json`、`/_nuxt/<chunk>.js` 顺着 import 链能拆到登录组件源码

## 第五步:过认证闸

能加密/解密 ≠ 有会话。未授权时后台统一回 `login.token.invalid`。

**先摸校验顺序**,每层报错文案都是独立 oracle:

```
密码长度(8-20)  →  人机验证  →  账号存在性/密码正确性
```

- 长度不合规的报错能测出来 ⇒ 字段名/格式已对,只是没到下一层
- **CAPTCHA:能生成 token ≠ 能过。** 无头 Chromium 通过 CDP 可成功拿到 reCAPTCHA v3 token(实测 561 字符),
  但服务端仍回 "验证码错误"(分数 ~0.1 被判机器)。**在拿到一个解密成功的业务响应之前,不许对外说人机验证已破。**
- JWT/SSO 路线:先看 token 是前端签发还是服务端签发;`sso/login?redirectUri=` 的 `redirectUri` 单独测开放重定向
- **先读公开系统配置,挑没上锁的门。** 很多平台把门禁开关直接吐在免鉴权端点(如 `/api/user/system/config`):`isRegCaptcha` / `isLoginCaptcha` / `isSmsCaptcha` / `captchaType`。实测见过 `isLoginCaptcha=1` 而 `isRegCaptcha=0` —— 注册无验证码,直接注册一次性账号拿有效会话去映射整条 API 面,不必先啃登录滑块。`isSmsCaptcha=0` 也不代表短信登录不要码(实测 `login/phone` 仍回"请输入验证码")。
- **凭据失败必须做对照实验。** 拿自己刚注册的账号走**完全相同的**请求形状登录一次:自己的号成功 → 格式没问题,失败点是凭据本身(用户名/密码/租户),不要再回头改加密或头;自己的号也失败 → 是你的请求构造问题(gzip/头/租户参数)。没有这个对照,极易把"密码不对"误判成"加密没破",反之亦然。
- **限流是账号级还是 IP 级,用第二个账号判定。** 同 IP 下自己的号仍能登 → 目标账号被锁(报"登陆频繁"),换代理也没用,只能等冷却或换路径;两个号一起被拒 → IP 级,换出口。
- **多租户平台先确认租户一致再怀疑凭据。** 从 `window.__APP_ROUTE_CONTEXT__`(merchant/site)、`/api/user/domain/list`(全部镜像)和证书 SAN(IP 集群)确认账号该在哪个租户;镜像域名大概率同租户,但别拿 A 站账号断言 B 站密码错。

## 陷阱

- base64 缺 padding 是常态:`s + '=' * ((4 - len(s) % 4) % 4)`,并把 `-`→`+`、`_`→`/`
- 响应体可能是 **JSON 字符串**而不是对象 —— 先 `strip('"')` 再 base64
- 同一长度的密文在不同租户间可能是**同结构不同 key**,别拿 A 的 key 套 B
- 密文长度不是 16 的倍数时,块攻击(改块、重排)一律不成立
- 拿到 key 后先做**只读**枚举(list/get),写操作(create-order/upgrade)先确认副作用
- **先确认你 grep 的是解压后的 JS。** `curl -o x.js` 不加 `--compressed` 会把 `Content-Encoding: gzip` 的 chunk 原样落盘(首字节 `1f 8b 08`),于是 grep `AES|decrypt|payload|base64` 全部 0 命中,得出"客户端根本没有解密代码"的错误结论 —— 本类目标最高频翻车点。判据:`file *.js` 显示 `gzip compressed` → 全部重下:
  `for u in $(cat chunks.txt); do curl -s --compressed -A "<UA>" -o js/$(basename $u) "$BASE$u"; done`
- **解密后的明文可能还是 gzip。** 正确链是 `base64 → AES-CBC 解 → PKCS7 unpad → gzip 解 → JSON`;只做到 unpad 就 `json.loads` 会报 `Expecting value: line 1 column 1`,别误判成 key 错。bundle 里看到 `Fe.gzip/ungzip`、`pako`、`zlib` 就按这条链写。
- **HTTP 200 + 空 body = 缺自定义头,不是业务失败。** 同一登录接口,缺 `udid` / `device_info`(JSON 串)/ `platform` / `version` / `X-ENCRYPT-TYPE: 1` 时服务端回 `200 Content-Length: 0`;补上立刻变成正常的 `400 {"code":...}`。抓法:在 bundle 里找短变量赋的字符串常量 + 请求拦截器 —— `re.finditer(r'\b([a-zA-Z_$]{1,3})\s*=\s*`([A-Za-z0-9\-_]{3,30})`', d)` 得到 `vt='udid'` `bt='device_info'` `gt='platform'` `_t='version'` `yt='X-ENCRYPT-TYPE'`,再看 `t.headers.set(vt, u)` 里 u 的取值来源。
- **`X-INTERNAL-TOKEN: internalTest` 这类 internal 头别当后门** —— 实测带上仍然 401("jwt: token is empty")。当线索记着,不要写成突破。

## 反向:密钥在服务端(密文可见、key 不可见)—— 别把“解不开”写成“解开了”

上一节是“key 在客户端”。**另一类目标相反**:钱包/私钥类字段以 `iv:ct` 十六进制对存库,并原样回吐给**任意会话**(客户面也能读)，key 只在服务端进程环境变量里。

形态：`"secretKey":"<32hex>:<N*16 hex>"` = 16 字节 IV + AES-CBC 密文。

**第一步：由 ct 长度推明文形状**（能省掉后面所有瞎试）：

| ct 长度 | 推断 |
|---|---|
| 48 字节 | 32 字节明文 + 16 pad，可能是裸 32 字节 key |
| **80 字节** | 64 字节明文 + 16 pad ⇒ **极可能是 64 字符 hex 私钥（ASCII）** |
| `len % 16 != 0` | 不是 CBC，先别套 CBC |

**判成功的唯一标准：候选私钥推地址 == 钱包地址。**
```python
from eth_account import Account
Account.from_key(bytes.fromhex(cand)).address.lower() == wallet_addr.lower()
```
“解出来像十六进制”“padding 合法”都不算 —— 本类目标上极易把**解错的乱码**当成果落盘（实测案卷里就躺着一段 80 字节垃圾被写成 `HIT_AUTH_DECRYPTED`，后面差点被当明文引用）。**任何之前落盘的“已解密”产物，重新用地址推导验一次再用。**

**爆派生 key 的正确校验**（否则 1400 万次里会撞出一堆假阳性）：
```python
pt = AES.new(key, AES.MODE_CBC, iv).decrypt(ct)
pad = pt[-1]
ok = 1 <= pad <= 16 and pt[-pad:] == bytes([pad]) * pad
body = pt[:-pad]
ok = ok and len(body) == 64 and all(c in b'0123456789abcdefABCDEF' for c in body)
```
两条同时满足才算候选，再叠加地址推导做最终确认。纯 Python + pycryptodome 单核约 **2.4 万词/秒**（每词试 `md5(w)` 与 `md5(w).hexdigest()` 两种），rockyou 1400 万 ≈ 10 分钟，能前台跑完。

**边界纪律**：两种 md5 派生都跑完仍 0 命中 ⇒ key 不是常见词派生，而是服务端环境变量里的随机串。**停手，如实写“密文、地址、链上余额在手，key 不可达”**；不要把同一段密文换派生函数反复回炉，也不要把它写成“即将破开”。

**把“停手”提前到有据可依（2026-11 实测的完整穷举顺序，三步全空就判死）**：

1. **先扒本机案卷里的全部候选**：递归扫整个 `engagements/<target>/`（`.json/.txt/.md/.py/.js`，单文件过 2MB 跳过），正则抓 `\b[0-9a-fA-F]{32}\b` 与 `\b[0-9a-fA-F]{64}\b` 与 32 字符 `[A-Za-z0-9_!@#$%^&*\-.]`，去重后逐个当 key 试 CBC（同时试 ECB）。本案 4,104 个候选 0 命中 —— 说明之前会话里也从没有过这个 key。
2. **rockyou × md5 两派生**（见上，~24k 词/秒）。
3. **平台词表 × 多派生矩阵**：把品牌/域名/运营名/环境名做词根（`asdapp/sundapp/pipo/bwdapp/wallet/encryption/minio/...`），每个词扩 `+123/+123456/@2026/-2026/_2026/888/666` 等 28 种前后缀，再 × 12 种派生：`md5(w)`、`md5(w).hexdigest()`、`md5(w)*2`、`sha256(w)`、`sha256(w).hex()[:32]`、`sha1(w)[:16]`、`sha1(w)[:32]`、`md5(md5(w))`、`w` 零填充到 32、`w` 重复拼接、`w` 空格补齐、`w[:32]`。本案 1,892 词 × 12 = 22,704 次，依然 0。

> 三步全空 ⇒ **key 是随机生成的 env 变量，任何字典都碰不到**。此时唯一的路是“读服务端文件/环境变量”（RCE、文件读、容器逃逸、云元数据），**不要再在 KDF 上烧时间**。报告写“密文+地址+链上余额在手，差 32 字节 env key”，并把已试的派生清单附上，下一轮直接跳过。

## 报告口径

- **破了加密 ≠ 进了后台**,分开写:"可解密/可加密任意通信" 与 "已取得有效会话"
- 证据给**解密后的原文**(哪怕是 `login.token.invalid`),不要只说"已破解"
- 被 captcha/2FA 挡住就直说挡在哪一层、请求长什么样、还差什么;不要把 recon 写成突破

## 支持文件

- `scripts/gcm_api_client.py` — AES-256-GCM 加密 API 客户端模板(enc/dec/call + padding 修复)
- `scripts/aes_key_scan.c` — 二进制里暴力扫 32 字节 AES key(C + OpenSSL)
- `references/hardcoded-key-patterns.md` — bundle/SDK 里的 key 形态、GCM 解密代码对照、后台面映射实例
- `references/devicepro-path-obfuscation-aes-2026-11.md` — CN 资金盘 devicepro 栈：路径 base64 混淆 + CryptoJS OpenSSL AES key、拦截器 `includes("admin")` 泄露端点分类、GET-only 管理路由、验证码绑 IP
- `references/slide-captcha-answer-scan.md` — 滑块验证码：`{key,x,y}` 扫 x（y=thumbY）拿 token，~14s/次、100% 命中，比 vision/拖拽稳

---

## 脚本清单

本卡自带 2 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `aes_key_scan.c` |  |
| `gcm_api_client.py` | AES-256-GCM 加密 API 客户端模板(后台/SPA 场景) |

```bash
cd /root/.hermes/skills/security/encrypted-api-key-recovery/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```

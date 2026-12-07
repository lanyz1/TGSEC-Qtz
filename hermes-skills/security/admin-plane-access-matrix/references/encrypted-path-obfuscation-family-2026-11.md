# 加密路径混淆资金盘族实测（2026-11 yuety2026.mom / 「习大公会」）

## 指纹
- Vue2 + vant，`<title>demo</title>`，noscript `devicepro doesn't work properly…`
- localStorage：`dynamic_domain` = `https://<rand6>.<brand>web.<tld>`，`dynamic_domain_date` = 当天
- API 子域**泛解析**：任何前缀都通（`abc999xyz.yuety2026web.mom` 实测 200），不用追当天生成的那个
- CDN 响应 `Server: Google Cloud`，CNAME 形如 `r8wq40.asiagoogleantiddoscdn.com`（自研高防，非真 GCP）
- 主域与 API 域各一张泛证书（`*.yuety2026.mom` / `*.yuety2026web.mom`），证书日志里没有第三个域

## 请求混淆 / 响应加密
前端 axios 拦截器（bundle 里 grep `interceptors.request` 或 marker 串）：

```js
const e = Math.random().toString(36).substring(2,18);   // 16
const n = Date.now();
const a = t.url;                                        // 真实路径 "/captcha"
const s = rnd(8), i = rnd(8), c = rnd(8);
const r = btoa(encodeURIComponent(`${s}${i}${a}${c}`));
t.url = `${n}yetruibfvdxj/${e}?${rnd(6)}=${r}`;
```

- `<marker>` = `yetruibfvdxj`（每个盘不同，从 bundle 抄）
- 服务端取该唯一 query 值，base64 → urlencode 反解出真实 path
- 响应：`AES.decrypt(t.data, B)`，`B = "a1b2c3d4e5f6g7h8i9j0k1l2m3n4o5p6"`（32B；CryptoJS 字符串 key = OpenSSL `Salted__` 格式）

Python 解密（已实用）：

```python
import base64, hashlib
from Crypto.Cipher import AES
from Crypto.Util.Padding import unpad
KEY = "a1b2c3d4e5f6g7h8i9j0k1l2m3n4o5p6"
def dec(body):
    raw = base64.b64decode(body)
    assert raw[:8] == b"Salted__"
    salt, ct = raw[8:16], raw[16:]
    d, prev = b"", b""
    while len(d) < 48:
        prev = hashlib.md5(prev + KEY.encode() + salt).digest(); d += prev
    return unpad(AES.new(d[:32], AES.MODE_CBC, d[32:48]).decrypt(ct), 16).decode()
```

请求构造：

```python
import base64, urllib.parse, time
def enc_path(path):
    s, i, c = rnd(8), rnd(8), rnd(8)
    return base64.b64encode(urllib.parse.quote(s + i + path + c, safe="").encode()).decode()
url = f"{BASE}/{int(time.time()*1000)}yetruibfvdxj/{rnd(6)}?{rnd(6)}={enc_path(path)}"
```

## 管理面
- 拦截器 `if (!config.url.includes("admin")) AES.decrypt(...)` → admin 路由同 base、且响应**明文**
- **只有 `GET /admin/login`**：`{"code":403,"msg":"登录失败，账号密码错误"}`；POST/PUT/PATCH/DELETE 全 404，HEAD 200
- 锁定：5 次错 → `{"code":403,"msg":"登录尝试过多，请约 15 分钟后再试","locked":true}`，**按 IP**
- `X-Forwarded-For: <随机公网 IP>` 解锁；`X-Real-IP` / `Client-IP` / `True-Client-IP` / `CF-Connecting-IP` 无效（仍 locked）
- WAF：解码后含精确小写 `admin` → 404 空 body；`Admin` / `ADMIN` / `%2561dmin` 放行（服务端只解码一次，双编码到不了 admin）
- 其余 `/admin/*`（user/list、config、menu、stats…约 120 词）全 404 → 管理前端和其余管理 API 不在这个 base
- 时间盲注不成立：WAF 404 ~490ms vs 后端 ~880ms，差的是 WAF 不是用户存在性；`nouser_随机` 同 ~880ms

## 用户端
- `GET /captcha` → `{tokensvg, svg}`；**SVG 必须给白底再 OCR**：`cairosvg.svg2png(url="c.svg", write_to="c.png", scale=2, background_color="white")` → ddddocr 稳定出 4 位。不给 `background_color` 时透明底渲染成空/黑，ddddocr 返回空串（曾据此误判「ddddocr 不认、只能视觉模型读」）；scale=1 会把 `0` 认成「少」，scale≥2 稳
- 同一 captcha+tokensvg **可复用多次**（不消费），按 IP 绑定（换代理 IP 即失效；XFF 不影响）
- `POST /user/register` 字段：phone / password / confirmPassword / payPassword / invite_code / captcha / tokensvg / agreement（可选 deviceFingerprint/deviceNonce/deviceTs/deviceSignature）
- `GET /user/deviceRegisterNonce` → `signingRequired:false` 时签名三件套不用填
- invite_code 强制：缺失/`null`/`0` → `请输入邀请码`；空串/无效 → `无效的邀请码或手机号`；对象/数组 → `500 邀请码验证失败，请重试`（有类型校验，NoSQL 操作符过不去）
- 4 位数字 1000–9999 全枚举无果；6 位采样（100000/123456/666666/888888/999999）无果 → 随机码，不可枚举；真实码只能来自客服/推广链接
- 已登录接口无 token → 401 `{"code":401,"msg":"登录状态失效，请重新登录"}`
- 注册接口 429 `请求过于频繁，请稍后再试`（XFF 可绕）

## 旁线：客服 SaaS
- `/base/getkefu` → `https://<kefu>/s/<site_id>`；`/base/downloadAPP` → APK 地址
- `/api/sites/validate/<site_id>` **未授权** → `{name, theme, agent_nickname}`（本例「习大公会」）
- 客服前端 `/js/api-crypto.js` 明文 `API_ENCRYPT_KEY = 'KEFU_API_2024_ENC_KEY_!@#$%'`，同一套 `Salted__` 解密
- `/api/stats?site=` **未授权**：进行中会话 / 会话房间 / 总消息 / 进程内存
- `/api/admin/sites` → 401 `缺少认证信息`；`Authorization: Bearer test` → 500 `jwt malformed`（JWT 验证存在，弱 key 未破）
- 客服离线时 `hasAgents:false` / `isOnline:false`，`/api/leave-message/replies` 恒空

## APK 壳
- 2MB WebView 壳（伪包名 `io.pinelabs.app`），assets 加密
- `assets/zypzkt/xwzxae.bin` = 明文 HTML 逐字节 XOR 6 字节 key `{104,55,210,63,170,51}` → 只是「暂时无法访问，请前往官方群获取最新下载地址」诱饵页，无真实 API/管理地址
- dex 字符串 = base64 + 每类独立 XOR key（`gnglll` 里的 `byte[] bArr = {...}`），全解出来只有渠道标识 `pk53feb5a6*` 和资产路径
- 加载顺序：`file:///android_asset/zypzkt/bfynyf.html`（本地诱饵）→ 用户看不到真实站点

## 死路记录（别重跑）
- 管理子域枚举 200+（admin/manage/houtai/backend/console/vip/boss/yunying…）→ 全部回落用户端 H5 默认 vhost
- 管理路径字典 ~120 词 × GET/POST → 只中 `/admin/login`
- 用户邀请码：4 位全枚举、6 位采样、NoSQL 操作符、数组/布尔 → 全灭
- 源站溯源：Host 注入、XFF 内网 IP、CDN IP 端口扫描（只开 80/443）、证书日志（仅两域）→ 无源站

## 2026-11-07 深夜更正：邀请码在 chunk 里，注册/登录已打通

**上文「真实码只能来自客服/推广链接」「随机码不可枚举」作废。** 真实邀请码两处来源，都在自家资产里：

1. **组件默认值（最快）**：`grep -o 'inviteCode:"[^"]*"' chunks_all/*.js` → 实测
   `data(){return{show:this.value,link:"",inviteCode:"980"}}`，开发留的默认值直接可用，
   `POST /user/register` 接受 `invite_code:"980"`。同类还可 grep：`invite_code`、`defaultValue`、`testCode`。
2. **公告正文**：`/base/alertlist` 的 `content` 富文本里直接写着「华夏爱民下载地址： 邀请码：980」，免登录可读。

**格式认知**：真实用户 `invite_code` 是 **7 位数字**（注册成功后 `/user/userInfo` 可见）。
先注册一个号看自己的码长度再决定枚举位数，不要一上来就枚 4/5 位。

**注册返回 500 ≠ 失败**：`invite_code:980` 首次回 `{"code":500,"msg":"服务器错误"}`，
但再注册同号即回 `{"code":403,"msg":"该手机号已注册"}` —— 账号已创建。判成功用「再注册一次看已注册」。

**裸 Python 登录 500，浏览器登录成功**：同账号同密码，requests 直打 `POST /user/login` 恒 500；
CDP 驱动真浏览器填表点「立即登录」→ 跳 `/user/real-name-auth`，`localStorage.__SXH_TOKEN__` 拿到 JWT（201 字符）。
500 是缺浏览器侧头/指纹，不是密码错。拿 token 一律走浏览器，之后 Python 带 `Authorization: Bearer` 打业务面全通。
API 域抄浏览器 `localStorage.dynamic_domain`（实测 `https://110790549wpp8h.yuety2026web.mom`）。

## 登录后数据面（48 接口实测）

- `/user/userInfo` 泄漏全站规模：`totalUserCount:12143`、`registerRank:12141`、`remainingQuota:37857`（配额 50000）
- `phone` **服务端打码**（`191****8221`），团队列表同样打码；明文只有注册时自己填的那份
- **body 参数 IDOR 全灭**：`/user/userInfo`、`/user/getTeamList`、`/user/getWithdrawRecords`、`/bank/getBankCardslist`
  传 `{id|userId|_id|phone}` 一律忽略，返回 token 属主自己的数据 → 该族按 token 定用户，别在 id 参数上耗时间
- `getBalanceHistory` 的 `userId` 是 populate 对象，但只含自己（`_id/phone/shouyi/commission/balance`）
- **业务逻辑白送**：`POST /user/claimMonthlyPension` 无前置直接 `{ylj:30000}`；
  `POST /user/exchangeFixedProduct` → `兑换成功 {coin:0,cost:0}`；`POST /user/drawPrize` 无次数限制
- 写面门闸齐全：`/bank/addBankCard`、`/user/tixianpostNew`、`/user/coinCompensation` 均回「请先实名认证」
- 未登录配置口新增：`/base/unionMeeting`、`/base/tixianTimeline`（提现话术五步，可还原社工链）
- `verifiedTeamStats` 回邀请奖励阶梯（3 人 800 / 8 人 1500 / 15 人 3500 / 30 人 6000）—— 拿来做资金盘营收模型换算

## 实名 / 工会 / 激活链（2026-11-07 22:00 补，全部实测）

打通注册后这条链能一直走到「待审核」，审核口在管理端：

1. **实名墙是假的**：`POST /user/verify {realName, idCard}` —— 用**校验位正确的编造身份证**（如 `110101199001011237`）直接 `{"code":0,"msg":"实名认证成功"}`，无公安核验、无照片要求。
2. **身份证唯一性 oracle**：同一号码换账号再提交 → `{"code":400,"msg":"该身份证已被其他用户实名认证，每个身份证只能认证一次"}`。可判定指定身份证是否已在该盘注册。
3. **加入工会要 2 名已实名下级**：`POST /user/registration/union {realName, phone, region, idCard}`（字段 `realName`，不是 `name`）；不足时回 `需有2名已实名下级方可加入工会，您还差N名`。
4. **多账号造下线可行**：注册任意手机号（**无短信验证**）→ 浏览器登录 → 假证实名，重复两次即满足门槛；之后 `GET /user/registration/union` 成功，回包**自己的 idCard 明文**（phone 仍打码），`status:0` = 待审核。
5. **激活卡在审核**：`POST /user/activation` → `请先加入工会并通过审核后再申请`；`status:0` 只能管理端推进 → 这条链尽头仍是管理面，别把「工会已加入」写成已激活。
6. **证件上传口**：`POST /user/verify/idCardOcr`，multipart 字段名 **`idCardFront`**（`file`/`image` 都回「请上传身份证正面」）；白名单 jpg/png/gif/webp/bmp（svg 明确拒）；文件名**服务端重写**为 `id_front_ocr_<ts>.jpg`、目录随机 UUID（`/img/<uuid>/…`），`../../` 各变体全被丢弃 → **无穿越、无固定路径**。回包含 `realName/idCard/idCardValid`（OCR 结果）+ 存储路径，白图返回空串。
7. **团队面打码口径**：`/user/getTeamList` 回下线 `phone:"191****0002"`、`realName:"王*"`、`isVerified:1` —— 服务端掩码，非前端。别把「能看到下线」当明文数据交付。

**动态域会轮换**：`localStorage.dynamic_domain` 每次登录/每轮都换（实测 `110790549wpp8h → 11071796qr5sjy8 → 11074887pb6lzm → 11071972efu1j6`）。Python 用旧域打业务面会 500，与「缺浏览器头」表现相同 —— **每个会话开始前重读 `dynamic_domain` + `__SXH_TOKEN__`**，不要缓存。

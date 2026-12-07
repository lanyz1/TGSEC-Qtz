# 验证码域绑定 / 注册与上传契约 / center 解密（2026-11 xx6 家族实测）

案例：`www.relieves.org`（xx6「中国减贫」，uni-app H5），前端 85 个接口，后端自研 + ThinkPHP 混合，多盘共库。

## 1. 验证码「永远错」的根因

前端 `chunks/pages-login-register.*.js`：

```js
form:{phone,password,password1,realname,yzm,yzmid:(new Date).getTime(),cardno,share_code}
captchaSrc = window.getSafeApiDomain() + "/captcha/" + this.form.yzmid
getYzm: function(){ this.form.yzmid = (new Date).getTime() + "" + 100*Math.random() }
```

`index.js` 里的域回退链：

```js
n = f.A.baseURLList[0];
if (window.__BASE_URL_LIST__.length) n = window.__BASE_URL_LIST__[0];
fetch(n + "/api/index/ping") → if (msg !== "+PONG") n = window.highDefenseApi;
window.getSafeApiDomain = function(){ return n }
```

⇒ 实际生效域可能是**高防 IP:8088**。取图走 CDN、提交换高防 = 两个 session，验证码永远对不上。

实测：`GET /captcha/{yzmid}` 与 `POST /api/index/reg` 都指向 `https://154.38.99.90:8088` 后，验证码一次通过。

## 2. 注册体（可直接复用）

```json
{"site":"www.relieves.org","phone":"139...","password":"...","password1":"...",
 "realname":"<真名>","cardno":"<18位>","yzm":"<4位>","yzmid":"<浮点串>","share_code":"<邀请码>"}
```

完整错误阶梯：

| 返回 | 含义 |
|---|---|
| 验证码错误 | yzm 错 / 域不对 / yzmid 不是原值 |
| 请填写完整信息 | **码已过**，缺 realname/cardno |
| 邀请码无效 | share_code 不属于该盘 |
| `{"code":1,"data":{"token":"...","is_auth":0}}` | 成功，未实名 |

## 3. 验证码图像

- 尺寸 130×40，彩色噪点底 + 4 个深色字符（深绿/深青/深紫/深红不一定）
- ddddocr 原始图 35 次全错；阈值颜色分离（如 `g>60 & g<160 & r<90 & b<90 & g-r>25`）把图弄干净了但 ddddocr 仍读不出（字符带抗锯齿，非纯色）
- 有效：PIL 放大 4-5×（LANCZOS）→ 视觉模型，提示「只有 4 个字符是深色的，其余浅色是干扰」→ 单次正确
- 每次重试必须同时换图和新 yzmid；验证码一次性

## 4. 实名上传契约

```
POST /api/user/authadd   multipart
files:      sfzz_image, sfzf_image
formData:   token, site, realname, cardno, phone, country, address
```

- realname 必须等于注册姓名（否则「姓名与注册姓名不一致」）
- 已实名账号 → 「已实名」（不能重传）；只有未实名号能调
- 扩展名白名单 `.jpg/.png` + 图片魔数校验；**真 JPEG + PHP 尾** 可通过（414xx 字节）
- 存储：`/uploads/{YYYYMMDD}/{md5}.jpg`（服务端改名，原文件名不可控）
- 可读性：admin 域（如 admin.relievea.xyz）返回 `image/jpeg` 原始字节；主站 www 返回 SPA fallback（1700B HTML）—— 用 Content-Type + 字节数判断是否真落地
- 执行点全灭：`.jpg/.php` 403、`.phar` 404、`%00` 400、`..%2f` 404、`.phtml/.php5/.PhP` 上传被拦

## 5. center 配置中心解密（一次拿全家族 8 盘拓扑）

APK `net/sfx/app/mrc/MainActivity.decryptCenterData`：

```python
import base64
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
KEY = b"94389aeb39036c75d014d4f9fb940277"   # 32 bytes
IV  = b"825ae5d814da"                        # 12 bytes
s = s.replace('-', '+').replace('_', '/')
s += '=' * (-len(s) % 4)                     # base64url
plain = AESGCM(KEY).decrypt(IV, base64.b64decode(s), None)
# → {"center_domain": [...], "site_domain": [...]}
```

- `BuildConfig.AES_SECRET_KEY=f78c364b52c030d5d468c3677bdd68fc`（业务侧另一把）
- `GET /index/index?code=XX4` **大小写敏感**：`xx4` → 「站點不存在」，`XX4` → 密文
- XX1–XX8 逐盘解出各自 API 域池 + 高防 IP；同一接口在 `154.38.99.115:8088` 与多个 `fix.*` 热更域上都可用，返回的域名池随 CDN 调度变化

## 6. 同案其它可用判据

- **XFF 破域名门**：`X-Forwarded-For: 127.0.0.1` 直接打通 `.90/.114/.88/.117:8088` 的「Please access via the domain name」
- **跨盘 token 不通用**：xx6 token 打 .114/.88/.117 全「请重新登录」—— 用户库共享，session 每盘独立
- **自研框架 debug 泄露**：`POST /index/report` 触发 PHP Fatal，漏 `/www/wwwroot/anti-blocking-system/{Application/Api/Index/Report.php:68, Model/Site/Domain.php:18, System/Core/Router.php:148, System/Core/Entity/VerifyResult.php:202}`；`$domain` 取自 HTTP_HOST，白名单只放行 IP:端口 ⇒ 永远 null ⇒ 接口读死
- **确认「接口已删」而非「域名选错」**：从落地页 `__BASE_URL_LIST__` 拿真实 API 域，在其上 `export/all/upload` 仍 404 → 接口确实被删
- **Xcdn 集群指纹**：`38.182.151.0/24` .2–.11 全开 80/443/8088，nmap 认成 `Xcdn`；8088 全是 NEW 版无 newaddlist，22/3306 全关；25903/3095 是其 503 页，不是 SSH/DB

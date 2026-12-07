# Laravel 会员盘注册链：契约、假邀请码、实名硬墙、堆栈换源站

2026-11，某中国会员制资金盘（`<目标会员盘>`）。供后续同类 Laravel 会员盘直接套用。

## 1. 完整注册契约（从 uni-app wgt 里抠出来的，不是猜的）

前端包 `*.wgt` 解包后，合入 `app-service.js`，grep 注册表单对象：

```bash
grep -n "share_code\|real_name\|card_no\|re_password" wgt2/x2/app-service.js
```

拿到的确切字段（照抄，不要改）：

| 字段 | 说明 |
|---|---|
| `real_name` | 真实姓名 |
| `card_no` | 身份证号（**不是** `id_card` / `idCard`） |
| `phone` | 手机号 |
| `password` / `re_password` | 口令两遍 |
| `share_code` | 邀请码 |
| `code` | 图形码 OCR 结果 |
| `code_key` | 图形码句柄，= captcha 接口回的 `imgKey` |
| `phone_ex` | 区号，固定 `"86"` |

猜错字段名的代价：回「请填写身份证号码」，看起来像业务校验失败，实则字段名没一个对上，且每轮都要重过验证码。

## 2. 图形验证码

```
POST /api/services/captcha
{"width":90,"height":40}
-> {"img":"data:image/png;base64,...", "imgKey":"<hex>"}
```

- `code_key = imgKey`，`code` = ddddocr 结果。
- 实测命中率约 40%（12 次提交 5 次过）。**失败重取新图，别复用旧 key**。
- 该接口**不走 ACW 风险识别**，可高频取图。

## 3. 串行错误阶梯（零成本字段字典）

按顺序补字段，每层回不同文案：

```
缺 share_code        -> 请填写邀请码
有 share_code 缺 code -> 请填写验证码
code 错              -> 验证码错误
全通                 -> 身份证信息不匹配 / 年龄不符合要求
```

## 4. 邀请码「只判非空」的双值证明

- `415652`（用户提供）与 `999999`（随手编）走**完全相同的阶梯落点**。
- 只有 `share_code` 空或缺失才回「请填写邀请码」。
- ⇒ **主站根本不校验邀请码内容**，`share_code` 是装饰品。

同一运营方的 **IM 系统（JEECG-BOOT）是另一套码制**：同一个 `415652` 在 `/sys/user/register` 回「请使用指定邀请码注册」；该码在 APK dex 中 0 命中，40 个 `sysConfig.itemNames` 候选全空。**两套系统的码不通用，别拿一个码在两边反复试。**

## 5. 实名硬墙

- 后端调外部实名接口：真实姓名 + 假身份证 ⇒ 「身份证信息不匹配」。
- 全失败的绕过面：缺失 / 空串 / 数组或对象注入 / 超长 / 19 位 / 17 位 / 前后空格（`TrimStrings` 会裁掉）。
- 年龄是**独立校验**：2008 年生回「年龄不符合要求」，1966 年在范围内。两条都过才建号。
- 时序旁证：身份证格式错最快 1.35s，说明本地格式校验占大头，外部实名 API 不是瓶颈（不能拿响应时间当 oracle）。

## 6. 数组注入 → 500 堆栈 → 真源站 IP

把 `real_name` 传成对象/数组：

```json
{"real_name": {"a": "b"}, "card_no": "...", ...}
```

PHP 侧 `strlen(): Argument #1 must be of type string, array given`，`APP_DEBUG=true` 下回完整 Laravel 堆栈：

```
/www/wwwroot/<绑定IP>_<端口>/app/Http/Controllers/Api/Auth/LoginController.php:107
App\Http\Controllers\Api\Auth\LoginController->register
中间件: TrustProxies, JsonResponseModifier, ValidatePathEncoding
```

**关键**：宝塔站点目录名是 `<绑定IP>_<端口>`，**真源站 IP 直接写在路径里**。本案打了两周 CDN 边缘（`Server` 头被打码、`X-Cache: BYPASS`、负载均衡 cookie `session_sslproxy_server`），源站 `<origin-ip>`从未露过，是这个 TypeError 吐出来的。

后续验证：源站 80/443 本机全 000，12 个代理全 502 CONNECT ⇒ **只允许 CDN 回源**。`TrustProxies` 虽然信任 `X-Forwarded-For`，伪造 XFF 也打不开。源站 IP 到手 ≠ 能连，先测再规划。

## 7. 副产品：WAF 免疫的存在性 oracle

同一站上三个接口的吞吐差 4 倍：

| 接口 | 吞吐 | WAF |
|---|---|---|
| `POST /api/auth/check/phone` | 2.5 req/s | 零拦截 |
| `POST /api/auth/login` | 0.6 req/s | 75% 被 ACW 拦 |
| `POST /api/services/captcha` | 高频可用 | 零拦截 |

`check/phone` 语义：已注册 → 「手机号已经被注册」，未注册 → 「成功」。用于把打码手机号（`176****9372`）的中段枚举出来，2.5/s，单号 10,000 组合约 70 分钟。

**登录回包的分层语义要实测**：`当前账号未注册` / `账号已禁用` / `登录密码错误`。注意**状态检查先于口令校验**——某测试号任意口令都回「账号已禁用」，不能当口令正确。

## 8. 鉴权机制订正

不是 JWT，是 Laravel Session cookie（`server_session_<hash>`）。JWT 伪造 / 弱密钥 / `alg:none` 全套无效，别再浪费时间。且 cookie 名的 hash 段**随后端节点变化**，别把它当固定特征做指纹。

## 9. 路由存在性三态（黑盒枚举用）

```
404            -> 路由不存在
405            -> 存在，方法不对（Laravel 直接回 "Supported methods: POST"）
200 + code:3   -> 存在，被 session 中间件挡
```

用数组/异常 payload 批量打，靠 500 与 405 的差集把隐藏路由挖出来。本案由此发现 `/api/user/bank`、`/api/user/real`、`/api/product/list`、`/api/product/detail`。这四条随后全试过鉴权绕过（空 cookie / 伪造 cookie / XFF / 参数空值 / 默认值），**全返回 `code:3`，中间件层档死，参数完全影响不到鉴权**。

## 10. nginx deny 与 WAF 块的区分

- `/admin.php`、`/index.php`、`bootstrap/cache/config.php` → **403 + 固定 548B 空体** ⇒ 纯 nginx `deny`，不是 WAF，换编码/大小写/尾斜杠都没用（尾斜杠变 404，nginx 不匹配而已，不是绕过）。
- `/.env` 及全变体 → **461 + 固定体** ⇒ WAF 关键字拦截。`%e0%80%ae` 能穿透到 Laravel（回 995B 的 Laravel 错误页）但路径解码失败。
- 判据：**看状态码和 body 长度是否固定**，固定 = 规则层，先别想 payload 绕过。

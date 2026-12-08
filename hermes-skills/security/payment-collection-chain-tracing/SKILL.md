---
name: payment-collection-chain-tracing
aliases: ["这单钱最后进谁的户", "收银台二维码哪个商户号", "下单到收款链路怎么摊开", "平台收款走的哪家通道"]
description: 'Use when 要摊开平台收款链: 下单→收银台→二维码→商户号。'
---

# 支付收款链溯源(下单 → 收银台 → 二维码解码)

目标不是"测支付漏洞", 而是**把平台的收款账户、聚合商、清算路径摊出来**。报告里这是资金归集点, 跨境场景下就是洗钱层的硬证据 —— 比后台数据更能把"境内实施端"和"境外收款方"连起来。

## 何时用
- 资金盘 / 博彩 / 白标 / 发卡 / 仿冒投资平台的充值流程可达
- 用户问「钱进谁口袋」「收款账户」「资金链」
- 报告需要可核验的商户号 / 收单行 / 币种, 而不是"疑似诈骗"

## 前置
- **普通用户 token 足够**, 不需要管理员
- 只读原则: 下单不付款、不提交支付、不碰第三方收银台自身的漏洞
- 渠道表、下单、收银台三步属目标平台; 收银台之后是**他方系统**, 只读页面

## 六步

**1. 拉渠道表.** `GET /app/recharge-channels` → 渠道 id/name。顺手把 `withdraw-channels` / `banks` / `deposit-withdraw-config` 一并拉了(限额、日次数、最小额), 后面判断"哪条链能出大额"要用。

**2. 下最小订单.** `POST /app/recharge {amount:<正数>, rechargeChannelId:<id>, scene:"recharge"}`
- 小额(10/20)常被风控挡: `该金额10.00没有可用通道,请联系客服检查风控` ⇒ **直接换 100/500/1000 重试**, 别在 10 块上耗。
- 金额用整数标准额, 小数容易触风控规则。

**3. 失败回包就是情报.** 下单失败常把聚合商内部参数吐出来:
`无法取得可用的支付通道[productId=8888,mchId=20000034]` ⇒ 直接拿到**商户号**。
**每条错误文案原文记下**, 这是最省事的泄露面。

**4. 收银台.** 成功回 `{data:{url:"https://<收银台>"}}`。同一订单换渠道能拿到**多个**聚合商(实测一单四家: 微信 JSAPI / 收银台页 / 四合一 / 代付 API) ⇒ 逐个拉, 每条链独立记账。
拉页面后找 `qr_value` / `code_url` / `payUrl`:
`grep -o 'qr_value:"[^"]*"' page.html`
很多收银台把订单数据内联在 HTML 里, 不用再调 API。

**4b. 会员「我的银行卡」可能是平台收款卡（单例），不是他自己的卡.** `POST /api/user/bank/list`（带任意会员 token）回的那张卡，先别当会员个人数据入表：拿**两个不同账号**各拉一次，卡号 + 持卡人完全相同 ⇒ 这是平台充值归集卡，与 `receive-account/detail` 返回完全一致（实测同一张农行卡、同一个持卡人、同一个绑定手机）。
- 定性：它是**收款链硬证据**（钱进谁的口袋），不是会员 PII；个人银行卡只能认带 `user_id`/`uid` 且逐人不同的列表。
- 交付时把它从「会员银行卡」列整体剔除，单开一节写「平台收款账户」；否则整列都是错的。
- 这类单例还会污染「真名 oracle」的判断：收款人姓名是平台固定值，对不同账号回同一个名字，不能当用户姓名的来源。

**4c. 转账/汇款接口不是姓名 oracle.** `transfer` 一类的字段集是 `wallet_id`(来自 bank/list) + `money_type` + `price` + **对方姓名**，逐字段校验后才往下走 —— 它是「手机号 ↔ 姓名」配对校验器：不知道姓名就调不动，只能用来回验已有 pair，不能用来发现新姓名。找姓名只认「只给手机号就回姓名」的口子（收款人校验、好友搜索、代付查询、下级树回显），判据是响应随手机号变化、不随姓名变化。 **4d. 收银台页面注释里的 `saved from url` = 上游后台真实路径（免费，先看再动手）.**

甲方自建/二手模板的收银台页常带整段 HTML 注释（Dreamweaver/整站下载器残留），其中 `<!-- saved from url=(00xx)https://<上游域>/index/<通道>/<动作>?order_sn=... -->` 直接把**上游支付后台的路由规则**写给攻击者：一次拿到「域 + 模块名 + 动作名 + 参数名」，不必再猜 `/admin`、`/user/login`、`/api.php`。
- 实测：支付页 `hyan.taosirenli.top/pay/zfb_h5/<code>` 的注释指向 `sdfwersfdqq.sdfwersfdqq.com/index/zfb/zfbpay?order_sn=<no>`；上游域当轮已 NXDOMAIN —— **一次性域名**是常态（每批商户换一个），记下「路径模板 + 域名」两样，别指望这域还活。
- 网关 host 挂 CDN（阿里云 cdngslb/Tengine、EagleId）时，**只有 `/pay/<通道>_h5/<订单码>` 这条活**：`/`、`/admin`、`/user/login`、`/api.php` 全 404。别据此判「网关没后台」，后台在源站/上游域，不在 CDN 边缘。
- 支付页模板里硬编码的示例金额（如 `￥99.94`）不是订单金额，别当对账数据；二维码多为前端 `qrcode.min.js` 生成，页面里没有商户号 —— 商户号只从**下单回包/失败文案**里取。

**5. EMVCo 解码 = 收款方身份.** 用 `scripts/emvco_qr_decode.py '<qr串>'`。
关键 tag: `00` 版本 / `26`~`51` 商户账户(含 AID) / `52` MCC / `53` 币种 / `54` 金额 / `58` 国家 / `59` 商户名 / `60` 城市 / `61` 邮编 / `63` CRC。
AID 速查: `A000000615`=UnionPay, `A0000000031010`=Visa, `A0000000041010`=Mastercard, `A0000000651010`=JCB。
商户账户子串里出现 `RHBQR` / `DuitNow` / `PromptPay` 这类 = 当地收单行或本地清算网络。

**6. 记账表.** 每条链一行: 渠道 → 聚合商域名 → mchId → 收单行/清算网络 → 商户名 → 币种 → 金额比。
**本币:外币的比值就是汇率线索**, 顺带能反推结算时点。

## 第四方收银台 API 契约（openapi 网关型，必读）

订单 `payUrl` 常指向一个纯前端收银台（Vite/SPA），背后是**另一个域名**上的 `openapi` 网关。三个契约细节不知道，就会把「参数不全」误判成「接口坏了 / token 失效」：

**a) 收银台 API 要 Origin + 完整 payUrl 当 Referer。** 只带 `?token=` 会回「使用原支付链接打开收银台」。正确姿势：

```bash
curl -s "https://api.<网关>/openapi/cashier/v2/pay/order-status?token=<tok>&init=true" \
  -H "Origin: https://<收银台域>" -H "Referer: <完整 payUrl>"
```

**b) API 基址可能藏在 URL 的 base64 参数里。** `?api=bGluZ3l1ZS53aW4` → `lingyue.win`。`echo <val> | base64 -d` 一下，比在 bundle 里翻 `resolveApiBase` 快；拿到域名再回 bundle 确认路径前缀。

**c) 订单 TTL 约 5 分钟。** 「下单 → 收银台 → 探测」必须同一次脚本运行内完成：先 POST 下单拿 `payUrl`，立刻跑后续。隔一轮上下文回来 token 必死，会白跑一轮。

**收银台端点集小,但「有没有可写口」按厂商而异**:一套实测只有 `order-status` / `order-info` / `create-pay` / `submit-name` / `submit-voucher` / `submit-red-packet-*` 六个,没有改金额、没有确认支付;
**另一族(.NET UniPay 系)却有 `POST /api/Cashier/SubmitPayInOrderClaim`,无鉴权直接回 `200 submit success`** —— 接受客户端提交的「用户已确认付款」文本凭证与 `claimCertificateType/claimSourceType`,
`payInOrderId` 就是收银台 URL 路径里那个 UUID。这是**给真实商户订单挂认领记录的写操作**,有外部副作用:**只发一次、发前记账、发后不复查不复现**。
**认领 200 ≠ 已付款**：发完 claim 后订单状态不动（收银台仍 `paying`/待支付，平台侧 `query-payment` 仍回未支付）——它只是给商户挂一条「用户声称已付」的记录等人工审核。判「支付绕过成立」只认商户侧/上游订单状态变更，别拿 claim 的 200 当证据。
⇒ 别把第一族的「没有确认支付」当通例;`Submit*|Claim*|Voucher*|Confirm*` 要从收银台 bundle 与页面 JS 里逐条列出来再判,收银台页面本身也常把 order_id/order_no/amount/`qr_value` 内联在 HTML 里,先读页面再发 API。

**厂商指纹（.NET UniPay 系，认栈用）**：收银台 `/api/Cashier/<UUID>/Common`；同域 `/admin/` 是运营后台 SPA（页签标题 `UniPay-运营后台`）、`/merchant/` 是商户端（登录 `/Merchant/Auth/Login`）；运营后台登录 `POST /api/operational/auth/login`，模型是嵌套 DTO（外层 `dto`，内层 `userName`/`password`）+ `otpPass`，另有一个 `util/otpbindstatus` 收同样的凭据。**后台/商户端是独立第三方系统**，与资金盘本体不共库；报告里只记「上游四方支付 = UniPay 系 + 域名」，别把它的面板结构混进目标站结论。

**上传口（`submit-voucher` 类）一次三档判死**：脚本扩展名黑名单 + 图片内容白名单双校验；真 JPEG 能过扩展名，但落 OSS，无执行路径。试 `jpg / jpg+php / php / phtml / php5 / pht / jpg.php` 一轮即可，别反复构造图片马。

**「通道已关闭」的作用域是单个 productId，不是整条资金链**：`商户该产品的支付通道[productId=X,mchId=Y]已关闭` = 该商品上游配置停用。同一账号的其他 itemCode / asset 类型各有独立 productId 与网关，照样 201 出 `payUrl`（实测一项 productId 关闭的同时，另一套 asset-agreements 三项全部建单成功，分别落在三个不同收银台）。判死前把 `items[]` 每个 productId 各发一单；全部回同一句才写「资金链断」。回调 `/api/pay/notify` 实测直接 404（连伪造入口都没有）；记下 `latestPayment.status/errorMessage` 就收笔。

**d) 通道矩阵从 sourcemap 的组件名读出来，不用碰后端。** 收银台 SPA 每个支付通道是独立组件，`app-<hash>.js.map` 的 `sources` 直接列出全通道：

```bash
curl -s https://<收银台>/vite/assets/app-<hash>.js.map -o m.json
python3 - <<'EOF'
import json,re
m=json.load(open('m.json'))
for s in m['sources']:
    if re.search(r'payment|cashier',s,re.I): print(s.split('/')[-1])
EOF
```

读法：组件名即通道（`bank_payment` / `alipay_*` / `wechat_*` / `qq_payment` / `ecny_payment` / `gcash_payment` / `napas_payment` / `bank_upi_payment` / `taotaotufu_payment` …），语言包目录名即目标区（`zh-CN` / `en` / `vi-VN` / `pt-BR`）。组件里的 `payment_setting.*` 字段 = **随订单下发到客户端的收款要素**（收款人姓名、账号、二维码），即卡池/码池在服务端按订单分配；`upload_*_image?token=` = 回执上传口。一次 sourcemap 把通道数、地区、收款要素、回执口全摊开，比逐单试渠道快一个量级；也能直接判收银台是商用套件还是商户自建（多语种 + 20 余通道 + 四区语言包基本就是套件）。

**网关鉴权面：三发定边界（每发都便宜，先做完再决定要不要继续）**

1. `GET /api/v1/orders`（不带 token）→ `{"message":"请先登入","error_key":"scoped"}` = 鉴权层在，数据面到此为止，别再换参数。
2. `GET /api/v1/stats`（不带 token）→ 若回 `account_name is missing, start_on is missing, end_on is missing`，这是**参数名 oracle**：后端字段名直接给你了；补齐三者仍 401 才算鉴权真挡。
3. 注册口逐条试：`/merchants/sign_in` 200 只代表登录页在；`/merchants/sign_up`、`/merchants/signup`、`/users/sign_up` 全 404 = 无自助注册。页面 HTML 里 `register` 出现几十次也只是文案与前端路由名，不证明开通。

**e) 收款能力判定：通道矩阵 × 收银台分单池（「这盘还能不能收钱」）**

同一订单端点按 `paymentMethod` / asset 类型逐值各发一单，三种回包各自定性，别混：

| 回包 | 定性 | 记法 |
|---|---|---|
| `201` + `payUrl`/`qr` | 通道活着 | 可收 |
| `502`「调用支付渠道失败」 | 配置在、上游网关拒/超时 | 通道在、上游不稳 |
| `502`「商户该产品的支付通道[productId=X,mchId=Y]已关闭」 | 该 productId 停用 | 只关这一项，换 method/asset 再验 |

再用**真浏览器**打开 `payUrl` 做分单池探针：收银台常先要求填**付款人真实姓名**（「请填写支付宝真实姓名 / Cannot be filled incorrectly」），提交后进入 `Looking for the best recharge channel for you (20–100s)` 轮询。**等约 2 分钟仍不派收款账户/二维码 = 码池/跑分池已枯** —— 结论是「通道开着但收不到钱」，与「通道关闭」分两栏写。收银台静态目录出现 `/images/bank_receipt_payment_banks/*.jpg`（十几家银行回单图）= 该网关支持「伪银行回单」模式，目录清单直接进报告。

**通道状态按「品牌 × productId」独立，跨品牌不继承**：主盘三通道全 500 的同一时段，同一运营方兄弟盘的同类资产项仍可能 `paymentMethod=alipay` 直接 201 出 `payUrl`。判「集团收不到钱」前，把每个品牌 × 每个资产项各自下单一次。

**`data=` 类密文先验算法再解密。** ThinkPHP 系收银台把参数塞成 `data=<base64>`；拿别处源码（如 Niushop `common.php` 的 `encrypt()`）套之前，先按该算法解出**前 10 字节**——必须是 **10 位数字的过期时间戳**。解出乱码 = 密钥或算法不同（同一集团的不同支付应用常各用一套），立即停，别换密钥硬试。

## 坑
- **`payUrl` 每次下单会轮到不同第四方平台**：实测连续三单分别落在 ASP.NET 收银台 / Vite 收银台 / Rails 收银台三个完全不同域名。链路脚本必须从**本次真实下单响应**读 `payUrl`，禁止硬编码上一轮记下的域名；每个域名按独立链路记账（栈/端点/状态各不相同）。
- **网关后台按栈认**：Rails/Devise → `GET /admin` 302 `/users/sign_in`；`/users/sign_in` 回 200 + **0 字节** = 该 scope 的登录视图没部署（路由在、模板空，不是可撞的登录面）；`/users/sign_up` 404 = 无开放注册；**`422 The change you wanted was rejected` = CSRF/session scope 不匹配（拿 merchant 页 token 打 user scope），不是凭据错** —— 读成「密码不对」会白烧一轮尝试；商户登录若要「账号+密码+谷歌验证码/支付密码」三因子，就没有默认口令路径，停在这里转泄露面；ThinkPHP → `/index/index/<action>`（如 `trace_to_the_source`），`data=` 是 base64 的密文串，`/` 302 跳百度是反爬不是死站。
- **token 短 TTL**: 401「登录已失效」多是 token 过期不是封号 ⇒ 每请求前重登, 别当阻断。
- **订单有 TTL**: 收银台过期就空白页, 重新下单即可, 不用改参数。
- **一次性 / 单发写入端点**: 实名、邮寄、申请、绑卡、下单这类端点常按 (账号, 子类型) 唯一, 首次成功后一律回「该类型已提交，不可重复提交」。**这类端点上做注入/探测, 载荷必须打在第一发** —— 先发 baseline 探字段会把唯一机会用掉, 后续 payload 全被业务锁拦在 SQL 之前, 会误判成"过滤严格"。要对比就换另一个 `type` / 子资源 / 小号。判据: 回「已提交/不可重复」是业务锁, 既不是 WAF 也不是参数错。
- **二维码只有商户名没有账号**是常态; `26` tag 里若有 payment URL / 参考号, 原样保留进报告, 那是唯一可追的标识。
- 同一账号同一渠道可能有日次数限制 ⇒ 测多链时轮换金额或渠道。

## 输出
一张表 + 一句结论。例:
> ¥100 订单 → UnionPay AID `A000000615` + `RHBQR` + MYR 60.76 + 商户 `COOLING POINT NILAI` + 邮编 56000 ⇒ 人民币经聚合商在马来西亚落地为马币商户码, 属跨境归集层。

细节模板见 `references/case-foreign-acquirer-qr.md`。

## 边界
- 支付**逻辑漏洞**(负金额/并发重放/回调篡改/优惠券) → `business-logic-payment`
- **出金被拒**的错误阶梯 → `payment-gate-ladder-probing`
- 平台家族/漏斗话术 → `chinese-fund-scam-platform-pentest`

## 附带产出
收款链常和"下一层漏斗"绑在一起: 充值成功页/客服消息里会出现税费、保证金、解冻费的收款入口 ⇒ 把每个收费节点的渠道号单独记一行, 这些是二次收割的定价证据。

---

## 脚本清单

本卡自带 2 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `emvco_qr_decode.py` | EMVCo / UnionPay / 本地 QR 支付码解码。 |
| `mchid_oracle_enum.py` | 通用 mchId 存在性枚举器 —— 支付网关查单接口三态 oracle。 |

```bash
cd /root/.hermes/skills/security/payment-collection-chain-tracing/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```

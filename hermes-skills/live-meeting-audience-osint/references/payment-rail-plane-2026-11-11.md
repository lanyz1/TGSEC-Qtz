# 会员站资金面：充值/提现通道枚举（国经盘 / aubrzn 系，2026-11-11）

目标：`gm.474521.com` → 真后端 `gmjj.aubrzn.com` / `gmapi.aubrzn.com`，ThinkPHP `/appai/*`，成功码 `code:1`，token 在响应顶层。

## 1. 接口

```
POST /appai/recharge/getRechargeChannel {"token": <会员token>}
```

返回 `data` 是通道数组，每条含 `name` / `code` / `submitUrl` / `account`（部分还有 `icon`）。

同族变体名（同一份代码不同盘改过名）：`getChannel`、`payChannelList`、`rechargeChannel`、`getPayType`。

## 2. 实测矩阵（国经盘）

充值：

```
银联/云闪付   code=yunpay         account=福安-银联
微信          code=wechat         account=信达-微信 / 鼎柏-微信 / 香蕉-微信 / A3-微信
支付宝        code=alipay         account=福安-支付宝 / 信达-支付宝 / 大圣-支付宝 / 鼎柏-支付宝 / 香蕉-支付宝 / A3-支付宝
纷享生活      code=fenxiangpay    account=大圣-纷享生活
```

提现：

```
支付宝        code=julipayPayment
银行卡        code=dashengdaifuPayment   （57 家银行可选）
```

统一提交口：

```
POST https://gmpay.skinsplayer.com/appai/recharge/submitRecharge
```

## 3. 实名闸门（负结果）

`submitRecharge` 对以下三类请求全部回 `{"code":0,"msg":"请先实名账户"}`：

| 账号 | is_realname | certificate_no | 主域 | gmpay 子域 |
|---|---|---|---|---|
| 新注册未实名 | 0 | 无 | 拦 | 拦 |
| 撞开、实名完整 | 1 | 有（18 位） | 拦 | 拦 |
| 撞开、实名完整（重新登录换新 token） | 1 | 有 | 拦 | 拦 |

**结论：这道闸门查的不是 `is_realname`。** 这类盘的充值前置通常是「支付宝实名 / 银行卡四要素绑定」，字段在另一套表里。用身份证实名账号撞不开，别在这上面连续烧轮次。

## 4. 码商代号 ≠ 域名（重要负结果）

`julipay` / `dashengdaifu` / `yunpay` / `fenxiangpay` 这四个 code 看起来像支付平台域名，实测：

```
julipay.com     → 301 → 「3118云顶集团」停车页（另一个赌博站，无关）
yunpay.com      → 182.50.3.65
yunpay.cn       → 54.179.117.50，带 JS 挑战，admin 路径 403
dashengdaifu.com → 无解析
fenxiangpay.com  → 无解析
```

**判据：`code` 只是内部渠道标识，DNS 侧找不到对应后台。** 要定位四方支付服务商，唯一的路是拿到一笔真订单的 `submitRecharge` 返回（订单 URL / 商户号 / 回调域），而那被实名闸门挡着。

## 5. 顺带确认的同族事实

- `gmpay.<子域>` 与主域跑同一套 `/appai/*`，但**会话不通用**：主域 token 打 gmpay 仍回「请先实名账户」，不是 401。
- 成功码统一 `code:1`；失败码 `code:0` + 中文 msg。
- 充值矩阵接口本身**只要登录态，不要实名、不要管理权**——所以即使下不了单，这份「钱走哪几个码商」的图仍然拿得到，值得落案卷（用于归属判断和资金面报告）。

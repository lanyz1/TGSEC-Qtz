# SPA 前缀错位 & 生成式客户端识别（2026-10-28 实战）

## 症状：整站「没有 API」

`daili.<apex>/v1/*` 全部 404 / `Token cannot be empty`，据此判定「面板没接口 / 后端未实现该功能」。
**实际真实前缀是 `/api/v1/*`，22 个接口全活**（team-user / user-identity / team-recharge / team-withdraw / user-wallet-log / analysis-dashboard / iv-project …）。

**判定顺序（30 秒内做完）：**

1. 主包 grep 前缀：`baseURL`、`prefix`、`request("/v1/...")`、`axios.create({baseURL:`
2. 对**每个**候选前缀（`""` / `/api` / `/api/v1` / `/v1` / `/admin/api`）各打一个已知活端点
3. 按响应分类：`404 page not found` = 前缀错；`Token cannot be empty` / `请登录` = **前缀对，缺鉴权**

实测：`/api/v1/currentUser` → `Token cannot be empty`（前缀对）；`/v1/currentUser` → `404`。

## umi 路由表 → 面板页面 → 数据面地图

umi 按页切 chunk，chunk 名即页面名：

```
p__Dashboard__index.async.js
p__Member__index.async.js
p__Online__index.async.js
p__UserIDentity__index.async.js       ← 实名审核（身份证正反面/真名/手机号）
p__TeamWithdrawalLog__index.async.js
p__WithdrawLog__index.async.js
p__RechargeLog__index.async.js
p__ProjectOrder__index.async.js
p__Login__index.async.js
```

**用途：不登进去就能知道面板有哪些页、哪页是明文数据所在。**
玩家端 serializer 硬遮罩，代理/运营端为做风控必须看全号与证件 —— `.async.js` 列表直接指出该抢哪个面板。

```bash
grep -oE 'p__[A-Za-z]+__index' umi.js | sort -u
```

## 生成式客户端识别：swagger-typescript-api

特征串：

- `["securityWorker","secure","format"]`、`["secure","path","type","query","format","body"]`
- `this.url = "/v1/x"`、`this.method = "POST"`、`this.secure = true`
- 成排的 Swagger/OpenAPI 类型定义

**`secure: true` 的语义是「附带鉴权头」，不是「加密」。** `securityWorker` 只回 headers：

```js
securityWorker: data => data ? { headers: { Authorization: `Bearer ${data}` } } : {}
```

据此可以**直接排除**「body 需要 RSA 加密信封」的猜想 —— 这一条曾让整轮判断跑偏。
真正的加密（RSA 口令、AES 包体）发生在调用点自己 `enc()`，不挂在 `secure` 上。

## 诱饵端点：同一个面板两个 login

| 端点 | 行为 | 判定 |
|---|---|---|
| `/v1/login` | RSA 加密口令，回业务错误（`500 请使用代理号登录`） | **真登录口** |
| `/api/v1/login` | 任何 body 都回 `账号或者密码不能为空` | **诱饵 / 废弃口** |

**判据：** 任何字段组合都回同一个 `*_EMPTY` ⇒ 它读的字段名不在你发送的集合里，或该口已废弃。
**动作：** 不要反推它的信封格式，去 bundle 调用点确认真正被调用的是哪条路径。

## 业务错误 = 授权 oracle（不是失败）

| 响应 | 含义 |
|---|---|
| `401 账号或密码错误` | 凭据错 |
| `500 请使用代理号登录` / `请使用代理账号` | **凭据正确**，只是该账号没有这个角色 |
| `404 page not found` | 路径 / 前缀错 |
| `Token cannot be empty` | 前缀对，缺鉴权 |

逐字比对文案可以省掉一整轮爆破：出现「请使用 X 号登录」= **已通过密码验证**，
剩下的缺口是「角色 / 成员资格」，不是口令。

## JWT 中间件严格度 = 构建指纹

- `token異常` → 某版本
- `Couldn't handle this token: ParseToken`，detail 为空 → 同产品另一构建

`detail` 为空说明在**解析**阶段就失败、连验签都没走到。
`alg:none`、HS256 弱密钥、跨站 token 全灭时，先判定中间件是在解析还是验签阶段拒你，再决定要不要继续换算法 —— 否则会误记成「弱密钥不成立」。

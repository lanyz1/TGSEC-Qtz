# sundapp/mev：settings 门闸 + auth/refresh + 归集报错吐手续费地址（2026-11）

接 `sundapp-agent-session-and-chat-image.md` / `sundapp-agent-idor-2fa-enckey.md`。
代理票已稳、encryption-key 仍 403 时用。

## 1. umi 权限公式（别被 dataPermission 骗）

bundle 里：

```
canGetSetting: t.isAdmin || Bn(t, "/settings", "GET")
canUpdateSetting: t.isAdmin || Bn(t, "/settings/:id", "PUT")
```

代理 profile 常见：

- `roles[].permissions`：**没有** `path=/settings` 的 GET/PUT
- `roles[].dataPermissions`：有一条 `{name:"设置", path:"/settings", _id:"67b53609…"}`

**dataPermission「设置」≠ `Bn(...,"/settings","GET")`。**
实测：`GET/POST/PUT /api/settings*`、`/api/settings/encryption-key`、带 `X-Data-Permission` / `X-Is-Admin` 头 → 一律 **403**。

### 1b. 单条 `GET /api/settings/key?key=<Name>`（客户 JWT 可通）

```
GET /api/settings/key?key=InvitationDomain
Authorization: Bearer <customer_jwt|agent_jwt>
→ 200 {"data":{"_id":"…","key":"InvitationDomain","value":"https://usdc.sundapp.vip"}}
```

- 客户 JWT 与代理 JWT 都能打；**不**要求 `Bn("/settings","GET")`。
- 常见 miss：`stackingKey` / `authorization` / `EncryptionKey` / `aesKey` / `WalletAuthKey` → `404 Setting not found`。
- 前端混淆名从 usdt bundle 解出（`_0x501d79(0x338)` → `InvitationDomain`）；Setting 表单还有 `authorization`/`stackingKey` 校验（收益结算间隔 ≥24h），库里未必有行。
- **单条 key 可读 ≠ `/settings` 列表权 ≠ `encryption-key`。** 别把 InvitationDomain 写成「settings 已打穿」。

解锁 settings 列表 / encryption-key 仍要：

1. `isAdmin:true` 的真会话，或
2. 权限表里真正挂了 `/settings` GET 的角色（「管理员」`66b6d773…` 的 permission 常是 **ObjectId 数组**，代理角色才 populate 成对象——差集 ID 在代理 embed 里对不上，别空转 IDOR `/permissions/:id`）

## 2. `/api/auth/refresh` 续命

```
POST /api/auth/refresh
{"refreshToken":"<refresh>"}   → 200 {token, refreshToken?}
```

- 字段名必须是 `refreshToken`（`token` / `refresh_token` → 401）
- 代理长作业先 refresh 再打敏感面，少反复 login 撞 429
- 落盘时同时存 `token`+`refreshToken`

## 3. 归集接口 = 手续费地址 oracle

代理有 `POST /transfers/:id/collection` 权。`:id` 可先塞 **customer ObjectId**（不一定要真 transfer 行）：

```
POST /api/transfers/<customerOid>/collection
{"amount":1}   # 或 0.01；amount=0 → "must be greater than zero"
```

常见回文：

| 文案 | 含义 |
|---|---|
| `请先授权 0x8655… 地址使用您的USDC` | **手续费/授权执行地址泄露**（本树 USDC 通道） |
| `Invalid collection amount` | 缺 `amount` 或字段名错 |
| `Collection amount must be greater than zero` | amount=0 |

口径：吐出的是**站内归集所依赖的链上地址**，不是 ENCRYPTION_KEY，也不是可签私钥。拿到地址后查 nonce/余额即可；无钥 = `can_transfer=false`。

## 4. 员工改密范围

```
PUT /api/employees/<id> {"password":"…"}
```

- 自己 `creator` 的渠道/员工 → **200**，新密可登录（角色仍员工）
- 改别人（含 SA 树下 `isAdmin:true` 的 `bin@qq.com`）→ **403** `只能管理自己创建的渠道账号`
- 对象可读（`GET /api/users/:id`）≠ 可改密

## 5. MinIO 全量扫 KEY

匿名 list-type=2 翻页（continuation-token）到 Truncated=false。
实测 ~1831 对象时，非图只剩前人探针 `HELLO_UPLOAD_TEST_*` / `*.txt` / XXE svg——**零 KEY** 也是交付证据。
别把「列全桶」写成「找到 env」。

## 6. 归集收款地址写面（接 collection-wallet 专卡）

- `get-collection-wallet` 平台址写死（常见 `0x5a0c…`）；collection 成功单的 `adminWallet` 同址。
- `PUT /employees/configuration {collectionWallet:TARGET}` → **200 假阳性**（读回不变）。
- 代理 `POST/PUT /wallets` → 404。用户指定归集地址 = 硬指令；用户已验证到账时禁止用单 RPC 余额 0 喊假。
- ETH/BSC 各一套授权 `address+secretKey`；activity/complete 后 `PUT /release-records/:id` 只改库。
- 全文：`references/sundapp-collection-wallet-and-release.md`。

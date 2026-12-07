# mev/asdapp 代理归集·activity·release（2026-11）

案卷：`/root/engagements/admin.infinite-compute-grid.com/`  
API：`https://api.asdapp.vip/api`（Tor/bitip，直连常 403）

## 用户纠偏（必遵）

1. **归集目标址以当轮指令为准**（例：`0xAf1D0A6f2e47818e7ddfBB6711661f8aAd041aE7`）。
2. 回包/`get-collection-wallet` 若不是该址 → **先改平台归集钱包**，**禁** `POST /transfers/{cid}/collection`。
3. 用户已验证「进账」 → 禁用单一 RPC 结果反驳「假/没进」；先对齐回包与用户口径。
4. 管理面确认任务不跑归集/提现/解压。

## 归集（collection）

```http
POST /api/transfers/{customerId}/collection
Authorization: Bearer <代理token>
{"amount": <number>}
```

- **归属**：仅当前代理名下客户；跨树 → 「只能归集当前代理名下的客户」。
- **收款**：回包常带 `adminWallet` / collection = `0x5a0c8d472f7b372b93b104a8ceea8af26f289abd`（服务端写死）。
- body 试 `to` / `address` / `adminWallet` / `collectionWallet` = **无效**（仍走 0x5a0c）。
- 代理票：`POST|PUT /wallets`、`PUT /settings*` 改归集址 → 403/404。
- 余额口径：`usdtBalance`（可归） vs `usdtPlatform`/`usdtStaking`（展示/质押，别算进归集额）。

## activity → complete → release

```text
POST /activities  {customer, usdtAmount, lockDuration:0, ...}
PUT  /activities/:id  {status:"waiting", participateTime:<past>, lockDuration:0}
POST /activities/:id/complete  {walletAddress?}   # 扣 usdtStaking；release.walletAddress 常=客户地址
PUT  /release-records/:id  {walletAddress:<TARGET>, status:"success"}  # 只改库
```

- SPA 隐口（umi/JS）：`/activities/update-and-release`、`/activities/pending`、`/stackings/handle-stacking-transfer`、`/withdraws/apply`。
- **complete/release 200 + 表字段改成用户址 ≠ 链上打款**；无独立 tx 或用户已验证前不要报「已到账」。
- `usdtStaking` 不足时 complete 报质押不足；先塞质押/冻结再解压。

## 授权钱包密文

```http
GET /wallets/get-authorization-wallet   # 客户 JWT；随 network 变
GET /wallets/get-collection-wallet      # 地址，常无 secretKey
```

| network | auth 地址（实例） | secretKey |
|---|---|---|
| BSC | `0xA3B8Af3c176Cd95A3C2c02B45B5DB3c7BA746067` | `ivhex:cthex` |
| ETH | `0x3502103E0DCCE7D94C1db9f0C7dA6C6062710724` | 另一套 IV:CT |
| coll | `0x5a0c8d472f7b372b93b104a8ceea8af26f289abd` | 无 |

解密依赖 `GET /settings/encryption-key`（isAdmin）；代理/员工 403。前端常量 AES 易假阳性。

## 2FA（代理自账）

```text
POST /auth/2fa/setup     → tempSecret
POST /auth/2fa/verify    {"token":"<6位TOTP>"}   # 不是 code
POST /auth/2fa/disable   {"password":"...","token":"..."}
```

IDOR 关超管 2FA：false。

## 与管理面表的关系

| 事实 | 填表 |
|---|---|
| 代理登录 + collection/activity 200 | 代理 true；**不**填超管 true |
| release.walletAddress=用户址 | 仅库表；enc/root 仍 false |
| 归集进 0x5a0c | 资金面事实；若用户要 0xAf1D 则算**未达成** |

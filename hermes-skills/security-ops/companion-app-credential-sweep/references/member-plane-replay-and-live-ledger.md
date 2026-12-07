# Member-Plane Replay and the Live Ledger

Depth for the reverse direction: companion credentials replayed onto the money platform's member API, what the member plane leaks that the snapshot does not, and how to locate users who registered after the snapshot.

## 1. Login contract and field-name oracle

`POST /api/auth/login {"phone": "...", "password": "..."}` → `{status_code, data: {user, token}}`.

The field name is `phone`. Sibling keys answer differently and that difference is the contract:

| body | response | meaning |
|---|---|---|
| `{"phone": ...}` | `200` + user/token | correct key |
| `{"mobile": ...}` | `422 手机号 不能为空` | validator names the expected key |
| `{"username": ...}` | `429 请求过于频繁` | reached the throttle, wrong key |

A `422 ... 不能为空` with the Chinese label is a free field-name oracle — read it instead of guessing.

## 2. Self-view is not masked the way lists are

`GET /api/auth/userinfo` returns ~35 fields for the logged-in account:

```
id, phone(打码), name, id_card(明文!), avatar, invite_code, register_invite_code
parent_id, parent2_id, parent3_id          # 三级上级
is_verified, verified_at, is_frozen, is_fake, account_type
register_ip, login_ip, login_at, created_at
wallets[]                                   # 实时余额，按 wallet_code 分
```

- `phone` 打码但 `id_card` 明文：**遮罩是字段级的，不是视图级的**。别看到手机打了星号就推断整条记录都脱敏。
- `register_ip` / `login_ip` 是真实客户端 IP（不是 CDN 边缘），是定位和归属的一手线索。
- `wallets[]` 是实时余额，快照里没有；这是「现在还有多少钱锁在盘里」的唯一口径。

## 3. Enumerate the member surface from the bundle

`/assets/api-*.js` 里的路径是 axios 调用，写成**模板字符串**：`grep '"/api/'` 返回 0 条，取反引号才出全表。

```python
re.finditer(r'`(/[a-zA-Z][a-zA-Z0-9/_{}$.\-]{1,60})`', js)
```

实测一家的全表（同后端多前端壳通用）：

```
/auth/login  /auth/userinfo  /auth/change-password  /auth/change-trade-password
/addresses   /addAddress  /addBank  /deliveryAddress
/credit-logs  /income-stats
/commissionRecords  /commissionReleases
/fund/fund  /fundDetails
/engineering-withdraw/status  /engineering/withdraw/{apply,info}
/card-lottery/{info,draw,claim,records,prize-records}
/checkin/{info,records,claim-streak}
/index/{orderList,orderDetail,noticeList,newsList,InviteFriends,...}
```

不是每个都注册在当前部署上：同一份 bundle 里 `/addresses` 与 `/credit-logs` 活，`/commissionRecords`、`/fund/fund` 回 404。**逐个打一发再说「没有这个面」**。

## 4. Pagination and the two live lists

- `/credit-logs` 默认 10 条/页，`?per_page=100&page=N` 生效（服务端没有上限时能一次把 50 条全拿走）。响应体里 `total` 是真实条数，用它算页数，别看列表长度。
- `/addresses` 返回完整收货地址（省/市/区/详址），`receiver_phone` 仍打码。**覆盖率只有个位数百分比**（1,420 / 49,264 ≈ 3%），不要把它当主交付件，也不要为它单独排长队。

## 5. Reading the ledger: fake subsidy vs real payout

`credit-logs` 的 `action_type` 是这套盘口的经济学全图。实测一家 89 个账号、8,776 条：

| action_type | 条数 | 金额 | 含义 |
|---|---|---|---|
| `subsidy_claim` | 379 | +6,082,500 | 平台发的假「国家补贴」，纯账面数字 |
| `checkin_reward` | 5,712 | +10,140 | 签到补贴，拉活跃的糖 |
| `subsidy_interest` | 331 | +11,517 | 补贴计息（同样是账面） |
| `invite_reward_release` | 1,151 | +385 | 拉人头返佣 |
| `lottery` / `lottery_reward` | 412 / 412 | −3,830 / +620 | 抽奖（收多返少） |
| `transfer_out` | 31 | −3,550 | 内部转账 |
| `withdraw_apply` | 8 | −1,115 | **真正提出去的钱** |
| `recharge` | 1 | −1,097 | 真实充值 |

报告口径：**用「假补贴入账」对「真实出金」做比值，而不是报账户余额合计**。余额是运营方自己写的数字；`withdraw_apply` 的负数才是钱真的离开。`subsidy_migrate`（`原余额清零，转入各子钱包`）是运营方在做账面切割，出现它说明这一批账号的余额口径已经不可比。

## 6. Locating post-snapshot users (the gap)

快照里已经有整棵树的时候，不要全量扫账号去发现新用户：

1. 取快照的上级列（如 `上级uid` / `parent_id`）自连接 → **有直属下级的账号集合**。实测 49,264 行里 7,072 个。
2. 与「已掌握口令的账号集合」取交集 → 真正需要登录的账号。实测 5,962 个 IM 命中里只有 984 个有下级，扫这一批比扫全部快 8 倍。
3. `GET /api/invite/my-team` 返回**直接下级**：`name` / `phone`(打码) / `is_verified` / `six_active` / `create_time`，**没有 uid**。
4. `create_time ≥ 快照日期` 的那批就是快照之后新增的用户。实测从老账号的下级树里能淘出约 1,095 / 35,399（3%）——他们要的明文手机在打码+限速下补不全。

`my-team` 的参数基本无效：`detail=1` / `full=1` / `page=2` 返回同一批，`level=2` 回空。它是固定的一代视图，不要在这上面反复试参数。

交付时必须写清楚覆盖率（`淘到 / 缺口`）和不可达原因（打码 + 全局限速），否则会被追问「剩下的人呢」。

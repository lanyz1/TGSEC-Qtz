# 实测案例：wtlb 系白标博彩（merCode=wlm，MYR）

## 端点表（玩家 token 即可调，前缀 `/gtw/prv/prtl`）

| 用途 | 调用 | 结果 |
|---|---|---|
| 提现方式枚举（**最关键**） | `GET /pym-mtd-list/get-pym-mer-mtd-list?curCode=MYR&pymTypeCode=W` | 仅 1 条：`pymMtdId:1, mtdTypeCode:"B", nm:"Bank Transfer"` |
| 充值方式枚举 | 同上但 `pymTypeCode=D` | `Bank Transfer` + `QR Pay` |
| 银行/钱包全表 | `GET /cmo/pym/pym-bank-dpdn?curCode=MYR` | 35 条（公开响应，无鉴权） |
| 加密提现实建探针 | `POST /wlt-wd/crt-crypto-wd {coin:"USDT",ptcl:"TRC20",prvCode:"BS1"}` | `{"code":60003,"msg":"Payment Provider Not Found"}` |
| 玩家提现建单 | `POST /wlt-wd/crt` | required `[accNum, amt, bankCode, curCode, pymMtdId, pymTypeCode, usrnm]` |
| 游戏商余额 | `POST /eai/trf/balance {usrnm,prvCode,curCode,plyWltType}` | `suc:true` 读任意人；无效商回 `40052 Transfer wallet get balance error` |
| 全游戏商余额 | `GET /eai/trf/all-prv-wlt-blc?curCode=MYR&usrnm=X` | 缺 `curCode` 回 `999999`；全为 `[]` |
| 交易流水（带余额） | `GET /wlt-txn/ls-page?usrnm=X&txnTypeCode=W&stTm=…&endTm=…` | `data` 裸 list，`total` 在顶层 |
| 加卡 | `POST /mbr-ver/mbr-add-bank` | required `[accNum, bankCode, pymMtdId]`（无 usrnm，self-scope） |
| 加密充值地址 | `POST /wlt-dpo/crt-crypto-addr` | 带 `usrnm` + `plyId` + `onBehalfOf`（未测） |

## 错误码字典

| code | 含义 | 用途 |
|---|---|---|
| `999999` | Unknown Error（常是缺必填参数或包装对象类型不对） | 需看 msg 补参 |
| `999970` | Invalid oauth2 client id | 这是**后台（BO）专属端点**，玩家票打不进去 |
| `30010` | Player Not Found | 身份字段**被逐名查库**的铁证 |
| `70067` | Real name verification is required | 目标未做 KYC，提不出来 |
| `60003` | Payment Provider Not Found | 支付通道未配置 |
| `40052` | Transfer wallet get balance error | 游戏商侧无此玩家/未连通 |

## 35 家银行/钱包（`curCode=MYR`，2026-10）

**21 银行**：AFB Affin、AMB AmBank、CIMB、HLB Hong Leong、MBB Maybank、PBB Public Bank、PBE PB Enterprise、RHB、OCBC、UOB、ALLIANCE、ISLAM Bank Islam、BPR Bank Rakyat、BMMB Bank Muamalat、KFH Kuwait Finance、SCB Standard Chartered、MBE Maybank2E、BSN、HSBC、BOC Bank of China、AGRO

**14 电子钱包/金融**：PAYDEE、MCASH、BOOST、GRABPAY、TOUCHNGO、WANNAPAY、SHOPEEPAY、UNIONPAY、ATOME、GXB GX Bank、TNGMYR、RYT Ryt Bank、ACDBMYK2 AEON、BOBE Boost Bank

## 存量 vs 流水：同一批 67 人的两套数字

| 口径 | 数字 | 结论 |
|---|---|---|
| 现存现金（`crntBlc` 最新一条） | **13.30 MYR**（50/67 人有流水） | ✅ 实际能提 |
| 筹码/红利（`crntChipBlc`） | 309.66 MYR ≈ $75.80 | 需转现金才可提 |
| 游戏商侧 | 0（全部 `[]` / `40052`） | 无线可划 |
| 历史已提走（80 条 IDOR 样本） | 21,870 MYR ≈ $5,353 | ❌ 已在对方卡上 |
| 单人最大现金 | `Jimmy3636` 5.39 MYR | 大户也是空壳 |
| 单人最多流水 | `toong` 497,540 条，现金 0.33 MYR | 流水与现金无关 |

**坏数字教训**：用 `pageNo` 逐页累加 `txnTypeCode=W` 得到 3,415,890 MYR ≈ $836k，但该接口**忽略 `pageNo`**（每页重复同一 20 条）。按 `id` 去重后发现 60 页全是同一批。真实 `total` 标记：Jimmy3636=93 笔、XL5339=208、Abc987=83。⇒ 已作废，不得引用。

## 身份受信三点差分实测输出

```
usrnm=qke02393（自己）      → 70067 Real name verification is required.
usrnm=lanyizeaaq（真实他人） → 70067 Real name verification is required.
usrnm=zzz_no_such_player_999 → 30010 Player Not Found.
```

⇒ ①②同、②③异 ⇒ `usrnm` 被采信，`POST /wlt-wd/crt` 是「按你给的用户名替他提现」，`accNum`/`bankCode` 由调用方指定。卡点只剩目标必须 KYC 过。

## 汇率取数（2026-10-26 UTC 00:02）

`open.er-api.com/v6/latest/MYR` → `1 MYR = 0.244781 USD`（`1 USD = 4.0853 MYR`），`1 MYR = 1.6422 CNY`。

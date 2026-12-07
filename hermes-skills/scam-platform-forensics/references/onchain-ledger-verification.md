# 链上核验台账：端点、字段与判定表

用途：把库里的「USDT 金额」和链上真值对撞，判平台是真实盘、假盘，还是纯中转。全部端点免 key。

## TRON（TRC20，最常见）

```
# 余额（sun，6 位小数）
GET https://api.trongrid.io/v1/accounts/{address}
    → data[0].balance ; data[0].trc20[] = [{tokenContract, balance}]

# TRC20 转账列表（分页）
GET https://api.trongrid.io/v1/accounts/{address}/transactions/trc20?limit=200&only_confirmed=true
    → data[] : transaction_id, block_timestamp, from, to, value, type
               token_info.{address,decimals,symbol}

# tronscan 兜底（第一个接口失效时换它）
GET https://apilist.tronscanapi.com/api/token_trc20/transfers
    ?limit=50&start=0&sort=-timestamp&relatedAddress={address}
    → token_transfers[] : transaction_id, from_address, to_address,
                          quant, block_ts, contract_address, tokenInfo.tokenDecimal
```

USDT-TRC20 合约：`TR7NHqjeKQxGTCi8q8ZY4pL8otSzgjLj6t`。`value` / `quant` 要除以 `10**decimals`。

## BSC / EVM（ERC20-BEP20）

免 key 走公开 RPC（`https://bsc-dataseed.binance.org`）+ 原生 JSON-RPC：

```
eth_getBalance(address, 'latest')                            # 原生币，wei
eth_call({to: token, data: '0x70a08231' + addr32}, 'latest')  # balanceOf(address)
eth_call({to: token, data: '0x313ce567'}, 'latest')           # decimals()
```

`addr32` = 地址去掉 `0x` 后左补零到 64 hex。USDT-BEP20：`0x55d398326f99059fF775485246999027B3197955`。

## BTC

```
GET https://mempool.space/api/address/{addr}
    → chain_stats.{funded_txo_sum, spent_txo_sum, tx_count}
```
余额 = `funded_txo_sum − spent_txo_sum`（satoshi）。

## 判定表

| 观测 | 结论 |
|---|---|
| 归集地址 `tx_count = 0` 且余额 0，而库里记了数百万 USDT | **假盘 / 内部演示盘**，台账编造 |
| 每一跳 `NET = 流入 − 流出 ≈ 0` | 纯中转（洗钱链），不是交易所 |
| 同额 1:1 在数分钟内转下一跳 | 同一笔钱过账，不是两笔业务 |
| 钱包余额持续沉淀 | 真实现金池，按余额估规模 |
| 枢纽地址分流到 3+ 出口 | 归集链成立，可交付 |
| 收款地址一夜内连换多次 | 资金迁移，跑路前兆 |

## 记账口径

每个地址一行：`地址 | 笔数 | 流入 | 流出 | NET | 首笔时间 | 末笔时间`。
汇总只需两个数：`总流入` / `总流出`，两者相等就写明「净额 0，纯中转」。

**只统计 `only_confirmed` / 已确认交易**，未确认转账会把结论算飘。
**先判地址是不是真的在被使用**（tx 数），再谈金额——一个从未用过的地址上算出来的任何比例都没有意义。

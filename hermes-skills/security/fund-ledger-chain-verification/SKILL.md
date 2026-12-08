---
name: fund-ledger-chain-verification
aliases: ["说的金额链上对不上", "充值记录去链上查", "钱包地址余额对不对", "报表数字要上链核一遍"]
description: "Use when reported fund figures must be proven on-chain."
version: 1.0.0
tags: [pentest, fund-platform, tron, evm, btc, money-laundering, forensics]
---

# 后台资金账 vs 链上账：先证真伪，再谈金额

拿到资金盘/交易所后台（或它的导出数据）后，**不要直接把业务表里的充值/提现/归集数字写进结论**。同一套后台里，真实收款地址和编造的资金记录可以并存。

## 可直接复制跑的三链复核

```bash
# ── TRON：余额 + TRC20 流水（trongrid；apilist.tronscanapi.com 会回空，别用）──
TR='<T...地址>'
curl -s "https://api.trongrid.io/v1/accounts/$TR" -o /tmp/tr.json
/usr/bin/python3 -c "
import json; d=json.load(open('/tmp/tr.json')); x=(d.get('data') or [{}])[0]
print('TRX=', x.get('balance',0)/1e6)
for t in (x.get('trc20') or []): print('trc20=', t)
"
# TRC20 流水（USDT 合约 TR7NHqjeKQxGTCi8q8ZY4pL8otSzgjLj6t），跟随 meta.fingerprint 翻页
curl -s "https://api.trongrid.io/v1/accounts/$TR/transactions/trc20?limit=200&contract_address=TR7NHqjeKQxGTCi8q8ZY4pL8otSzgjLj6t&only_confirmed=true" -o /tmp/trx.json
/usr/bin/python3 -c "
import json; d=json.load(open('/tmp/trx.json'))
rows=d.get('data') or []
print('n=%d next=%s' % (len(rows), (d.get('meta') or {}).get('fingerprint')))
for x in rows[:5]:
    print(x.get('transaction_id'), x.get('value'), x.get('from'), '->', x.get('to'))
"

# ── EVM：原生余额 + USDT balanceOf（BSC / ETH）──
RPC='https://bsc-dataseed.binance.org'
ADDR='0x<地址>'
USDT='0x55d398326f99059fF775485246999027B3197955'   # ETH 用 0xdAC17F958D2ee523a2206206994597C13D831ec7
curl -s -X POST "$RPC" -H 'Content-Type: application/json' \
  -d "{\"jsonrpc\":\"2.0\",\"id\":1,\"method\":\"eth_getBalance\",\"params\":[\"$ADDR\",\"latest\"]}"
PAD=$(printf '0%.0s' $(seq 1 24))$(echo "${ADDR#0x}" | tr 'A-Z' 'a-z')
curl -s -X POST "$RPC" -H 'Content-Type: application/json' \
  -d "{\"jsonrpc\":\"2.0\",\"id\":1,\"method\":\"eth_call\",\"params\":[{\"to\":\"$USDT\",\"data\":\"0x70a08231$PAD\"},\"latest\"]}"
#   返回 hex，除以 1e18 = USDT 数量

# ── BTC：余额 + 笔数 + 累计收入，一次拿全 ──
curl -s "https://blockchain.info/rawaddr/<btc地址>" -o /tmp/btc.json
/usr/bin/python3 -c "
import json; d=json.load(open('/tmp/btc.json'))
print('final_balance=%s n_tx=%s total_received=%s' % (d.get('final_balance'), d.get('n_tx'), d.get('total_received')))
"

# ── 真伪判据（这一步决定结论）──
#   声称的归集地址：final_balance=0 且 n_tx=0 → 充值/提现/归集记录全为库编
#   此时必须撤回「资金中转盘」，改判「纯数据假盘/演示盘」
```

## 步骤

1. **先读操作日志，不读业务表。** 后台的 `operation-logs` / `audit-logs` 接口常可读（`?page=N&per_page=50`），价值高于 users/orders：
   - `system_configs/update` 记录配置项的 **old/new 值** → 收款地址、支付密钥、各功能开关、手续费。这是拿真实地址最快的一手来源。
   - `admins/update` 的 `fields` 数组直接说明动过哪些列；含 `password` 就是「这个账号改过别人的密码」，比猜口令有用。
   - `wallets/adjust` 的 `note` 字段会留下其它攻击者的活动（`pentest-…`、`…loop mint`、`restore original balance`）。
2. **拿到地址立刻上链复核，不要先算总额。**
   - TRON：`https://api.trongrid.io/v1/accounts/<addr>` 取 TRX/USDT 余额；`https://api.trongrid.io/v1/accounts/<addr>/transactions/trc20?limit=200&contract_address=TR7NHqjeKQxGTCi8q8ZY4pL8otSzgjLj6t&only_confirmed=true` 取流水（跟随 `meta.fingerprint` 翻页）。**`apilist.tronscanapi.com/api/account` 这类端点会返回空，换 trongrid。**
   - EVM：公共 RPC 打 `eth_getBalance`；USDT 余额用 `eth_call` + `balanceOf`，selector `0x70a08231` + 地址左补零到 64 位。BSC 的 USDT 合约 `0x55d398326f99059fF775485246999027B3197955`，以太坊是 `0xdAC17F958D2ee523a2206206994597C13D831ec7`。
   - BTC：`https://blockchain.info/rawaddr/<addr>` 一次给余额 + 笔数 + 累计收入。
3. **真伪判据（这一步决定结论，不能省）。** 若后台声称的归集地址链上 **余额 0 且交易 0 笔**，那么该盘的充值/提现/归集记录**全部是数据库编的**，没有真实资金流。此时必须撤回「资金中转盘」一类判断，改判「纯数据假盘/演示盘」，并明确写出此前基于后台数字得出的金额全部作废。
4. **追一跳看结构，不要只看总额。** 从控制地址的 trc20 历史取 counterparty，逐跳展开。**每一跳都是净额 0、收进来几分钟内按原额转出 = 层级化洗钱网络的结构特征**；把每一跳的 top sources / top destinations 记账，比总金额更能说明运营方结构。
5. **换地址时间线 = 跑路前兆。** `system_configs/update` 里 `offline_deposit_addresses` 一晚改多次，配合公告里的「开放提现」日期，就能锁定资金迁移窗口。

## Pitfalls

- **后台的「归集 N 笔 / X USDT」是业务表统计，不是链上转账数。** 两者必须分别核对；把业务表数字当链上事实写进报告是最容易被推翻的一类结论。
- **长 dump 脚本不要接 `| head`。** SIGPIPE 会在脚本落盘前把它杀掉：实测跑完上百笔交易、屏幕上有输出，JSON 文件却没生成。重定向到日志文件再读。
- **数值被终端遮蔽（`[PWD].89`）时不要口算。** 把精确值写进文件再 `read_file`，或分两次输出整数部分和小数部分。
- **中文 JSON 先 `json.loads` 再匹配文案**，直接 `"账户错误" in r.text` 在中文化 `\uXXXX` 序列化下恒为 False。
- **稳定币合约地址写死在一个常量里**，链选错（BSC 打以太坊合约）会安静地回 0 余额，看起来像「地址没钱」。

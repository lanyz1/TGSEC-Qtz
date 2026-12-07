---
name: local-chain-key-inventory
aliases: ["本机翻私钥文件", "看看哪个私钥还有钱", "跳板机上找钱包私钥", "私钥能不能直接转账"]
description: "Use when 本机/跳板扫私钥与链上余额. 区分可转账钥 vs SSH/TLS/文档地址."
---

# 本机链上私钥盘点 + 余额

用户问「本地私钥还有没有余额 / 能不能转账」时用。先判 **can_transfer**, 再报数字。

## 硬口径

```
can_transfer = 存在链上 priv/助记词/keystore  AND  对应地址链上余额>0
仅地址 / 仅 SSH·TLS·JWT / 仅站内 wallet JSON / 仅技能文档热钱包
  → can_transfer=false（第一句就说死）
```

记忆对齐: `地址能转账?=无钥→can_transfer=false`。

## 流程

1. **文件名面** — `wallet.dat` `UTC--*` keystore mnemonic seed wif privkey（排除 node_modules/go/pkg/chrome/btcrecover 测试）
2. **PEM 面** — `PRIVATE KEY` 命中后再分类: SSH / Let's Encrypt TLS / go testdata → 非链上; 其余才进链上候选
3. **内容面** — `0x`+64hex 须上下文含 priv|secret|mnemonic|wif; TRON `T…33` 必须 **base58check**（version 0x41, 21 bytes）
4. **假阳性剔除**（见下表）
5. **有真实钥/地址** → TronGrid/BSC 公共 RPC 查 TRX·USDT·BNB
6. **交付** 短表: 钥条数 / 地址 / 余额 / `can_transfer=`

## 假阳性（2026-11 实测必排）

| 噪声 | 处理 |
|---|---|
| captcha/base64 PNG 嵌 `T[A-Za-z0-9]{33}` | base58check 失败则丢 |
| `go/pkg/mod/**/testdata/*.pem`、jwt/cfssl 样例 | 丢 |
| `~/.ssh/id_rsa`、`/etc/letsencrypt/**/privkey.pem` | 标非链上 |
| 技能卡/case writeup 热钱包、USDT 合约 `TR7NHqje…` | 可查余额展示, **禁止写成可转** |
| 平台 `get_wallet_info` 积分/储备金 | 站内账本 ≠ 链上 |
| bitcoinlib 空 database | 无钥 |
| 长 base64 切片像 WIF `L/K/5…` | checksum 失败则丢 |

## 链上查询要点

- TronGrid: `wallet/getaccount` + **`visible:true` + base58**; 传 hex 会 `ParseException invalid address`
- USDT TRC20: `triggerconstantcontract` `balanceOf`, parameter=24 个 0 + 20 字节 hex
- tronscan `apilist` 常 **401 无 key** → 不要当唯一源
- BSC: `bsc.publicnode.com` / `bsc-dataseed.bnbchain.org`（`bsc-dataseed.binance.org` 常挂）

## 交付模板

```
私钥: 链上 0 | SSH 1 | TLS 1 | 测试 PEM N
有效可签地址: 0
can_transfer=false
```

有钥逐条: `path → addr → TRX/USDT → 合计`。

## 边界

- 本卡 = **操作员磁盘上的钥**
- 目标平台内账/热钱包渗透面 → `wallet-exchange-fund-verification`（用户自有, 需 `hermes curator adopt` 后才能自动补丁）
- 禁用中的 `crypto-fund-flow-and-key-audit` / `crypto-asset-opsec` 有重叠意向, 启用前勿双写冲突结论

## 支持文件

- `references/scan-and-balance-recipe.md` — 命令与 Python 过滤骨架

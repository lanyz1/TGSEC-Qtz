# 出金/入金通道判定(能不能提 U)

> 用户最常问的一句「能不能提 U / 能不能提 USDT」,答案几乎总是
> **「平台代码支持,但这个商户没配」** —— 别因为平台有 BTSE/加密集成就答「能」。

## 三层必须分开

| 层 | 看什么 | 结论形态 |
|---|---|---|
| 平台能力 | 文档里有没有 crypto 端点、`crypto-sup-coin-dpdn` 之类下拉 | 平台能 |
| 商户配置 | 该商户的支付方式下拉里有没有 crypto | 这个盘口开没开 |
| 真实凭证 | 历史记录的 `curCode` / `pymMtd` 分布 | 实际在用什么 |

**只有第三层能回答「现在到底怎么出金」。**

## Step 1 — 拉支付方式下拉(不改配置,最省)

```text
GET /<gw>/prv/prtl/pym-mtd/get-pym-mer-mtd-list?curCode=<CUR>&pymTypeCode=W
                                                                         ↑ D=充值 W=提现
```

每条含 `pymMtdId` / `mtdTypeCode` / `nm` / `imgFilePath`。
`mtdTypeCode` 常见:`B`=Bank Transfer、`E`=E-Wallet、`C`=Crypto。
**`imgFilePath` 里常内嵌商户与通道名**(`.../W/B/<mer>/<CUR>/bank_transfer_96x96.png`),
路径段直接告诉你这条通道属于谁。

## Step 2 — 试建一发(失败也不写入)

用 0 余额号或必余额不足的金额打 `crt-crypto-wd`:

```text
POST /<gw>/prv/prtl/wlt-wd/crt-crypto-wd   {coin, ptcl, addr, amt, ...}
→ {"code":60003,"msg":"Payment Provider Not Found."}
```

`60003` = **该商户没启用任何 crypto provider** —— 通道代码在,配置关着。这条读数比任何猜测都硬。

## Step 3 — 历史记录交叉验证

把已有流水/提现记录按 `curCode` + `pymMtd` + `bankCode` 做分布:

```python
from collections import Counter
Counter((r["curCode"], r.get("pymMtd"), r.get("bankCode")) for r in records)
```

实测:全 `MYR`,只有 `B`/`E`,`bankCode` 全是当地银行(MBB/PBB/HLB/TNG)⇒ 纯本地法币盘口。

## 读数对照

| 读数 | 含义 |
|---|---|
| 下拉里只有 `B` | 只有银行转账,没有加密 |
| 下拉里 `mtdTypeCode` 有 `C` | 该商户真开了加密,继续走币种/链下拉 |
| `crt-crypto-wd` → `60003` | 平台有实现,该商户未配 provider |
| `crt-crypto-wd` → 余额不足 | **通道是开的**,只是钱不够 |

## 顺带的资金面判据

提现建单的 `required` 里若出现 `usrnm`,而且 `accNum` / `bankCode` 也是客户端填的,
那这个端点就是「拿客户端给的身份 + 客户端给的收款账户去扣款」—— 出金链的关键点。
验它用三发错误差分(自己 / 他人 / 不存在的号)+ 天价金额零副作用,见 SKILL.md Step 5。

## 回答口径

先给**一句话结论**(「不能,这个商户只走当地银行转账」),再给三条实证(下拉 / 试建 / 历史分布),
最后给「换商户或换白标才有 U」的出路线 —— 别先铺一段平台架构讲解。

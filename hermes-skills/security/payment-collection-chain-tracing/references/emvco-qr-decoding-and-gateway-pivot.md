# 收银台二维码解码：证明钱的真实去向

## 触发

资金盘/白标盘前台标着「微信支付 / 支付宝 / 数字人民币」，但下单后跳到第三方
收银台，页面里内联了 `qr_value` / `codePayUrl` / `payUrl` 之类字段。

## 为什么要解

渠道名写的是国内三家，实际收款主体可能在境外。解 EMVCo TLV 能直接拿出
货币、国家、商户名、城市——这是资金链硬证据，比截图强得多。

## EMVCo Merchant-Presented QR 关键 TLV

| tag | 含义 |
|---|---|
| 00 | Payload Format Indicator |
| 01 | Point of Initiation（11=静态 12=动态）|
| 26–51 | 各 scheme 商户账户信息（含 GUID + 子 TLV）|
| 52 | Merchant Category Code |
| 53 | **Transaction Currency**（ISO 4217 数字码）|
| 54 | Transaction Amount |
| 58 | **Country Code**（ISO 3166 alpha-2）|
| 59 | **Merchant Name** |
| 60 | **Merchant City** |
| 63 | CRC |

解析：2 字节 tag + 2 字节长度 + 该长度的 value，循环到底。

```python
def tlv(s):
    i, out = 0, {}
    while i + 4 <= len(s):
        tag, ln = s[i:i+2], int(s[i+2:i+4])
        out[tag] = s[i+4:i+4+ln]
        i += 4 + ln
    return out
```

## 实测判读（2026-11，某「微信支付」渠道）

```
5303 4602       → 货币 460 = MYR（马来西亚林吉特）
5802 MY         → 国家 马来西亚
5910 BINA CARGO → 商户名
6002 MY         → 商户城市
```

对照：人民币应为 `53156 156`（156 = CNY），国家 `CN`。
→ 标着「微信」的渠道实为**马来西亚 DuitNow QR**，钱没进国内通道。

常用 ISO 4217：156=CNY 460=MYR 764=THB 704=VND 702=SGD 344=HKD 840=USD。

## 能推出什么

- 渠道命名与收款地不符 ⇒ 跨境收款/洗钱路径的直接证据
- 商户名 + 城市 ⇒ 可反查境外收单主体
- `order_no` 形如 `JC1108153600008011866`（前缀+日期+时间+序列）⇒ 可预测，
  但换单号查询通常要 UUID，别在枚举上耗（见下）

## 配套的三个止损点（别重复踩）

1. 收银台详情接口若只认 UUID，`order_no` 传进去返回「无此订单」→ IDOR 死。
2. `/api/Cashier/{uuid}/{任意}` 常被路由兑底成同一个页面 → 别当成新端点。
3. 前台 `/notify`、`/local/InnerPayIn/*` 这类「回调/内充」接口，若传空 body、
   单字段、全字段报错完全相同 ⇒ **接口根本不读 body，是空壳**，立即停，
   不要换大小写/嵌套/query 再试一轮。

## 从收银台反打管理面（同一条链的延伸）

前台充值接口（如 `POST /api/payment/recharge {amount, paytype}`）先 `payList`
拿渠道，每个渠道的 `pay_url` 指向不同第三方支付网关。这些网关往往同时挂着
`/admin/` 和 `/merchant/` 两套面板，且源站无 CDN——比资金盘本身好打。
从渠道列表里把网关域名全抽出来，逐个摸管理面，是本类目标最短的提权路径。

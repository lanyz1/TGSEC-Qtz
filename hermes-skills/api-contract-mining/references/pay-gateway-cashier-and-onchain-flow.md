# 支付网关 → 收银台 → USDT 订单 API → 链上归集

实测：2026-10，48.VIP 系白标（ASP.NET Core 主站 + 独立支付网关 SaaS + USDT 收银台）。

## 1. 网关入口与参数族

```
https://<gateway>/mPG/?companystyle=pay&uid=<32位hex>&payid=<数字>&businessname=<5位>&mimoney=30.00&mamoney=1000000&s_amount=100
https://<gateway>/mU2/?...&payid=<数字>
```

- `/mPG/` 与 `/mU2/` 本身 **302 / content-length 0**，页面层零回显 —— 不要在这里测金额篡改，
  没有可比对的响应体。
- 收益全在 `Location`：必须 `curl -i` 或关掉 follow，把跳转链拉出来。
- 商户号（`businessname`）抽样 20180..20260 步长 5，三个返回 302，其余同样 302 —— 说明该参数
  不参与路由分支判定，不值得全量枚举。

## 2. 收银台两种形态

| 形态 | Location | 取数方式 |
|---|---|---|
| 站点 A | `https://<cashier>/pay?payInfo=<urlencoded base64>` | AES 解密 |
| 站点 B | `https://<cashier>/pay/<32位hex>` | 直接打 `/api/v1/pay/<token>` |

### payInfo 解密

AES-CBC + PKCS7，key/iv 来自同族前端的 bundle（KEY 复用率极高）。
判据：`len(cipher) % 16 == 0`（实测 256 字节）⇒ 一次解成 JSON。

### 收银台 SPA 的真实工作

页面 JS 只有一句关键：`fetch("/api/v1/pay/" + token)`。直接打这个 API：

```json
{"amount_cny": 100.00, "amount_usdt": 14.75,
 "address": "TUudvwYzkMXCkqxfuW3asptrvwgViQgt6R",
 "merchant_id": 6, "status": "pending",
 "client_ip": "203.0.113.155",
 "client_region": "美国 加州 洛杉矶",
 "client_order_id": "pay5084973491818964152",
 "pf_order_id": "D2026102914544410bca4f9", "id": 3247}
```

**零鉴权吐出客户真实 IP + IP 归属地 + 收款地址**，这是支付类目标里性价比最高的一击。
每一条分享出去的支付链接都等于公开这些字段。

## 3. token 可枚举性判定（写完一次就停）

32 位 hex 看起来像 md5，候选：`client_order_id` / `pf_order_id` / `id` / `merchant_id+order` /
`md5(str(id))` / 带盐变体。全灭 ⇒ 服务端用不可预测盐 ⇒ 报告写「不可枚举」，
**不要开跑范围爆破**，几百笔无差异就是浪费余额。

## 4. FastAPI 契约用空 body 拿全

```
POST /api/v1/orders  {}  →
{"detail":[{"loc":["body","app_key"],"type":"missing"},
           {"loc":["body","client_order_id"],"type":"missing"},
           {"loc":["body","notice_url"],"type":"missing"},
           {"loc":["body","redirect_url"],"type":"missing"},
           {"loc":["body","sign"],"type":"missing"}]}
```

一次拿全必填字段，末尾常带一个 `sign` = 签名门。
`notice_url` 商户可控 ⇒ 回调地址是 **SSRF 原语**，只差一个合法 `app_key`。

`GET /api/v1/merchant/{1..10,100}` 枚举：全部 `403 这个后台只允许指定 IP 访问`
⇒ 路径存在、IP 白名单在。**10 种转发头全废（见主卡）就不要再加变体**。

## 5. 链上：TRC20 全量流水 + 归集拓扑

```python
BASE = "https://api.trongrid.io/v1/accounts/{}/transactions/trc20"
url = BASE.format(addr) + "?limit=200&only_confirmed=true"
rows, fp = [], None
while True:
    r = requests.get(url + (f"&fingerprint={fp}" if fp else ""), timeout=30).json()
    rows += r.get("data", [])
    fp = r.get("meta", {}).get("fingerprint")
    if not fp: break

TO = lambda t: t["to"] == addr
val = lambda t: int(t["value"]) / 10 ** int(t.get("token_info", {}).get("decimals", 6))
inflow  = sum(val(t) for t in rows if TO(t))
outflow = sum(val(t) for t in rows if t["from"] == addr)
```

**decimals 坑**：`/v1/accounts/{addr}` 返回的 `trc20` 数组 value 是未缩放的原始整数。
不除 `10**decimals` 会得到 `135800000000000.0`，直接当余额会误判成「巨额热钱包」。

实测（单地址 18 个月）：2,200 笔 / 11 次分页 / <30s。

```
2025-05-04 ~ 2026-10-28    18 个月
流入 448,715.18 USDT  (1,253 笔)
流出 432,837.12 USDT  (947 笔)
净留存 ≈ 15,878 USDT
```

### 归集拓扑（按对方地址 Counter 聚合）

```
用户充值 → 收款钱包(TJ2SpWHGB4... / TUudvwYzkMX...)
        → 归集(THLPVZSU / TCDQbUQQCT / TCWFnSz3 / TLXjZAJB)
        → 提现出款(TEUj86WY51 / TRPHkfYEkf / TPe82XAw)
```

- 流入 Top1 单地址 `103,001 USDT / 58 笔` = 批发型充值商/代收。
- **多地址池识别**：两个收款地址之间存在互转 ⇒ 同一运营方地址池。
  拿新地址最快的途径是**订单/配置类接口返回的 `address` 字段**，不是从一个地址顺链跳。
- 归集目标余额接近 0 ⇒ 资金已抽离或走托管账户，把「已出金」写进报告，不要猜去向。

## 6. 已经判死的面（写进报告，别重试）

| 面 | 判据 |
|---|---|
| 商户后台 | 10 种 IP 转发头全 403，同一文案 |
| token 枚举 | md5 候选全灭，无盐推测 |
| `/mPG/` 金额篡改 | 302 / 0 字节，无响应体可比对 |
| 商户号遍历 | 20180..20260 全 302，无分支 |

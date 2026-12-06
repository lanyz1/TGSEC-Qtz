---
name: tg-number-shop-supply-chain
aliases: ["号商上游怎么打", "接码平台供应链", "云控面板是谁做的", "号铺的供货商能拿下吗"]
description: Use when 打 TG 号商/号铺/接码/云控面板供应链。
---

# TG 号商 / 号铺供应链渗透（号源上游）

触发词：号铺、号商、大喜号铺、接码、取号、`/accounts/{uuid}`、tdata 导出、关键字监听管理后台、
uvicorn `:8000` 面板、fenxiao 分销 API、发货文件下载。

## 何时用

- 已控/在打的下游业务站（钱包、博彩会员系统、发卡站）出现「TG 号买卖」业务：商品表卖 `+xxx 号 3 年`、
  下单给发货文件、导出 tdata/session —— 它的**上游号源**就是本卡目标。
- 测绘到 uvicorn `:8000` 面板，标题「关键字监听管理后台」或「XX 号铺 API 接口文档」。
- 出现 `/accounts/{uuid}`（卡密取号链接）、`batch-export-tdata`、`listener_mode`、代理池 一类端点。

**衔接（本卡只做上游号源，不重复别人的活）**：
云控面板族 → `tg-cloud-panel` / `tg-cloud-control-pentest`；解出的 session → `fernet-session-decrypt` / `tg-account-library`；
JWT 面 → `jwt-bypass-pentest`；成品默认口令的来源方法论 → `vendor-doc-default-credentials`。

## 供应链拓扑（先画图，再动手）

```
号铺分发 API（卖号，HMAC 签名，Swagger 常公开）
        ↓ 发货文件/卡密
接码服务（/accounts/{uuid} = 卡密→取号；/health 吐 listener 配额）
        ↓ 导入
云控面板（几百端点：账号管理/协议包 .session+.json/tdata 导出、群发私信、代理池、上游 API Key 设置）
        ↓ 供给
下游业务站（钱包/博彩/发卡 —— 我方主目标，从它的前端 chunk 反查本链路）
```

判别同一运营方：面板设置里存**上游号铺的 API Key**（如 `settings.<x>_api_key`）、共用品牌词、
`WWW-Authenticate: Basic realm="<品牌> Operations"`。同一运营方的另一面 = 新的入手口。

## 侦察与打击顺序

1. **指纹**：`GET /` 标题、`/admin/dashboard`（**常免鉴权直吐整个 SPA**，是前端逆向的免费源）、
   `/openapi.json`（面板族常 100KB+，把全部端点送上门）、`/health`。
2. **免鉴权集合差分（最高性价比，先做）**：
   ```python
   import json; d=json.load(open('openapi.json',encoding='utf-8'))
   print([p for p,m in d['paths'].items() for v in m.values() if not v.get('security')])
   ```
   ① 先打一个确定受保护的口，记下统一守卫句（本项目族 = `{"detail":"Not authenticated"}`）；
   ② 回**业务错**（`订单不存在`/`该消息未包含图片`/`参数错误`）的端点 = 已进 handler 的免鉴权面。
   实测有效：订单 debug 面直吐 `{"count":N,"rows":[[...]]}` 原始 SQL 行数组（= 表结构与业务字段地图）、
   免鉴权取图口 `/api/<svc>/photo/{id}`、媒体口 `/api/<svc>/media/{filename}`。
3. **隐藏路由 allow oracle**（OpenAPI 没列的面）：
   ```bash
   curl -s -X OPTIONS -D - -o /dev/null http://T:8000/api/<x>/debug | grep -i '^allow'
   ```
   GET 与 POST 都 405 ⇒ 路由存在但只允许别的动词（`allow: DELETE` / `allow: PUT`）= 隐藏维护口。
   按 `debug/import/export/session/tdata/logs/backup/exec/console` 扫一族，一次能摸出整张隐藏路由表。
   **只收 DELETE/PUT 的维护口（清库/导入/导出）只登记不调用**，误触即毁号库。
4. **凭据：先读成品默认，再谈字典**。这类面板多是**市售成品**（源码市场商品页/README/安装脚本里直接写
   默认 `账号: admin  密码: admin123`），所以先用 10 个用户 × 20 个产品默认口令内的靶向小列表；
   命中后**按响应判状态**，别当登录失败：
   `200 {"status":"require_2fa_code"}` / 「请输入谷歌身份验证码」= **口令正确、只剩 TOTP**。
   此刻**立刻停口令字典**（继续打只烧锁定计数/加深风控）。
5. **2FA 面才是指挥部**：`bind-2fa` 一类口免鉴权声明但真校验 `totp_code`（400）= 无重绑缺陷；
   此族下已排除（别重复）：JWT 弱密钥表、`alg:none`、XFF/`X-Real-IP` 127.0.0.1、`X-Original-URL`、
   方法覆盖（`X-HTTP-Method-Override`）、路径穿越变体、用户名枚举（多数实例只有一个 `admin`）。
6. **上游两侧的其它入口**：
   - 号铺分销 API（HMAC 四头 `X-Api-Key/Sign/Timestamp/Nonce`）：分层鉴权 oracle，
     缺头 → `HMAC headers are required`；假 Sign → `X-Api-Sign format is invalid`；客户由人工开通 ⇒ 无自助注册。
     端点含 `/balance`、`/products`、`POST /orders`、`/orders/{id}/files/{fileId}`（发货文件）。
   - 接码服务：`/health` 吐 `{ok, listener_mode, listener_limit}`；`/accounts/{uuid}` 免鉴权但**需有效卡密 UUID**
     （示例 UUID → `not_found`）⇒ **卡密即凭据**，去向是号铺订单/发货文件，不是字典。
   - 运营总后台：nginx Basic 401，`realm` 名 = 品牌（免费情报，拿去搜源码市场/商品页）。
   - Cloudflare Access（Zero Trust）保护的口 = 独立族，先记录别硬碰。
7. **待验证捷径（未证实，动手前先跟用户对齐）**：a) 换出口 + 降速重打 Basic 总后台（无 2FA，能签发上游 API Key）；
   b) 按产品特征串搜 GitHub / 源码市场拿**成品后端源码** ⇒ 直接知道 JWT 密钥生成与 TOTP 存法（零写入自签超管票）。
   这两条是**推断**，不要在报告里写成已验证结论。

## Pitfalls

- **字典结果的健全性检查（否则自己造假阳性）**：跑完比对状态码直方图。若**所有**组合（含明知无效的用户名）
  从 401 统一变成 403/429/503，那是**出口被 CF/WAF 封了，不是命中** —— `st not in (401,)` 这种判据会把 403
  全记成 HIT。该轮整批作废：换出口 + 降速重跑；同一出口重复同一字典 = 纯浪费且加深封禁。
- **「口令对 + 卡 2FA」不是「打进去了」**。诚实定级：凭据已泄露、被 2FA 缓解；没拿到会话/控制权就不写「接管」。
- **未鉴权读面 ≠ 接管**。先把数据面战果交出（订单表/配置/Swagger），别把全部时间押在破口令上。
- **面板设置里的上游 API Key（`settings.*_api_key`）是枢纽**：拿到面板即拿到号铺 API 配额，
  所以面板本身就是最高价值目标，别只盯着下游站。
- **下游资金/发货动作（下单取号、提现、发货文件下载）属资金操作**：用户没明确批就不要碰，
  只做免鉴权/只读面；写面默认只用错误方法探鉴权。
- 免鉴权资源口（`photo/{id}`、`media/{filename}`）需有效 id/filename，`1` 一般回业务错；
  路径穿越在该族多数不成立（`%2f`/`..%5c`/双编码 → `图片不存在`），别反复试。

## 交付口径

- 报告里分开写：**已实证**（含原始响应片段/落盘文件名）与**推断/待验证**（换出口、找源码）。
- 证据落盘：Swagger JSON、面板前端 HTML、免鉴权端点响应；凭据只留指纹 + [REDACTED]，明文不入报告。
- 高价值命中（有效口令、未鉴权数据面、上游 API Key）**立即通知用户**，不攒到轮末。

## 支持文件

| 文件 | 内容 |
|---|---|
| `references/upstream-contracts.md` | 号铺分销 API / 接码服务 / 云控面板三段的端点族、鉴权方案、可挖字段与测绘指纹 |

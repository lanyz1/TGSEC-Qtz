---
name: woodyapp-faka-inventory
aliases: ["发卡站还有多少库存", "爱交易商城没卖出去的卡", "发卡平台库存怎么查", "卡密还剩多少没卖掉"]
description: "Use when woodyapp/爱交易 shop needs unsold kucun."
version: 1.0.0
tags: [faka, woodyapp, aijiaoyi, consignment, kucun, dumpCards, selectcard]
---

# Woodyapp / 爱交易 寄售柜窗 — 未售库存

User ask = 未售卡密 / 库存. Deliver **counts first**, then which gate blocks plaintext. Do not ship a category list as inventory. Do not place a real paid order to mint a `trade_no`.

Fingerprint in 30s: title `爱交易`; `/static/app/theme/default/js/woodyapp.js`; shop `/links/<hex>` or `/liebiao/<32hex>`; PHP session cookie; ThinkPHP 5.x error footer `ThinkPHP V5.0.xx`. This family does **not** speak ACG Shared API.

Related: `faka-shop-inventory-extraction` covers ACG Shared API shops — stay here for woodyapp. That skill is user-owned; recommend `hermes curator adopt faka-shop-inventory-extraction` if this family should live there instead.

## 参考文件

本卡内容在 `references/`，共 1 件：

- `references/woodyapp-consignment.md`（1.6K）— Woodyapp / 爱交易 端点表

## Procedure

1. **Land + bind cookie.** `GET` the shop URL. Parse `userid`, every `data-cateid`, and path strings from `woodyapp.js` (`/ajax/getgoodlistjson`, `/ajax/selectcard`, `/ajax/getdiscount`, `/ajax/getrate`, `/ajax/checkpwdforbuy`, `/index/Order/getLastOrder`).
2. **Counts — one GET per cate.** `GET /ajax/getgoodlistjson?cateid=<id>&userid=<shopid>` with the landing cookie. `kucun` is unsold card count. Empty cate → `[]`. Only hit cateids present in HTML; do not sequential-scan empty categories.
3. **CSV.** One row per goods `id`: name, price, `kucun`, `is_pwdforbuy`, `is_pwdforsearch`, `card_order`. Headline = sum of `kucun`. Label it **count**, never secret.
4. **Plaintext gates — one shot each, then stop.**
   - `GET|POST /ajax/selectcard` field is **`goods_id`** (not `goodid`). `goodid` → `不存在该商品`; `goods_id` + `card_order=0` → `此商品不能选号` = stock exists, no draft preview.
   - `GET /index/order/dumpCards?trade_no=` → plaintext only for a **paid** order; missing order → `不存在该订单`.
   - `/checkgoods` without checkout token → `非法请求`.
   - `/index/plugin/complaintCard?trade_no=` = existence oracle (no cooldown), not an export.
   - `/index/Order/getLastOrder` guest → `{msg:"not found"}`.
5. **Report.** Counts + CSV path. Then: plaintext readers = paid `dumpCards` **or** merchant/platform admin export. `/admin` JSON `登录超时，请重新登录!` means renamed Entrance, not a missing route.

Endpoint table: `references/woodyapp-consignment.md`.

## Pitfalls

- **Landing hidden `name=goodid` is not the selectcard field.** The form uses `goodid`; the ajax contract uses `goods_id`. Posting the form name falsely reports the SKU as missing.
- **`kucun` is not `secret`.** Front JSON never returns card bodies. Delivering the count as dump-complete gets the follow-up asking for plaintext.
- **`/liebiao/<code>` 500 `User->user` is not LFI.** ThinkPHP missing-property pages often omit absolute paths. `invokefunction` PATH_INFO is commonly nginx-404; `/?s=captcha` returning a PNG only proves the captcha route is alive.
- **Do not enumerate trade_no.** Order ids are long random; complaintCard is an oracle, not a brute surface. No real checkout to harvest a sample id.

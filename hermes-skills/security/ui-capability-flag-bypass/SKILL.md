---
name: ui-capability-flag-bypass
aliases: ["列表说能编辑我改不了", "接口说能删结果删不掉", "前端权限标志能骗过去吗", "重放那个写接口试试"]
description: "Use when list APIs return can_* flags; replay the write."
tags: [business-logic, authorization, ui-flag, can-join, gate-bypass, member-platform, tenant-sweep]
version: 1.0.0
---

# UI 能力标志位 ≠ 服务端门禁

浏览/搜索类接口返回的 `can_join` / `can_buy` / `can_claim` / `can_apply` / `is_eligible` /
`enabled` / `locked`，**绝大多数是给前端渲染用的提示位**，写接口根本不读它。
把这种布尔位当成鉴权结论，会直接把一条活路判死。

门禁在三个不同的地方，必须分开测：

| 位置 | 表现 | 能否绕 |
|---|---|---|
| 列表序列化器（模型 accessor / Resource） | `can_join:false`、按钮置灰 | 能 —— 它只影响渲染 |
| 写处理器内的按对象判断 | `422 至少需要 7 爱心值`、`409 已满员` | 按维度区分，逐维测 |
| 中间件 / 策略层（Policy、Gate） | `403` + 无业务文案 | 通常真锁 |

判据：**回复体带业务文案的拒绝（422/409）是写处理器的门禁；回复体只有状态码的 403 才是中间件。**

## 标准动作

1. `GET` 列表接口，存下**原始标识符**：`join_code` / `invite_code` / `sku` / `coupon_id` /
   `team_id` / `product_id`。标识符不是页面上显示的那个 id —— 常常是另一个短码。
2. **无视 `can_*:false`**，直接对写接口重放这个标识符。
3. 按错误梯子分类，不要一失败就结案：
   - `200` → 进了
   - `422` + 业务文案 → 这道门在，文案就是规则说明书
   - `409` → 容量/状态门（满员、已领取）
   - `403` → 真鉴权，换面
4. **扫维度**。同一接口在不同 `product_id` / `tenant_id` / `plan` / `region` 下规则可以完全不同。
   一个产品 422 不代表全平台锁死 —— 必须把维度跑满。

```python
# 维度扫描骨架：同一个写接口，按产品/租户逐个重放
for dim in dimensions:                       # product_id / tenant_id / plan
    body = {"team_id": code, "product_id": dim}
    r = s.post(base + "/v3/teams/join", json=body, headers=xsrf)
    verdict[(dim, r.status_code)] = r.text[:120]   # 文案要留，它就是规则
    if r.status_code == 429: time.sleep(2.0)       # 写接口常无独立限流，慢一点
```

## 实测（2026-11，会员社区平台 654 社区 / 145 队）

```
GET  /v3/teams/browse              -> 每队带 can_join: true/false
POST /v3/teams/join {"team_id":"<6位 join_code>"} + Sanctum XSRF
  can_join:false 的队   -> 200 加入成功        ← 标志位完全不被复查
  产品 5 的队           -> 422 "至少需要 7 爱心值"
  产品 1 的队           -> 200 加入成功        ← 零门槛产品
  满员队                -> 409 "团队已满员"
```

按维度扫完后一口气加入 **19 个队**，其中包含 7 个 `can_join:false` 与 9 个 7 爱心值门槛队
（产品 1 无门槛）。详情拉完得 44 个唯一姓名，**17 个是活动库外的新人**，1 个全新 uid。

三个可搬运结论：

1. `can_join:false` 只是 UI 标志，按短码硬 POST 直接进。
2. 门禁按产品维度分，一个 422 就把整条线判死是误判。
3. `422` / `409` 的文案就是门禁说明书，照规则找能绕的那一维。

## 坑

- **标识符别搞错**：列表里 `id` 是自增主键，`join_code` 是另一个 6 位短码，写接口吃短码。
  传错会得到 `404`，看起来像「路由不存在」，会误判死路。
- **详情接口不返回 PII**：`members[]` 通常只有 `id/name/position/score`。但团队的「加入动态」
  文本（`<姓名>加入了社区`）会泄真实姓名 —— 用正则 `^(.{1,8}?)加入了` 抽，做姓名去重。
  手机号不在这里，别在 details 上耗时间。
- **写接口限流通常比读接口松**，但没有独立额度时容易和读接口抢桶，并发加入会被 429 拖慢。
  见 `rate-limit-quota-engineering`。
- **加入/创建类操作有状态后果**：只进「招募中且未满」的对象，不踢人、不解散、不改配置。

## 相关

- `business-logic-vulnerabilities` —— 工作流跳过/状态机的总卡（本卡是它的一个具体门类）
- `api-authz-idor-testing` —— 对象级越权

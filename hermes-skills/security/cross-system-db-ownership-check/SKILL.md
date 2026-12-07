---
name: cross-system-db-ownership-check
aliases: ["两个站是不是同一个库", "这库到底归哪个系统", "改这边数据那边也变了", "共库怎么确认"]
description: Use when two systems might share one database. 触发词：两个业务是不是同一个库、库归属判定、共库确认。
version: 1.0.0
tags: [data-ownership, token-cross-test, im-vs-platform, reconciliation, white-label, might]
---

# 「这两个系统是同一个库吗」三步实证

用户问「IM 和目标是同一个库吗」「这个旁站是不是同一个后台」「子品牌是不是共用一套用户」时，不要用“应该不是”回答——用三个可重复的测试把结论钉死。

## 何时用

- 主站会员库 vs 客服/IM 库、旁站/兄弟品牌库、支付商户库
- 准备把某个库的产物当成交付数据前，先确认归属
- 手里已有两边的 token/账号，但不确定是否互通

## 第 1 步：token 交叉打（最硬的一条）

用 A 系统的真实 token 打 B 系统的已鉴权接口，看错误类型：

| 结果 | 含义 |
|---|---|
| `TokenUnknownError` / `signature invalid` / `401 token无效` | 两套签名体系，不同库 |
| 能拿到数据 | 同一套认证 ⇒ 高度可疑同库，继续第 2 步 |
| 回“缺少安全头/签名”而不是 token 错 | 不是同一中间件，不同系统 |

注意头名差异：有的网关只认 `token:`，不放 `Authorization: Bearer`（用后者会回 `header must have token`，易误判）。

## 第 2 步：ID 空间对账

- 两边各自造一个可控样本（注册号/访客号），记下 A 侧 uid 和 B 侧 id。
- 用 A 侧 uid 去 B 侧接口查/反查，反之亦然：能互查 = 同库；查不到/字段根本不存在 = 不同库。
- 看创建请求的字段：B 侧建会话/建号的 body 里没有 A 侧 uid 字段（如只有 `appKey`/`sourceUrl`）⇒ 结构上就没绑定。

## 第 3 步：数据面内容对账

同库的话，B 侧应该能回出 A 侧才有的字段（实名、银行卡、订单号）。实际常见：

- IM 只有会话/消息/好友，**没有实名/身份证/银行卡**；最多 userID 与业务 uid 对号。
- 旁站有同名表但记录数、自增起点完全不同。

## 结论模板（直接给用户）

```
不是同一个库。
主库 = <平台 DB>：uid 自增（canary uid N → 约 X 万），存注册/实名/银行卡/订单。
<另一个系统> = 独立库：身份是 <visitorId/userID>，存会话/消息；与主库无 uid 字段绑定。
硬证据：① A token 打 B → <错误原文>；② B token 打 A → <错误原文>。
```

## Pitfalls

- 把“显示打码一样”当同库证据：打码格式是通用实现，不证明任何事。
- 把“同域名/同运营方”当同库：同运营方多产品常各建库（本轮 IM 与会员盘就是）。
- 用 `Authorization` 头打只认 `token` 头的网关，误判为“路由不存在”。

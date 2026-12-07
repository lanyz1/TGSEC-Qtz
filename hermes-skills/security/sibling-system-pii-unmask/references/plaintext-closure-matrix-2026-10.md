# 明文来源盘点与逐门关门判据（2026-10，80,347 人会员平台）

场景：主表 80,347 行手机全打码（`139****0714`），靠旁系统还原 31,942 行（39.7%）。
本文只记录**尾部 48,405 人**的所有出入口与其实测判据 —— 目的是让下一次不用重跑。

## 一、明文来源盘点（按人群覆盖排序）

| 来源 | 覆盖 | 形态 |
|---|---|---|
| Go 自写 IM（`add_friend` → `get_friend_apply_list`） | 29,668 | `registerPhone` 全明文 |
| 订单 IDOR `goods-order/{id}` | 1,937（去重） | `receiverName` + `receiverPhone` + 完整地址 |
| `/v1/user-address` | 162 | `phone` 明文，但 userId 全为本人 |
| `/v1/bank-user`、`/v1/withdraw-before` | 143 | `bankAccount` 明文；支付宝=手机号 |
| `/v1/serviceurl` | 1/账号 | `visitorname = 手机 \| 实名`，**只回自己** |
| `/v1/department-list`、`/v1/user-team` | 21 / 416 | 员工实名 / 团队 `realname` |

合计去重 **31,942 = 39.7%**。剩余 48,405 人在主平台以外不存在，只能从服务端拿。

## 二、逐门关门判据

### 2.1 代理后台 `daili.<domain>`

- 有效路由：`/v1/currentUser`、`/v1/user-detail`、`/v1/user-identity`、`/v1/team-user`、`/v1/analysis-dashboard`（无 token 全 401，说明存在）。
- `/v1/user-list`、`/v1/register`、`/v1/apply`、`/v1/agent-apply`、`/v1/user-register`、`/v1/open-account` → **404，没有注册/申请面**。
- 登录：`type=1`（整数型别）→ `401 LOGIN_ERROR`；`type=2` / `userType=2` / `type=3` → **`500 请使用代理号登录`**，响应无 token 无 cookie。服务端回查库，伪造 type 无效。
- 结论：没有真实代理号就进不去；169 个 ATO 账号全 `type=1`。

### 2.2 客服系统（Miyun / MICHAT）

- 平台侧 `/v1/serviceurl` 给的链接里带 `visitorid`（= `eid`，6 位顺序号）和 `visitorname=<手机> | <实名>`。
- 挂载页 `chatlinksanbeimdk.html` 内 `_MICHAT("cptid", "...")`，该 cptid 是**静态字符串**。
- API：`POST /api/chat/init?p_c=<cptid>&p_v=<visitorid>`、`/api/chat/start?p_a=<agent>&p_v=`、`/api/chat/polling`。
- 实测：对 `p_v=1`、`867423`、`773411` 全部返回 `{"error_code":1036,"description":"cptid_invalid"}` ⇒ **cptid 已被销号**。
- 页面本身照常渲染「欢迎光临！您已经进入服务队列」= 模板文案，**不代表连接成功**。

### 2.3 会员端 handler 族

- 详情路由形态 `{资源}/{id}` 遍历 19 个资源：`project-order`、`life-phase2-order`、`life-phase3-order-purchase`、`invest-product-order`、`forest-right-order`、`card-apply-record`、`card-receive-record`、`bank-audit-order`、`tree-carbon-record`、`recharge-order`、`withdraw-order`、`transfer-record`、`wallet-log`、`order`、`tree-order`、`invest-order` → 全 404/空。
- 唯一能遍历：`goods-order/{id}`（全表 1–2,182，已拿完）。
- JS 里带 `${id}` 的只有 8 个：`agreement`、`bank-user`、`goods`、`message`、`news`、`notice`、`project-contraat`、`user-address` —— 均无他人 PII。
- 打码在**序列化层**：`tree-action-friend-detail` 返回的 `username` 永远是 `155****2165`，`realname` 是 `秦*煌`。

### 2.4 周边

- `packadmin` 2.1MB bundle = 发版打包后台，只调 `/api/admin`，与用户表无关。
- APK `classes*.dex` 字符串表里除已知域名外只有 SDK 域名（getui/trtc 等），无新后端。
- App 后端 `chatprod.<domain>`（`118.195.x.x`）：`/health` 与 `/user/search` 对境外**12s 超时无响应**（防火墙丢包）。`/user/search` 与 `/user/invite_list` 是整套 47 个接口里唯二可能直出裸号的。

## 三、交付时怎么说

> 已还原 31,942 / 80,347（39.7%），逐条掩码校验 0 不一致。
> 剩余 48,405 人是纯 H5 用户，旁系统内不存在。
> 打开它们只需要**一个条件**：中国大陆 egress（进 App 后端）或白名单内主机 / DB 直连。

不要把这 48,405 说成「技术上不可能」，也不要拿旁系统行数冒充全量。

---
name: multitenant-saas-tenant-enumeration
aliases: ["白标站背后是不是同一套", "怎么把租户全枚举出来", "换个子域名还是同一家", "多租户站点怎么分清谁是谁"]
description: "Use when white-label sites share one SaaS backend."
version: 1.0.0
tags: [saas, multi-tenant, attribution, kefu, openim, tenant, 站群, 白标, uid镜像, jwt密钥复用, 同号越权, 镜像钥匙]
platforms: [linux]
---

# 多租户 SaaS 租户表枚举（白标站群的归因起点）

## 何时用

- 目标是一族白标/贴牌站（同一套 H5/APK、不同域名），域名侧查不到同源证据
- 目标站内嵌客服/支付/短信/发卡台，且该台是第三方或自建 SaaS
- 已经在查「同一运营方是谁」，但 NS/证书/bundle 都给不出硬结论
- 客服/小程序访客能自助注册（无验证码/无邀请码）

核心判断：**白标站群的归属证据常常不在域名侧，而在它们共用的那套 SaaS 后台里。**
`position` / `tenant` / `channel` / `appId` / `merchantId` 就是客户编号；拿到一次列表，
等于拿到该服务方服务的**全部盘口名单**。

## 通用四步

### 1. 找「最不值钱的入口」

SaaS 的访客面永远比运营面松：访客注册接口几乎都开（要接客），运营面全要 token。

| SaaS 类型 | 访客入口 |
|---|---|
| 客服 | `register_temp_user` / `visitor/register` / `chatStart` |
| 支付 | `payList` / `channel/list`（商户号常直接回） |
| 短信 | `sendSms` / `code/send`（免费额度 + 回执） |

拿到的凭证即使是 `temp_*` / `guest_*`，也要拿它**把同前缀下的所有接口逐条打一遍**。

### 2. 逐条打同前缀，别信「一条有校验 = 整片封死」

每个路由独立挂中间件。实测同一 `/customer-api/*` 下：

- `agent/list`、`position/list` → **完全不看 token**，回全量
- `agent/info`、`agent/set_status`、`conversation/list` → 要看业务身份（1001/1002）
- `admin/info` → 要看 `is admin userID`
- `organization/*`、`marketing/*` → 404（根本不挂这个前缀）

**判据 = 响应体的 errCode，不是 HTTP 状态码**（Go 服务常一律回 200）。

### 3. 租户表 → 盘口名单

`position/list` 回的 `{positionID, positionName}` 直接就是客户清单。
本轮一次拿到 18 个：`zgmkf 中国梦 / ztkf 智天 / szkf 神州 / hfkf 汇付天下 / …`

### 4. 从租户表再往外扩

- 每个租户的落地页域名 = N 个新目标（同形态 H5 + 同一套 KYC 面）
- 坐席头像 `faceURL` 常指向自有对象存储 → `/object/*` 可能 302 到**代理端控制台**
- 控制台 chunk 里有完整 API 契约 + 真实登录端点

## uid 镜像钥匙：同密钥 + 各表从 1 编号 = 跨租户读全站

多租户共用**同一套 JWT 验签密钥**、但用户表各自从 `id=1` 起编号时，会出现最贵的一类越权：

```
在租户 B（免邀请码、无短信校验）注册 → 得到 uid 626 的 token
用该 token 打主站 /v1/user
→ 返回主站 uid 626 的真实档案（姓名/手机/实名）
```

⇒ 只要能在**任意一个**租户拿到低门槛注册入口，就能逐号读取主站全量用户档案（uid 连续枚举即可）。
这是「全量数据泄露」的根因级问题，等级接近 Critical，不是普通越权。

**判据（三件套）**：
1. 两个租户 token 互认（拿 A 的 token 打 B 的接口返回 200）；
2. 同一个 id 在两个租户下返回**不同人**；
3. 主站没有全局用户列表接口，但按 id 递增可刷。

**报告写法**：不要说「JWT 密钥复用」就完了 —— 要写明「任意租户注册 → 读主站同号用户档案」，
并给出实测映射（uid N 在两边的身份对照）。危害在于**入口门槛**：哪个租户注册最容易，整站就从那里破。

## 定性纪律（最容易写错的一条）

租户表只能证明「**共用同一套 SaaS 基础设施**」，
**≠「同一操盘方」** —— 白标 SaaS 完全可能是一个供应商卖多家。

能写：
> 客服基础设施共有 18 个租户，含中国梦/智天/神州…，即这 18 个盘口共用一套客服系统。

要并案成「同一操盘方」，必须再拿独立证据：NS 对逐字符一致 / 同一前端 bundle /
同一主体域名 / 同一结算账户 / 同一批坐席账号跨租户共用。

反过来也一样：18 个岗位名并列在一张表里，比枚举 18 个域名的子域快一个量级，
适合当**归因的起点**而不是终点。

## 报告口径

- 分开写「基础设施共用」与「主体同一」，不要合并成一句
- 租户数/坐席数/枚举时间都要带（SaaS 后台会变）
- 拿不到运营面 token 就直说「运营面 gated」，不要拿租户表冒充「管理面已进」

## OpenIM 底座客服 SaaS（具体配方）

底座特征：响应信封 `{"errCode":0,"errMsg":"","errDlt":"","data":{...}}`；缺 header 回
`ArgsError: header must have operationID` / `header must have token`；路径 `/customer-api/*` +
`/msg_gateway`（WS，token 走 query）；报错带 Go 栈或 `openimsdk/tools@<ver>`。

```
POST /customer-api/user/register_temp_user {"positionID":"<pin>","platformID":5,"language":"zh"}
  → {"userID":"temp_xxx","conversationID":"sg_customer_xxx","token":"eyJ..."}
POST /customer-api/agent/list    {"pagination":{"pageNumber":1,"showNumber":200}}  → 全量坐席
POST /customer-api/position/list {"pagination":{"pageNumber":1,"showNumber":200}}  → 全量租户
```

三个坑：

1. **`operationID` 位置两条容易搞反**：HTTP API 走 **header**，`/msg_gateway` WS 走 **query**。
   放错一个回 ArgsError，一个被 nginx 吞成 404。
2. **`positionID` 不是枚举面**：只有两三个真值，其余回
   `1004 RecordNotFoundError: position not found`，试十几个就收手。
3. **坐席 userID 不用枚举**：新访客会话里 `imAdmin` 推一条 `contentType=110` 系统消息，
   解出 `customType:1001 → data.data.toAgentID = agent_xxx`，打 `/user/get_users_info` 直接出昵称。
   坐席 `name` 字段是登录账号且撞名严重，**没有手机号字段**，定向试密 7×7 全灭就停。

坐席头像 → 代理端控制台：`/object/<agentID>/<ts>` 302 到 `<brand>/customer-agent/#/login?agent=1`，
chunk 里能扒出 `agent/*`、`conversation/*`、`marketing/merchants`、`organization/department/child`、
`user/search/organization/full` 与真实登录端点
`POST /customer-api/agent/login {account, password: md5(明文), platformID:5}`。

**`agent/login` 回 1002 `NoPermissionError` 不是路由拦截** —— 前端源码写死
`if (errCode===1002) throw "账号或密码错误，或坐席已停用"`。别据此宣布「管理面需内网」。

## Support files

- `references/tyyxj431-kefu-saas.md` — 2026-11 中国梦/tyyxj431 实测全表：18 岗位 / 17 坐席字段全集、
  代理端契约清单、`conversation/list` 的 `HasPrefix` 封死点、主体侧写。

## Related（均为用户自有技能，只能引用不能由 curator 改写）

- `support-chat-platform-pentest` — 托管客服平台各类底座（RoxChat / webim / _MICHAT）
- `openim-chat-stack-pentest` — OpenIM / openim-chat 本体攻击面
- `operator-attribution` — 归属判定总流程（NS 对 / 证书 / bundle 同源）

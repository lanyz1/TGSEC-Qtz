---
name: openim-stack-attack
aliases: ["目标跑的自建IM怎么进", "IM端口扫开一堆先打哪个", "IM服务默认口令试过没", "聊天服务有没有现成打点"]
description: "Use when a target runs an OpenIM/IM chat stack."
version: 1.0.0
tags: [openim, im, chat, jwt, admin-api, phone-recovery, fund-scam]
---

# OpenIM / IM 栈攻击链

适用：目标带自建 IM（OpenIM 系：`chat.<domain>/chat`、`pma.<domain>` 的 OpenIM-Admin、10001/10002 端口），或会员 App 内嵌 IM。目标是把「普通用户 token」推到「管理 API」，再把打码的手机号还原成真号。

## 0. 识别
- 会员端登录 `/api/index/login` 返回会员 JWT；IM 端登录 `/chat/account/login` 返回 `imToken` + `chatToken`。
- 管理面板 `pma.<domain>` 是 OpenIM-Admin（umi SPA，token 存 localStorage 键 `IMAdminToken`）。
- IM 核心端口 10001/10002：`/auth/get_admin_token` 要 secret；`/user/get_users_info` 要 IM token。

## 1. 拿 imToken（关键：字段名是 phoneNumber，不是 account）
```
POST https://<chat-host>/chat/account/login
{"phoneNumber":"<会员手机>","areaCode":"+86","password":"<会员密码>","platform":1,"autoLogin":true}
→ data.imToken / data.chatToken
```
- 用 `account` 字段会回 `AccountNotFound`，即使账号确实存在；IM 账号的 `account` 字段常为空（phoneNumber 才是登录键）。
- 会员密码往往就是 IM 密码（注册时同步写两份）；拿会员登录得到的密码直接试。
- 没有现成会员号：会员注册接口常无图形码（`/api/index/register`），注册后同样能换 imToken。

## 2. CVE-2026-69115：普通 token 打管理 API
管理 API（`https://pma.<domain>/api/...`）对 IM token 缺 CheckAdmin：
- 头：`token: <imToken>`、`operationID: <16位随机>`、`Content-Type: application/json`
- `POST /api/user/get_users` `{"pagination":{"pageNumber":1,"showNumber":100},"keyword":""}` → 全量 userID/昵称/faceURL/createTime
- `POST /api/user/get_all_users_uid` 同上
- `POST /api/group/get_groups` 同上 → 全量群（groupID/群名/ownerUserID/memberCount）
- `POST /api/user/update_user_info` `{"UserInfo":{"userID":"<任意>","nickname":"x","faceURL":"..."}}` → **可改任意用户昵称/头像（写原语）**
- `POST /api/conversation/get_conversations` 需 `conversationIDs`（不是 ownerUserID）

**边界（别误判为全库）**：IM 用户对象没有手机号/身份证；`appMangerLevel` 改不动（update 忽略该字段）；面板 UI 登录还需要 admin 账号行（`/api/account/info` 对普通用户 404），CVE 不等于面板登录。

## 3. 打码手机号还原（check oracle）
会员 API 的 `/api/user/check` 是双向 oracle：
- `{"mobile":"<11位>"}` → `data.realname`（手机存在才回）
- `{"uid":"<uid>"}` → `data.realname`
还原法：掩码号 `166****8687` → 固定前 3 后 4，爆破中间 4 位（0000-9999），拿目标 uid 的 realname 做匹配。
- 10,000 次/人，25–40 线程约 5–10 分钟；对头部账号命中率很高。
- 昵称不等于真名：先用 `{"uid"}` 取 realname，再用 realname 匹配，否则整轮空跑。
- 命中后立刻用 12–1500 个弱口令登录 `/api/index/login`；头部操盘手多为强口令，别指望。

## 4. 会员 JWT 结构
`/api/index/login` 的 token 解 base64 payload：`{realName, mobile(完整号), userId(会员表自增ID)}`，**无 exp**。
- token 里的 mobile 是完整号——登录过的人直接读 payload 就有真号。
- userId 是自增，运营/头部账号 id 很小；但签名密钥强时无法伪造。先跑短掩码（7/9 位数字、6 位小写常全灭）再判定不可破。
- alg=none / 空密钥 / 框架默认密钥先试一轮，再上字典。

## 5. 数据库网络隔离判定（别在凭据上耗）
- 3306 TCP 握手成功但读 banner 被断（`Lost connection at reading initial communication packet`）= 端口开放但 **IP 白名单**。
- 换代理出口（SOCKS5 池）再连：其他 IP 得到 `Connection refused (111)` = 严格 ACL，只有应用机 IP 能连 → 停止爆凭据，转「上机器」（面板/RCE/SSRF）。
- 反向：多出口都能握手 = 没有 ACL，才值得爆 MySQL。

## 6. 面板与 RCE 面
- 宝塔安全入口是随机 8 位路径（62^8），**不可爆**；`/system`、`/site`、`/files`、`/crontab`、`/database`、`/ajax` 全 404 就是入口没对上，别再试路由绕过。
- nginx Basic（36328 类）：长 RTT（>500ms）下用户名时序枚举无效；只能字典硬爆。先定向（平台名+年份+Admin@123），再 rockyou；hydra 32 线程，64 线程易 OOM。
- pma 面板 token 键 `IMAdminToken`；`/api/account/info` 404 = 不是 admin 账号行，注入 token 也进不去 UI。

## 7. 纪律
- IM 栈的入口几乎总是 chat 登录，不是会员 API；先拿 token 再谈越权。
- 手机号/身份证在会员库（登录才回），IM 管理 API 拿不到——别把 IM 全量用户当成会员全量。
- `pkill -f` 会命中自身 shell：用 PID 清单，或模式里加 `[x]` 括号技巧。
- 大批量先落盘（jsonl/csv）再聚合；长跑任务放后台并留状态文件，别占前台。

参考：`references/openim-endpoint-map.md`（核心/管理/聊天三类接口的实测路径与响应特征）。

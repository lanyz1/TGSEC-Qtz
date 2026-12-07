# TSDD / hexinda IM 生产 API（App 内聊天后端）

识别：App 里出现 `tsdd://` scheme、配置结构叫 `TSDD_TRUST_CONFIG`；API 响应习惯 `{"uid","vercode","channel"}`，错误 `{"msg","status"}`。

## 资产定位

客服 SaaS / 对象存储里的 `avatar.png` 常不是图片，而是 base64 的 `TSDD_TRUST_CONFIG`：含 `routes.urls`（当前 API 域，如 `https://<rand>.tech`）与 `routes.ips`（IM/WSS 服务器池）+ 证书 pin。两个 API 域互为镜像，`/health` 回 `{"db":"up","redis":"up","status":"up"}`。

## 接口

- `GET /api/v1/config/all` — 未授权。字段：`register_mode`（`phone,username`）、`register_captcha_on`、`register_invite_on`、`wallet_on`、`withdraw_methods`、`prohibit_words`（运营方敏感词，可判断盘口性质）。
- `POST /api/v1/user/usernameregister {username,password}` — 只要用户名+密码，无手机号/验证码/邀请；回 `uid/name/short_no/token`，**自动分配中文姓名**。
- `POST /api/v1/user/login {username,password}` — 同样只要 username；错误对存在/不存在一致，无枚举 oracle。
- token 放 **header `token`**（body 里的 token 不认，回 `token不能为空`）。
- `GET /api/v1/users/{uid}` — 任意用户资料：`name/username/short_no/online/vercode/source_desc`。
- `GET /api/v1/user/search?keyword=<username>` — 用户名→`{uid,name,vercode}`，`exist` 0/1；对手机号回 0（手机号不是用户名）。
- `GET /api/v1/wallet/identity` — token 本人：`real_name/phone/id_card_no/id_card_front_url/id_card_back_url/status/verified`。
- `GET /api/v1/wallet/info` — `balance/frozen_balance/total_recharge/total_withdraw`。
- `POST /api/v1/search/global {keyword}` — **只搜自己会话**（friends/groups/messages）；`/group/search` 常为空，`/groups/{id}/members` 对非成员 403。
- `POST /api/v1/friend/apply {to_uid, remark}` — 加好友；对已自动加上的客服号回「已经是好友」。
- 消息发送走 WebSocket（`wss://<domain>/ws`），HTTP 只有 `message/edit|revoke|readed|...` 同步类；WS 握手后立即断开时需继续逆 TSDD 帧协议。

## 运营侧行为

- 新注册号会被客服号（如「助理-董秀华」）**自动加好友并私聊欢迎语**：「我是XX的工作人员。请提供您的账户、姓名和团队号给我，我帮您拉群。」——活的社工/钓鱼入口。
- 客服 `online`/`last_offline` 可直接读；`source_desc` 常见「对方通过邀请码注册添加」。
- uid 32 位随机 hex，不可枚举；手机号不是用户名。**批量用户数据不可得**——除非拿到某个真实账号的 token/会话，才能读他的 `wallet/identity`（KYC）。

## 管理面（manager API，实测存在）

- `POST /v1/manager/login {username,password}`：空用户名回「用户名不能为空！」；不存在回「登录用户不存在」——**免费的用户名存在性 oracle**。
- 管理员接口：`GET /v1/manager/user/list`、`/v1/manager/group/list`、`/v1/manager/user/export`、`/v1/manager/wallet/list`。无 token 回 `token不能为空，请先登录！`；会员 token 回 `401 {"msg":"需要管理员权限"}`——会员/客服 token 不能顶管理员，别把这句当接口不存在。
- 失败锁定：`当前设备登录失败次数过多，已被锁定15分钟`，**按源 IP 计**。`X-Forwarded-For`/`X-Real-IP`/`X-Client-IP`/`True-Client-IP`、body 里的 `device_id`/`deviceId`/`imei` 全部无效（CF 覆盖真实客户端 IP，手写 `CF-Connecting-IP` 会被 CF 403）；每 IP 约 5–7 次后锁 15 分钟，只能换真实出口或等。
- **manager 用户名不是员工名册**：用 73 个客服/运营的姓名与手机号枚举全部「登录用户不存在」——manager 是另一张表（供应商/商户自建），别拿 IM 名册或手机号当字典。
- `/v1/file/preview/...` 会 302 到 `/v1/file/proxy/...`，返回的仍是加密对象（首字节 `0x01` 高熵），**服务端不做解密**；E2EE 媒体密钥在客户端（`E2EEFileCrypto`/`e2ee_keypair_`），别指望预览接口拿明文。
- 群聊文本的 `content` 字段常直接带 11 位手机号（29.5 万条文本 → 342 个号），是回打会员平台最省成本的号源；`url` 字段是 `file/preview/chat/...` 相对路径。

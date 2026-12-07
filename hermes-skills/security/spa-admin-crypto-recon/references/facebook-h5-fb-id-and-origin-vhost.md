# 同机 Face-Book H5 / RuoYi 旁线（asdapp 源站）

## 发现

- 源站 IP（api/MinIO 同机，如 `169.58.161.156`）443 默认 vhost 或 `Host: fb.local` → **Face-Book后台管理**，RuoYi-Vue-Plus **4.8.2**。
- API 前缀 `/prod-api`；`GET /prod-api/v3/api-docs` **未授权** 可拉全路由（~361）。
- `GET /prod-api/captchaImage` → `captchaEnabled:false`。
- RuoYi `admin` 存在；短喷后 **账号级锁 10 分钟**（换 Tor 出口无效）。

## H5 用户面（与 RuoYi 超管分离）

1. 授权码实测 **`888888`**：`POST /prod-api/facebook/user/registerH5` `{username,password,code:"888888"}`。
2. 响应 `msg` 含 `data=<base64url JSON>`，字段大致：`fb_id, timezone, nickname, versonDate, avatar, lang, fbplatform`。
3. `POST /prod-api/facebook/user/tryLogin` `{encodedStr}` → 200，回 `fbId,userId,userID(OpenIM)`。
4. 后续请求头：**`fb-id: <fbId>`** + `Host: www.adsfb.vip`（或实际 H5 域），**不用 Bearer**。
5. **伪造 encodedStr**：解码 JSON → 改 `fb_id` 为目标 → 再 base64 → tryLogin = **免密进任意用户会话**。
6. **IDOR**：同接口换 `fb-id` 头读 `GET /facebook/user/getUserInfo`（可回显明文 `password` 字段 + bcrypt `loginPass`）。
7. 资金密：`POST /facebook/user/editInfo` `{id, password, payPassword}` 常 200；再 `address/addByUser` + `withdrawRecord/withdraw` `{money,userId,addressId,password,fbId,type}`。
8. `GET /facebook/config/downloadLinks`、`GET /system/user/getCoins|getChains`、消息 `POST /facebook/message/getByUserId` 等在无 fb-id 时也可能 200（消息可漏大量 userId）。
9. `GET /admin/chat/initSessions` 未授权 200（其它 /admin/chat/* 仍 401）。

## 报告口径

- H5 用户面 true ≠ RuoYi 超管 true ≠ mev 超管 true。
- 同 IP 只说明庄园旁线；**enc/mev 私钥仍看 api.asdapp.vip 的 isAdmin 门**。
- 用户要「管理面」时 Face-Book 单独一行，不顶主站超管。

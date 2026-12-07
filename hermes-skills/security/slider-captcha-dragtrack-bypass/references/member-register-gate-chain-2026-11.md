# 国投六网（webh5/gis20x，2026-11）注册门全链实测

目标家族：`webh5.rzcoz.com` / `gis20x.zglw-ops.top`（EdgeOne 前置，无地理门，签名原生可通）。
同一后端两域名，`/api/client/secure/handshake` 后即可签名调用。

## 1. 只收 POST

| 路径 | GET | POST |
|---|---|---|
| `/api/client/user/info` | `500 系统繁忙` | 200 真数据 |
| `/api/client/zglw/user/profile` | `500` | 200 |
| `/api/client/team/summary` | `500` | 200 |

结论：接口探测默认用 **POST + `{}`**；GET 的 500 不代表路径不存在。

## 2. 注册字段与错误阶梯（实测顺序）

请求体（从 `pages-register-index.*.js` 读出，不要猜）：
```json
{"phone","loginPwd","payPwd","confirmPayPwd","inviteCode","deviceId","captchaId","captchaPassToken"}
```

阶梯：
```
缺 payPwd          -> 10006 支付密码不能为空
payPwd 非 6 位数字  -> 10006 确认支付密码必须为 6 位数字
未过滑块           -> 20006 请先完成滑动验证
缺邀请码           -> 10006 邀请码不能为空
邀请码不存在        -> 10007 邀请码不存在
```

`payPwd` 是 6 位数字（不是常规密码强度）。

## 3. 邀请码枚举（本次命中）

- 码是 6 位数字；从 `100000` 扫，**`100001` 有效**，注册直接 `200 成功`。
- 每次尝试要重新过滑块（pass token 一次性），约 3–4s/次。
- 平台自己的旧码段（另一库）呈连号尾号（7401/7402/7403/7404）——先看连号规律再决定起始值。

## 4. 注册后的可用面（2026-11 当时）

- `user/info`：`userId`、`inviteCode`、`kycStatus`、`wallet/balance/*`、`createdAt`
- `zglw/user/profile`：邀请海报、`inviteUrl`、客服链接（`glwkf.rzcoz.com/c/h62vahsq`）
- `zglw/home/index`、`zglw/activity/page`、`zglw/product/page`（产品：270 天、日利率 0.95）
- `zglw/message/page`、`kyc/detail|submit`、`common/upload`

**IDOR 全否**：`team/level-detail` 传 `userId/uid/parentId/id` 均回 `memberCount=0`；
`message/detail` 他人 id → `10007`；`order/detail`、`activity/detail` → `10006`。
与 RuoYi 系「硬绑当前登录用户」一致，不要在参数上继续花时间。

## 5. 会员 JWT 形状

```
HS256
{ jti, uid:35803,
  sess: "{\"deviceId\":\"...\",\"kycStatus\":0,\"phone\":\"191****8221\",\"tokenVersion\":0,\"userId\":35803}",
  typ: "client", iat, exp: +7d }
```

- 跨系统不复用：拿它打 `gtadminops.zglw-ops.top/admin/system/admin/current` → `401 token无效或已过期`
  （无头是 `400 未登录`，两者可区分）。
- 有价值的方向：拿合法 token 做已知明文，离线跑品牌词/域名/弱密钥字典猜 HS256 secret；
  一旦命中即可尝试自签 `typ:"admin"`。

## 6. 配套通道

- 同一运营方的客服 IM `glwkf.rzcoz.com`：`POST /im/api/public/session {appKey}` 免鉴权拿访客 token；
  `POST /im/api/visitor/conversations` 建会话；`POST /im/api/visitor/conversations/{id}/messages
  {msgType:"TEXT",content,clientMsgId}` 发消息；`GET /im/api/poll?conversationId&lastSeq` 收回复。
  **每次新建 session 会产生新访客、新会话** —— 轮询必须持久化 token+conversationId，否则永远在轮空会话。
- KYC 面 `kyc/detail`（无提交时 `data:null`）、`kyc/submit`、`common/upload`：可作为向管理端投放外部图片 URL 的入口（待验证）。

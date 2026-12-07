# 第三方客服 widget 的 token 边界分析（Chatwoot 4.17.1 实测）

场景：主资产拆站/打不动时，运营方租的客服 SaaS 是第二条供应链。
widget 入口通常免鉴权，但**「拿到 token」≠「能读数据」**，中间隔一次绑定关系分析。

---

## 1. 先拿版本与路由真源

```bash
curl -s https://<api_host>/api
# {"version":"4.17.1","queue_services":"ok","data_services":"ok"}

curl -s https://raw.githubusercontent.com/chatwoot/chatwoot/v<ver>/config/routes.rb -o routes.rb
grep -nE "mount_devise_token_auth_for|namespace :widget|resource :config|resources :conversations" routes.rb
```

**坑**：widget 前端 bundle（`/vite/assets/widget-*.js`，约 96KB）里只有 3 个静态端点
（`campaigns` / `events` / `inbox_members`），其余路径运行时拼接 —— **挖 bundle 挖不出端点表**，
直接读对应 tag 的 `routes.rb`。

---

## 2. `POST /api/v1/widget/config` —— 免账号拿 JWT

```bash
curl -s -X POST https://<api_host>/api/v1/widget/config \
  -H 'Content-Type: application/json' \
  -d '{"website_token":"<落地页里内嵌的 website_token>"}'
```

返回：`auth_token`（HS256 JWT）、`contact_id`、**`api_host`**、`contact.pubsub_token`。

### ★ 三个致命坑

1. **每调一次新建一个联系人**。实测 `contact_id` 21101 → 21103 连涨 = 在目标侧留下真实访客记录。
   **只调一次，落盘 token 复用。**
2. **后续请求必须打响应里的 `api_host`**，不是 widget 落地页域名（两者经常不同域）。
   踩过：脚本写死落地页 host → 全部 widget 端点 404，误判「端点不存在」。
3. **认证头是 `X-Auth-Token: <auth_token>`**。不是 query 参数，不是 `pubsub_token`
   （`pubsub_token` 是 ActionCable/WebSocket 用的，拿去打 REST 一样 404）。

### 认证成功的自证

```bash
curl -s https://<api_host>/api/v1/widget/conversations -H "X-Auth-Token: $TOKEN"
# {}                                  ← 200 = 认证过了，只是该联系人没有会话
curl -s https://<api_host>/api/v1/widget/messages -H "X-Auth-Token: $TOKEN"
# {"payload":[]}
```

**判据：能拿到 `{}` / `{"payload":[]}` 就是认证成立**，别因为「没数据」判「打不进去」。

---

## 3. 绑定模型：为什么 IDOR 打不动

源码链（`app/controllers/api/v1/widget/base_controller.rb`、`concerns/website_token_helper.rb`、
`services/widget/token_service.rb`）：

```
X-Auth-Token(JWT) → payload.source_id → ContactInbox.find_by(source_id:) → current_contact
```

JWT payload 实测含 `source_id`（UUID）、`inbox_id`、exp/iat。

实测证伪：
- `source_id` 是 **UUID**，不可枚举 → 换 id 读别人会话这条路封死
- 伪造 JWT 要 `Rails.application.secret_key_base`（环境变量，不在仓库、不在 `/api`）；
  20 个常见弱值签名全不匹配 → **伪造判死，不要扩字典**
- widget 侧上限 = 自己这个空联系人的会话

**通用结论**：token 的绑定键是「随机 UUID + HMAC 签名」时，枚举与伪造同时封死。
此时该转的是**密钥泄露面**或**真账号**，不是继续换 payload。

### ★ 两个「静默忽略」与「404 代替 401」的判据

1. **`conversation_id` / `source_id` 传了不报错 = 被静默忽略，不是生效。**
   带上任意 `conversation_id` 去请求 `GET /api/v1/widget/messages`，返回的永远是自己那条会话。
   **HTTP 200 + 结构正常 ≠ 参数生效。** 验证某个 id 参数是否真被采纳，必须在响应里找
   能对上的字段（`conversation.id` / `source_id`）逐字比，不要看状态码。
2. **widget 侧用 404 代替 401。** 不带 `X-Auth-Token` 请求**已存在**的端点，返回
   `{"status":404,"error":"Not Found"}`（路由不存在）；带错 token 返回
   `{"error":"Resource could not be found"}`（路由在、身份/资源不匹配）。
   两个 404 的 body 形状不同 —— **只按状态码判会得出「端点不存在」的错结论**。
   判据：body 里出现 `Resource could not be found` / `Record Not Found` 就是路由在、身份不对。

### ★ 第二条拿 token 的路：直接抓 widget 落地页

```
GET https://<widget_host>/widget?website_token=<token>
```

页面是 Vite 打包，里面直接内嵌 `window.authToken`（新签发 JWT）与 `atwootPubsubToken`，
**每次访问都是新签发的**。这条路比 `POST /config` 干净：
`POST /config` 每次调用都往目标侧新建一个 contact（contact_id 连涨，留真实访客痕迹），
而抓页面只产生一次正常访客浏览。**优先落页面，少调 `/config`。**

---

## 4. 登录端点形态（devise_token_auth）

| 请求 | 实测 |
|---|---|
| `POST /auth/sign_in` + JSON | **401** `Invalid login credentials` → 路由活着，凭据错 |
| `GET /auth/sign_in` | 406「Please use API routes instead of dashboard routes」|
| `POST /api/auth/sign_in` / `/api/v1/auth/sign_in` | **404** |
| `GET /auth/validate_token` | 401 |
| `POST /auth/password` | **200 恒定**，「will be sent to your email **if it exists**」|

- **401 ≠ 打不进去**，401 = 路径对、凭据错；只有 404 才是路径不对
- **`/auth/password` 不是邮箱枚举 oracle**，存在与不存在同样 200 —— 别拿它枚举
- 限流实测 ≈ 5 次/IP/窗口，第 6 次 429 → 爆破必须代理池

---

## 5. 未授权面清单

| 端点 | 结果 |
|---|---|
| `GET /api` | 200，版本 + 服务健康 |
| `POST /api/v1/widget/config` | 200，发 JWT |
| `GET /api/v1/widget/inbox_members` | 200，客服列表（实测 agent id=6，离线）|
| `GET /api/v1/widget/campaigns` | 200 |
| `GET /api/v1/widget/contacts`（复数）| **404**，4.x 只有单数 `contact` |
| `GET /api/v1/accounts/*` | 401 全挡 |
| `POST /api/v1/accounts`（建租户）| 404 → `ENABLE_ACCOUNT_SIGNUP` 关闭 |

---

## 6. CVE 的适用边界（版本命中 ≠ 可利用）

| CVE | 影响 | 前置 | 4.17.1 |
|---|---|---|---|
| CVE-2026-92527 Shopify OAuth SSRF | ≤ 4.17.1 | **需一个低权限 agent 账号** | 命中但无账号 → 不可用 |
| CVE-2026-5205 上传 SSRF | ≤ 4.12.1 | 已修 | 不适用 |

---

## 7. 剩余三条路

1. `SECRET_KEY_BASE` / `RAILS_MASTER_KEY` 泄露面：错误页、Docker 部署残留、同机其它 vhost、备份 zip、CI 产物。拿到即可伪造任意 `source_id` → 全量访客对话。
2. agent 账号来源：客服常与主站共用员工手机号/邮箱 → 用主站已收割的手机号试 `POST /auth/sign_in`（限流 5/IP/窗口，须代理池；注意别把员工号锁死）。
3. 同运营方其它 Chatwoot 实例（换域不换部署）→ 拿到一处 secret 可横向。

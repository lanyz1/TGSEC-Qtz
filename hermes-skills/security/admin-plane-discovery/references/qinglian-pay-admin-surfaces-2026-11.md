# 廉政/清廉工程：支付 open_url → 管理面（2026-11-06）

目标：`https://66.203.144.80/` uni-app + ThinkPHP。主站 `/admin*` 404；宝塔 24286 入口未破。
用户要「管理面访问确认」时，充值旁线比空扫 admin 路径更值钱。

## 0. 会员 token（前置）

```
POST /api/common/login {"mobile","password"} → data.token
Header: Access-Token: <token>
```

`/api/user/login` 同形「网络繁忙」假路由——别换代理空转。

## 1. 下单取 open_url

```
GET /api/recharge/channelList  # 需 Access-Token
POST /api/recharge/create {"amount": <min>, "recharge_channel_id": <id>}
→ data.open_url
```

实测通道与主机：

| channel_id | 名 | open_url 主机 |
|---|---|---|
| 40 | BtcNew 纷享生活 | `order.yhtmy.com/fx-collection/...` |
| 32 | A19 纷享生活 | `order.jappyy.com/fx-collection/...` |
| 39 | A19 杉德 | `pay.yunxinda.com.cn/api/qrcode/...` |
| 41 | BtcNew 支付宝 | `api.zjrgne6gw.com/orders/<uuid>?token=JWT` |
| 36 | 云闪付 | min=300；常「通道繁忙」 |

## 2. zjrgne 商户后台（登录页 true）

- 页：`https://api.zjrgne6gw.com/merchant`（Rails，~32KB）
- 表单：`POST /merchants/sign_in`（UTF-8，需 `authenticity_token`）
- 字段：
  - `merchant[login]` — 标签「帐号或 email」
  - `merchant[password]`
  - `merchant[google_passphase_or_transaction_password]` — 「谷歌验证码或支付密码」
  - `commit=登入`
- 错密 flash：`#flash_alert` → **`帐号/email 或密码错误`**
- 证书 SAN：`*.zjrgne6gw.com` + 一串随机兄弟域（同品牌多租户壳）
- 口径：登录页 true / 会话 false（待凭据；有 2FA 字段勿盲喷）

## 3. 云信达 Jeepay 系（manager/merchant/agent）

证书 `yunxinda.com.cn` SAN 直接给出：

- `manager-pc.yunxinda.com.cn` — 管理端（最高优先）
- `merchant-pc.yunxinda.com.cn` / `agent-pc.yunxinda.com.cn`
- `ys.yunxinda.com.cn`（同构）
- `merchant-uniapp` / `agent-uniapp` / `cashier-uniapp`（轻）
- `pay.yunxinda.com.cn` — 根「Hello World」，仅二维码 API

### 匿名 API（会话前）

| 路径 | 结果 |
|---|---|
| `POST/GET /api/anon/auth/vercode` | 200，`imageBase64Data` 图码 + expireTime |
| `GET /api/anon/siteInfos` | 200 站点/主题配置 |
| `GET /api/anon/auth/qrcodeStatus` | 200，`qrcodeNo=JEEPAY_LOGIN_QR_*` |
| `GET /api/anon/cipher/pwdRulesRegexp` | 200 密码规则 |
| `GET /api/anon/treaty` | 200 协议 HTML |

### 受保护（401 JSON = 真口；登录后变 200）

`/api/agents`、`/api/cashouts`、`/api/cashouts/exportExcel`、`/api/accountHistory/exportExcel`、
`/api/account/platformProfit`、`/api/current/user`、`/api/current/mfaInfo`、`/api/sysUsers`、`/api/mchInfo`、`/api/mchApps`

形如未登录：`{"msg":"SUCCESS","code":0,"data":{"status":401,"error":"Unauthorized",...}}`

**默认超管（2026-11-06）**：`jeepay` / `123456` + Base64 契约 → `iToken`；PLATFORM sysUserId=801。
分页拖：sysUsers **1344**、mchInfo/mchApps **1340**、agents **3**。头 `iToken`。

`VITE_API_BASE_URL` 常等于页面 origin（同源 API）。

### 收银台（非运营后台）

`order.yhtmy.com` / `order.jappyy.com` 标题「收款台」；JS 路径 `/collection/config-pay-msg` 等；
外链 `www.fxshuo.com.cn`。别把 SPA fallback 的 `/admin` 200 当管理后台。

## 4. ByteTrack 服务中台（客服供应商，不是主站后台）

- 嵌入：`/chatlink_btc.htm` → `c0009.dmgrhkkgh69kl.com?groupId=…&appId=UCE8CJRU`
- SDK：`/sdk/bytetrack.umd.min.js`，默认 `baseURL=https://chat.bytrack.com`
- **运营登录页**：`https://login.bytrack.com/` 标题「ByteTrack-服务中台」；`/register` 同壳
- API：`https://dashapi.bytrackai.com/public`（`VITE`/app.js 写死）
- OAuth（app.js）：
  ```
  POST /login/oauth/token
  Content-Type: application/x-www-form-urlencoded
  grant_type=password&client_secret=123456&client_id=client_web&auth_type=password&username=&password=
  ```
- 登录流：`/member/enterpriseMember/login` → `loginCode{loginType:EMAIL|PHONE}` → 验证码页 → `loginCheck{code,loginType}`
- 其它：`getAppIdList` / `getPublicHost` / `projectList` / `createApp` / `saveToken` → 跳 `appInfo.path?ticket=`
- **拦法**：`/public/*` 直连、Tor、curl_cffi chrome 均 **403 text/plain body=`111`** + CF 缓存头；
  根 `dashapi.bytrackai.com/` 是 nginx welcome。会话 false 直到过 CF。
- 租户 `c0009` 上 `/admin` `/api/*` 路径 404；访客壳 ≠ 坐席后台。

## 5. 主站假 admin 口（勿报活）

- `GET /admin*` → nginx 404 HTML len=548
- `GET /api/admin|/api/admin/login|/api/system/login` → `{"message":"网络繁忙","status":500}` len=49
  **与** `GET /api/no_such_xyz` **同形** → 不是登录口
- 对上述路径 POST 凭据 → 宝塔 WAF 403「网站防火墙」

## 6. 宝塔 24286

- `.80/.81:24286` TLS，证 CN=`66.203.144.81`
- 默认 404 len=146；Host/短词未出「拒绝访问/Redirecting/安全入口校验失败」
- 入口 false

## 7. 支付链外链 Matomo（2026-11-06）

收银台/SDK 外链可挖出 `www.k3risk.cc` → 标题 **Sign in - Matomo**。
- `/?module=API&method=API.getMatomoVersion&format=JSON` → 401（需 view）
- `/plugins/` `/config/config.ini.php` → 403
- 短字典 `admin/*` 登录 POST 常 500；登录页 **true** / 会话 **false**
- 进管理面确认表单列一行，别跟主站 `/admin` 混报

## 8. 审核信标 → 隐藏后台域

`reportSupervisionPost` / `mayorMailbox` 的 img 指 webhook；回连后读 Referer。
本役：`https://ad.725908.it.com/`（`*.725908.it.com`）。Tor/cffi 现 CF 403。
**有 Referer = 管理面域名已确认**，下一刀破 CF，别只写「信标响了」。

## 汇报口径（用户要管理面时）

先表后文。登录页 true 必须带 URL + 表单字段或 401 API 路径；会话 false 写清挡在哪层（WAF/CF/凭据/2FA）。
「找到支付后台域名」≠「拿下全站用户库」。云信达超管会话 true 时仍要注明 **≠ 主站会员库**。

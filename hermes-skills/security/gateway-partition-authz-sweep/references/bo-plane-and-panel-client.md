# 厂商 BO 平面：从 api-docs 的 servers 泄露走到后台分区

> 场景：品牌站被 CF 挡死、`/admin` 全部 307 到玩家页、玩家身份面已做死。
> 这时后台不在品牌站上 —— 在**技术方自己的根域**下。

## 1. 起点：`servers` 字段泄出内网主机名

每份 `/gtw/<svc>/v3/api-docs` 的 `servers` 数组会带真实主机名：

```json
"servers": [{"url": "https://prod-eai.<vendor>.local"}]
```

把 `.local` 换成 `.com` / 直接 dig，经常就是一个**公网可达、且绕过网关**的主机。

判别「这是不是真后端直连」：给同一个端点同时打主站和这个主机，

- 主站：网关兜底 `{"code":"999999"}`
- 直连：**Spring 原生错误 JSON**（带 `timestamp` / `requestId` / `path`）

两者不同 ⇒ 确实绕过了网关，后续所有探索都在直连上做（少了网关一层限流和鉴权）。

## 2. 厂商根域的字典型枚举

品牌域通常**一个子域都没有**（连 `www` 都不解析），那是假象不是死路。真正的资产在厂商根域：

```
prod-<svc>.<vendor>    uat-<svc>.<vendor>    <vendor> 本身
dev-/sit-/stage-<svc>.<vendor>
bo / backoffice / admin / manage / console / ops
cdn / img / static / files / oss / s3
```

实测一次拿到：

| 主机 | 价值 |
|---|---|
| `prod-backoffice.<vendor>` | **运营后台 SPA**（标题常是 “Whitelabel System”） |
| `uat-backoffice.<vendor>` | 第二个环境，同一个 client、**同一个用户库** |
| `uat-eai.<vendor>` | UAT 网关 |
| `<other-brand>.<vendor>` | 兄弟租户站，配置常更旧 |
| `cdn.<vendor>` | S3/MinIO 端点（回 `NoSuchBucket` 会回显 bucket 名） |

**注意假目标**：有些厂商域是泛解析（所有随机子域都回同一个 4 个 IP），先发一个随机名做对照。

## 3. 面板 bundle 里抠 oauth2 client

后台 SPA 的索引页会引用主 bundle：

```
GET /assets/index-<hash>-<ts>.js
```

在这个文件里直接 grep：

```
username:           password:
client_secret       Basic 
Authorization       oauth2/token
```

典型命中：`username:"<vendor>-bo-app", password:"<32 位随机串>"`。
**这个 client 是后台专属的**，和玩家 client（`<vendor>-prtl-app`）不同 —— 网关按 client 分域，
所以玩家 token 打后台端点才回 `999970`。

## 4. 真实登录时序在懒加载 chunk 里，不在主 bundle

主 bundle 只有 axios 封装和路由表。登录页是独立 chunk：

```
LoginPage-<hash>.js    JobConfiguration-<hash>.js    SfmUpload-<hash>.js
```

从 main bundle 里找 chunk 清单（webpack/vite manifest 或 `__v` 映射），把 `LoginPage-*.js` 拉下来
摊平，才能看到真正顺序：

```js
const r = await twoFA({username, password});          // 先二次验证
const {prcdTwoFa, twoFaQrCodeUrl} = r.data;
prcdTwoFa && twoFaQrCodeUrl ? 绑二维码
 : prcdTwoFa ? 输 6 位码
 : 直接取 token
```

即 `POST /usr/public/two-fa-auth` **先于** `POST /auth/oauth2/token`。

## 5. token 请求的完整形态

```http
POST /gtw/auth/oauth2/token
Authorization: Basic base64(<client>:<secret>)
Content-Type: application/x-www-form-urlencoded

grant_type=password&username=<u>&password=<p>&fingerprint=<visitorId>
```

`fingerprint` 是设备指纹（fingerprintjs 的 `visitorId`），缺了可能报参数错。

## 6. 锁号策略：先测，再决定要不要爆

用错误码差异做**用户枚举**（1 次/号，不会触发锁）：

- `20001` → 用户**存在**、密码错
- `999999` → 用户不存在（或泛化错误）

然后用一个不存在的号测锁阈值：连续错 N 次看第几次变 `20007 ... locked after N incorrect
password attempts`。实测这个家族是 **3 次**，且：

- 状态字段出现 `L`（Locked），**不会自动解锁**
- **恢复密码的路由根本没实现**（i18n 只有文案，`/forget`、`/reset` 全 404）

⇒ 结论：**不可爆破**。猜错 3 次 = 永久废掉客户的管理员账号，属于不可接受的附带损害。
把它写成「已证明不可行」的结论，价值大于硬爆。

## 7. 后台域的其它面（同一次侦察顺带拿到的）

- **对象存储代理匿名可写**：`PUT /gtw/img/prod/x.html` → 200，`Content-Type` 可控，
  且同一个 key 在后台域可访问 ⇒ 后台 origin 上的任意 JS 托管。验证见主卡 §8。
- **Turnstile 有域名白名单**：同一个 site key 在品牌域渲染失败、在后台域能过。
  需要过验证码的注册口，必须在受信域名下用真浏览器跑。
- **`/gtw/img/` 的 key 穿越**被 CF + nginx 双重拦（CF 返 400，nginx 返 403 默认页）。
  分清这两个响应体，别一律叫「被 WAF 拦」。

## 8. 没打穿时怎么写

按这个口径，不要吹：

> 已取得后台 client、后台分区端点清单（含改任意密码/建股东/建定时任务三个原语）、
> 后台 origin 的任意 JS 托管能力。**未取得后台会话**：登录 3 次即永久锁且无找回密码路由，
> 该面判定为不可爆破；后台会话是接 `/usr`、`/job` 两条 RCE 链的唯一前置，目前缺口在此。

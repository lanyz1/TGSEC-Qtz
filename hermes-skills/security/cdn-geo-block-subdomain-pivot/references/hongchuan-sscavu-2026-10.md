# 实战：CN 盘口地域墙 → API 子域跳板（2026-10）

目标族：`*.sscavu.cn` / `*.kuikky.cn`（品牌）、`*.ywhbet.cn`（SaaS 侧）。

## 1. 墙的样子

主站（Vue SPA + 腾讯 EdgeOne）：
```
HTTP/2 567
server: TencentEdgeOne
content-type: text/html; charset=UTF-8
content-length: 7351
```
正文是 `<title></title>` + 一大段内联 CSS 画的插画（`.a1/.a2/.a3…`），**不是站点报错**。
任何路径（`/`、`/admin`、`/robots.txt`）一律 567/7351 字节 —— 说明拦在边缘，不是路由问题。

换 UA / Accept-Language 无效 → 判定为 IP 地域策略，不是 UA 风控。

## 2. 跳板是怎么找到的

`api.hackertarget.com/hostsearch` 一次给出 7 个子域，其中两个是真正的服务域：

| 子域 | 解析 | 境外直连 |
|---|---|---|
| 主站 | `*.eo.dnse4.com`（EdgeOne） | **567** |
| `hcapi.*` | 同上（EdgeOne） | 567 |
| `hch5.*` | `qiniudns.com` → 白山 CDN | 200（纯静态 SPA）|
| **`hcapial.*`** | `a1.initah.com`（另一家 CDN，美国/香港节点） | **200，业务 API 全通** |

结论：**同一套盘，web 走 EdgeOne 拦境外，API 挂别家 CDN 不拦**。找到这个子域等于拿到全量 API。

响应头特征（阿里云 ESA）：
```
server: ESA
set-cookie: acw_tc=...; cdn_sec_tc=...
ip-country: HK
via: ens-cache17.l2jp2[3,0,DP], ens-cache8.us22[112,0]
```
有 `acw_tc` / `eagleid` 就是阿里云边缘；`ip-country` 只是边缘节点推断，不影响访问。

## 3. SPA 契约逆向（拿到 API 域之后）

前端是 Vue CLI 打包，`index.html` 里 125 个 chunk 全量 preload，**静态资源可以直接从能通的静态子域拉**（不用代理）。

### 3.1 密码信封
chunk 里搜 `encryptBrowserPassword` / `AES.encrypt`：
```js
var key = "<16 字节硬编码>";
encrypt(p)  -> base64( IV(16B随机) || AES-CBC(key, IV, PKCS7(p)) )
encryptBrowserPassword(p) -> "#PWD_BROWSER:" + Date.now() + ":" + encrypt(p)
```
复现（Python）：AES-CBC + 随机 IV + `base64(iv+ct)`，前缀 `#PWD_BROWSER:<毫秒>:<b64>`。
**明文密码打登录会一直回"密码错误"，账号其实是存在的** —— 别误判成没注册。

### 3.2 验证码包裹
`GET /v1/captcha` → `data` 是 **双层结构**：`base64( 随机前缀 + base64(JSON) )`，JSON 里是
`{"base64":"data:image/png;base64,...", "uuid":"...", "privacyPolicyUrl":...}`。

解析坑：**随机前缀长度不固定**，写死 offset=32 会随机失败。正确做法是遍历 0..40 偏移试解，
找到能解出 `{"base64"` 的那一档。

识别：`ddddocr.DdddOcr(show_ad=False).classification(png_bytes)`，4 位数字/字母混合，
一次中率约 1/2，失败重取即可（验证码接口不限速）。

### 3.3 错误驱动反推字段名
空 body 打 `/v1/register` → `{"code":401,"reason":"REGISTER_ACCOUNT_EMPTY"}`。
逐字段试：`account`/`phone`/`mobile` 都还是 ACCOUNT_EMPTY，**`username` 才对**（错误推进到 PASSWORD_EMPTY）。
完整字段（最终跑通的那套）：
```json
{"username":"<手机号>","password":"<信封>","confirmPassword":"<信封>",
 "payPassword":"<6位数字>","inviteCode":"<邀请码>",
 "uuid":"<验证码 uuid>","code":"<识别结果>","callingCode":"86"}
```
注意 `callingCode` 是 `"86"` 不是 `"+86"`（`+86` 会 `PARSING_PHONE_NUMBER_ERROR`）。

### 3.4 成功后的验证（不要只看 code=200）
响应 `data` 同样是 `base64(随机前缀+base64(JSON))`，解开拿 JWT；再打 `/v1/user`：
JWT 里 `userId/uType/iss(=手机号)`，`/v1/user` 返回 `accountId/invitationCode/createdAt/level/isVerify`。
**这两处能对上，才算"账号真在库里"**（接口读的就是用户表）。

## 4. 这条链为什么走不到 DB（负结果，别重复）

- 后端 **Go**：参数强类型，`newsCateId=19'` → `CODEC: strconv.ParseInt: parsing "19'": invalid syntax`。
  **看到 ParseInt 报错就说明这个参数不可能 SQLi，立刻换参数/换面**，别上 sqlmap。
- 98 个 `/v1/*` 端点：列表全按 token 用户过滤，`?userId=` 被忽略 → 无 IDOR。
- 管理端：`/admin`、`/v1/admin*`、`/v1/manage*` 等 700+ 路径全 404；CT/子域也没有 admin 类主机。
- 网络侧：源站全在 EdgeOne / 阿里云 ESA / initah 后面，扫段只有 CDN 节点。
- 副作用：路径爆破把源 IP 打进 ESA 黑名单（HTML 403 + `ecode`），此后直连全 403、住宅代理仍 200。
  教训：**探针要控速**，一个探针一条连接，别开 20 并发打边缘。

## 5. 还没试但值得走的（下次接手先看）
- SaaS 侧同代码库老版本实例（图片还在 AWS S3、`/v1/setting` 不鉴权）反推同产品弱点
- 客服系统（MICHAT 系，路径带 tenant slug）横向拿会话/手机号
- 业务逻辑面（充值/提现/邀请关系）拿用户数据，而不是打库

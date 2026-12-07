# 域名池 + 入口页设备凭证（白标盘镜像舰队）

大量 CN 白标平台（资金盘 / 号商 / 博彩 / IM）为了抗封，前端不是单一域名，而是**一池镜像域 + 一个独立的中转入口页**。
这一层同时是攻击面（未授权泄露整池域名）和归因证据（域池成员跨年份复用同一个老域）。

## 1. 发现：管理端与公开端各有一份域池

| 位置 | 鉴权 | 返回 |
|---|---|---|
| `GET  /api/admin/domain-pools`（管理端资源） | 需 token | 全量 CRUD，含未上线域 |
| `GET  /api/entry/domains`（公开） | **无** | 当前在用 + 备用 + 入口 |
| `POST /api/common/config`（公开） | **无** | `client_base_url` / `download_url_*` / 客服地址 |

公开端形状：

```json
{"status_code":200,"data":{
  "domain":  "web.<primary>.com",
  "backups": ["web.<b1>.com","web.<b2>.com","web.<b3>.com"],
  "entry":   "web.<entry>.com"
},"message":"操作成功"}
```

拿到后立刻做三件事：

1. 每个域逐个探活 + 抓 `<title>` + 内容长度。镜像舰队里常混着**不同版本**的 SPA（本案主要镜像 13,723B，入口域 20,614B——入口域多出的 7KB 就是入口页自身的内联脚本）。
2. 把域名池里的每个 apex 当一个**独立目标**：子域枚举 + whois 注册日期 + NS 对。同池域常在同一天、同一注册商、间隔数秒注册（批量脚本），这是运营方指纹。
3. 攻击**最新注册**的那个镜像。老域挂了多年 WAF/限流规则，新域（本案注册仅 4 天）往往还没堆完防护。

## 2. 入口页：独立 HTML，不是 SPA 的一部分

入口域返回的是**手写内联 HTML**（非 Vite/SPA），全部配置都在 `<script>` 里明文可读：

```js
var API_BASES = ['https://api.<primary>.com'];   // 不随客户端域变化的固定接口域
var FALLBACK_DOMAINS = ['web.<b1>.com','web.<b2>.com'];
var PROBE_PATH = '/static/logo.png';             // 用一个小文件测域活
var CACHE_KEY = 'entry_domains_v1';
var DEV_KEY   = 'entry_dev_token';   // 设备凭证 = 这台浏览器最近登录的人
var EID_KEY   = 'entry_eid';         // 32 位 alnum 浏览器标识（防串号）
var LANG_KEY  = 'entry_lang';
var API_TIMEOUT = 6000;
```

注释常直接点出后端类名与初始化脚本路径（本案 `EntryLoginService`、`database/scripts/init_domain_pool.php`），用它反推后端模块与是否开源模板。

## 3. 换域免重登：完整三跳契约

```
① 客户端登录成功
     → 跳 https://<entry-domain>/#__dsave=<code>&back=<原地址>&lang=<lang>
② 入口页 POST /api/entry/device-claim {code, back, browser_id}
     → 存 localStorage entry_dev_token（该浏览器最近登录的人）
③ 之后每次换域 POST /api/entry/login-code {device_token, browser_id}
     → {status_code:200, data:{code:<ott>}, loggedOut?:bool}
     → 客户端用 ott 完成登录；loggedOut=true 表示凭证已作废（退出/被踢/改密/同浏览器换人）
```

会员端 bundle 里的对应实现叫 `ensureEntryDevice()`：读 `token` + `userInfo.id`，3.6 分钟（216000ms）缓存，调 `apiEntryDomains()` 取 entry 域，再调 `apiEntryDeviceCheck({tokenAuth:true, device_id})` 校验，失败则写 `entry_pending` 待跳转。

## 4. 两个未授权端点，但都是死路（先验后断）

`device-claim` 与 `login-code` **不要求 token**，回 `400 {"message":"invalid"}`。

**这是纯布尔返回，无法 fuzz。** 实测覆盖：

- code 长度 6 / 8 / 16 / 16hex / 24 / 32 / 32hex / 40 / 40hex / 64 / 64hex / JWT 三段 / UUID
- `browser_id` 16/32/64 alnum、8 位、80 位、空串、缺字段
- `back` 上投 SQLi（`'; DROP TABLE--`）、XSS（`javascript:`）、开放跳转（`//evil.com`）、路径穿越（`/../../admin`）
- 全部同一句 `invalid`：**既不回「缺少字段」，也不回「格式错误」，更不回 SQL 报错** ⇒ 服务端只做一次查表判定并统一拒绝，没有可用的 oracle，也没有注入面。

结论：这两个端点只能靠**真实 code / device_token** 通过。两者都由原生 APP 在登录后取得，H5 侧不存在。不要在这上面继续投时间——判定「格式不可 fuzz」本身就是结论。

## 5. 判定：能不能从域池侧突破

按序自问，全部为否就转主目标：

1. `login-code` 的 `device_token` 是否在已拖到的会员表里？→ 查用户表有无 `device*` / `token` / `entry*` 字段（本案 0）。
2. 域池里的入口域是否与主站共享后端？→ 比 `POST /api/common/config` 在两个域的返回：**逐字节相同（连 `user_default_avatar` 的随机文件名都一样）= 同一后端同一库**，不是新入口而是同一面。
3. 镜像域里是否有非 CF 直连？→ 全 CF 就断。

## 6. 归因副产品（比漏洞更值钱）

- **NS 对 = 运营方指纹。** 同一个人所有域共用同一对 `*.ns.cloudflare.com`（本案 `DOUG`/`PENNY` 覆盖 10 个跨业务域）；换了一对（`JAVON`/`JULE`）就是另一个 CF 账号、另一批人。whois 的 `Name Server` 字段是免费的主体聚类键。
- **注册日期聚类。** 同一批脚本注册的域，创建时间落在同一分钟内的不同秒。
- **老域复用 = 跨十年同一运营方。** 域池里出现一个 2015 年注册的域时，去 Wayback 取它的历史快照：本案该域 2016 年是「XX创投」P2P 理财站，页脚 ICP 备案号 + `<meta name="author">` 直接指向建站公司 —— 把 2026 年的资金盘和 2012 年注册的软件公司连成一条链。

## 7. 通配 DNS 下的子域判别

CF 前置 + `*.apex` 通配时，**任意子域都回 200**，不能按状态码判存在。按内容判：

```bash
for s in admin api web manage backend console panel agent dashboard m test dev staging; do
  body=$(curl -s -k --max-time 5 "https://$s.$apex/")
  printf '%-22s %-6s %s\n' "$s.$apex" "${#body}" "$(echo "$body" | grep -oE '<title>[^<]*' | head -1)"
done
```

- `138B` + `<title>404 Not Found` = nginx 默认页，子域不存在
- `70,584B` + JSON = 真 API 域
- `13,723B` + `FaceBook Ad Center` = SPA 镜像
- `604B` + 公司标语 = **门面站**（最容易被忽略，常带官方公司叙事、合作方案、联系方式）
- `20,614B` + 内联脚本 = 入口页

长度比状态码可靠；同长度不同 hash 才是同一版本的两个域。

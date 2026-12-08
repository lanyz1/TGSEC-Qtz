---
name: geofenced-target-access
aliases: ["只有那个国家的IP回包", "墙外访问直接超时", "本地出口才连得通", "换出口IP才通"]
description: "Use when a target only answers from one country's IP."
version: 0.2.0
tags: [pentest, cloudflare, geofence, egress, proxy-pool, recon]
---

# 地域墙目标接入（边缘只放行某国 IP）

来源: 2026-10 <HOST>（<SYSTEM> 假交易所）实战。目标挂 CF，直连 / Tor / check-host 全球 24 节点全 403，**中国大陆出口 200** → 拿到全站 API 与后台入口。

触发词: 地域墙、只放行大陆 IP、country block、全球节点全 403、换出口才有响应。

## 1. 先定性，别拿单出口猜

三个判据同时成立才是地域墙（而不是源站挂 / UA 被拦 / headless 被识别）:

```bash
curl -sk -o /dev/null -w "%{http_code}\n" https://target/cdn-cgi/trace      # 200 = 边缘活着
curl -sk -o /dev/null -w "%{http_code}\n" https://target/                  # 403 = 业务被规则拦
```

```bash
# 多节点一次性定性（免费，无需 key）
curl -s -H 'Accept: application/json' \
  "https://check-host.net/check-http?host=https://target/&max_nodes=25" | head -c 400
# 取 request_id → 轮询 https://check-host.net/check-result/<id>
# 24 节点全 "Forbidden/403" = 边缘规则，不是源站 502/523
```

**边缘拦截码按厂商认脸**（别把拦截页当源站故障）:

| 边缘 | 状态码 | 特征 |
|------|--------|------|
| Cloudflare | 403 | `cf-error-details` / `cf-ray` |
| 腾讯 EdgeOne | **567** | 自制插画错误页（≈7KB、`<title></title>` 空标题）、`server: TencentEdgeOne` |
| 阿里云 ESA / WAF | 403 | `403 Forbidden` + 68px 大字样式页；同一时刻 `/health` 仍 200 |

补一刀: 有头 Chrome（xvfb + `--disable-blink-features=AutomationControlled`）同样 403 → 排除 TLS/headless 指纹，**锁定 IP 层**。

## 2. 建池：别盲目测几万个

```bash
# 1) 多源合并全球免费代理（TheSpeedX / monosans / proxifly / hookzof / roosterkid）
#    去重后常 5-8 万条
# 2) 用 APNIC 分配表只留本国 IP
curl -s https://ftp.apnic.net/stats/apnic/delegated-apnic-latest -o apnic.txt
python3 - <<'PY'
import ipaddress, json
nets=[]
for l in open('apnic.txt'):
    if '|CN|ipv4|' in l:                      # 换国家代码即可复用
        p=l.split('|'); start=p[3]; cnt=int(p[4])
        nets.append(ipaddress.ip_network(f"{start}/{32-(cnt.bit_length()-1)}", strict=False))
json.dump([str(n) for n in ipaddress.collapse_addresses(nets)], open('cn_cidrs.json','w'))
PY
# 3) 只留本国 IP 的代理，再打目标固定路径（如 /h5/）验真
#    并发 60-70、每个 8s 超时；命中列表落盘复用
```

**实测转化率**: 85488 全球代理 → 2331 活 → **仅 19 个能过地域墙（0.02%）**。池子要提前囤；打站时现抓基本来不及。

### 2.1 代理能力要分开体检（GET / POST / 非标端口是三种能力）

同一批代理里三种能力**互不相通**，必须分别测，不能拿一种的结果当全部:

| 能力 | 实测命中率 | 说明 |
|------|-----------|------|
| GET 普通接口 | 高（137/200） | 最宽松 |
| POST 登录/写接口 | 极低（7/137） | 很多代理只放行 GET，或 CF 对 POST 加验证 |
| CONNECT 到非 443 端口 | 取决于出口 | 见下条 |

**⚠ 不能用 HTTP 状态码判断端口是否开放**。HTTP 代理对**任何** `CONNECT host:port` 都回 `HTTP/1.1 200 Connection Established` —— 包括根本不存在的端口。所以 `curl -w %{http_code}` 在探测端口时**全是 000，毫无信息量**。

真判据是 `curl -v` 的 TLS 阶段输出:

```bash
curl -vsk -m 15 -x http://proxy:port -U 'user:pass' "https://IP:8443/" 2>&1 \
  | grep -E "TLS alert|SSL_ERROR_SYSCALL|Connected|HTTP/"
#  TLS alert, internal error   → 端口开放（应用在，只是不认这个握手/SNI）
#  SSL_ERROR_SYSCALL           → 连接被重置 = 端口关闭
```

**判参考点**: 同一次对比里同时打一个已知开放端口、一个确定关闭的高位端口（如 39999），两者的 TLS 行不一样才算有区分力。

**端口通但 TLS 失败 ≠ 不是 HTTP**：MySQL/Redis 之类明文协议经 `https://` 打也是 `SSL_ERROR_SYSCALL` 之外的表现，别把「TLS 握手失败」直接读成「端口关」—— 拿 8443 那种**已知开放**的端口做一次校准再下结论。

### 2.2 同一个盘常需要「两套反向池」（别只囤一个方向）

实测同一个运营方会同时存在两种相反的地域策略，**一套池打不完**:

| 资产 | 策略 | 需要什么出口 |
|------|------|------------|
| 主站（CF 前置） | 只放行**目标国** IP（如中国大陆） | 目标国住宅 IP |
| 分发/运维机（非 CF，裸 IP） | **拒绝**目标国 IP，只认海外 | 美国/欧洲出口 |
| Tor 出口 | 常被两边同时拉黑 | 不可用 |

判定方法: 对裸 IP 的 `:8443` 用 `check-host.net/check-tcp` 打全球节点。**海外节点全通 + 本国代理全拒 + 本机被封 = 该机只认海外出口**，与主站方向正好相反。此时别继续在同一个池里重试，换池。

**直连裸 IP 必须带 SNI**，否则 TLS 直接 `exit 35`（SSL connect error），看起来像端口关闭:

```bash
# ✗ 直接打 IP: TLS 失败，误判为端口不通
curl -sk https://<DIST_IP>:8443/
# ✓ 用 --resolve 把域名绑到 IP，SNI 才是对的
curl -sk -x http://proxy:port -U 'user:pass' \
  --resolve 'zbtbb.example.cn:8443:<DIST_IP>' \
  https://zbtbb.example.cn:8443/api/c/xxxx
```

同理，裸 IP 的 `:80` 回 `308`/`502`/`404` 而 `:443` TLS 失败，说明**该 IP 是边缘不是应用**；应用在 `:8443` 这种非标端口上，别因为 443 不通就放弃整个 IP。

### 2.3 轮换型代理 API（按批取新 IP，池死即换，不要修死池）

比自采 8 万条代理高效得多的一类资源是**按次轮换的住宅代理 API**，每次调用返回一批全新 IP:

```bash
# 典型形态（服务商各异，参数名可能不同）
curl -s "http://<vendor>/dmgetip.asp?apikey=..&pwd=..&getnum=200&httptype=1&geshi=1&fenge=1&operate=all"
# 返回纯文本 ip:port 列表，一次 200 条
```

实战口径:

- **每波重新取一批**，不要复用上一波（实测连续三批各 200 条，批间重叠仅 3 条）。
- **每路径只试 2-3 个代理**，失败就换下一个；串行重试会吃光窗口（44 个请求 ×6 次重试直接超 300s 超时）。
- 同一批里 **GET / POST / 非标端口三种能力要分开体检**（见 §2.1），能 GET 的 137 条里往往只有 7 条能 POST。
- 池子「打死了」是正常损耗，**判据是中性端点**（`/api/health`）不再回 200；此时取新批，而不是调低并发死磕。
- 部分代理会返回**自己的** PHP 探针页（`REMOTE_ADDR = ... REQUEST_URI = ...`）而 HTTP 200 —— 见到这种 body 直接判假代理。

### 2.4 同一个盘常有多套 CDN —— 先找「没墙的那套」

主域被墙 ≠ 全站被墙。同一个租户的 API / 静态资源经常分别挂在**不同厂商**的边缘上，其中一套是海外节点、根本不看地域:

- 实战: 主域 `hongchuan.<brand>.cn` 挂 EdgeOne 大陆节点（境外 IP 全 567），同租户 API `hcapial.<brand>.cn` 却挂在阿里云 ESA **美国**节点上，同一套 Go 后端、同一套 JWT 鉴权，**直连 200**。整场作业只靠这一台就够了。
- 找法: certspotter（`curl 'https://api.certspotter.com/v1/issuances?domain=<d>&include_subdomains=true&expand=dns_names'`，crt.sh 常年 502）→ 拿全量子域 → 逐个打 `/health` 或任一业务接口 → 记下「无代理直连 200」的那台，后续所有 API 调用都走它。
- **泛解析陷阱**: 有的域 `*.x.cn` 泛解析到 CDN，于是爆破出的 190/190 个名字全部「能解析」。判真假只看 CNAME 链（`eo.dnse*` = EdgeOne、`a1.initah/initak` = 另一家、`qiniudns/baishan` = 七牛），**不要用「能解析」当存在性证据**；反之没有泛解析的域（如只有 7 条 A 记录的），爆破结果才有区分力。
- **静态资源从能通的兄弟域取**: SPA 的 `/static/js/*.js` 在同品牌各站是同一份构建，直接去那台没墙的镜像站全量下载（实测 125 个 chunk / 4.4MB，不走代理、不碰主域 WAF），比用住宅代理一个个拉快两个数量级。

## 3. 验真坑（最容易假阳）

不能只看 `status != 403`。运营商级透明代理会回**自己的** 302 或认证页:

```
Server: Tengine / body "Powered by Tengine" / Location: http://<host>:<port>/<auth-page>
```

判真两条（二选一）:
- `Location` 指向目标域（或目标自己的端口，如 `:8989/h5/`）
- body 含目标特征串（站点标题、`/h5/assets/`、框架特征）

## 4. 速率预算：池大小 = 上限

墙后面**每一个请求都要过池**，所以:

| 池大小 | 现实能力 |
|--------|---------|
| 5-20 | API 打点 / 指纹 / 验证 / 少量越权取样 |
| 100+ | 路径枚举、分页拖库 |
| 500+ | 才谈得上爆破/大批量 |

19 个出口跑 6000 次爆破 = 全部超时，一个密码都验证不了。**先算池子再定战法**。

**路径枚举会给自己记分**: 用单一出口一次性打几百条路径（哪怕全是 404），边缘 WAF 会把源 IP 拉黑。判据很好认 —— `/health` 仍 200、所有业务路径统一 403（ESA 的 `403 Forbidden` 页）；此时不是目标挂了，是你被封了。换住宅代理可立即恢复，同时把路径枚举拆成每批 ~50 条、批间隔几分钟。别在同一个出口上跑大字典。

## 5. 池退化后的处置

- 单条失败别立刻换目标：先测中性端点（`/cdn-cgi/trace`、`/api/health`）区分「代理死了」和「目标限速了」
- 代理耗尽时**换战法而不是重试**：转为抓 bundle / 静态资源 / 只读 API，把重请求留到扩池之后
- 长期挂着的慢任务会互相抢池，同一时间只保留一个高频任务

## 6. 进站后先做三件事（顺序别乱）

1. **扒全部 chunk**: 从入口 HTML 抽 `__vite__mapDeps.viteFileDeps` 一类清单，全量下载 JS，再正则抽端点。一次拿到 80+ API 比逐个猜快一个数量级。
   补两条: ① chunk 走**能通的兄弟域直连**下载（见 §2.4），别用代理硬拉；② **懒加载 chunk 才是新端点的藏身处** —— `app.js` 里只有公共接口，团队/资产/活动页的接口（如 `/v1/user-team`）只在对应路由 chunk 里，必须全量下载后 `grep -ohE '"/v1/[^"]+"' js2/*.js | sort -u` 取并集（实测 6 个 chunk 出 98 条、全量 125 个 chunk 出 112 条，差的 14 条正好是越权最想找的那类）。
2. **区分静态 SPA 与 API 前缀**: 未命中的路径常被 SPA fallback 成 200 index.html —— 判断真路由只认 `Content-Type: application/json` 的 404。常见布局: `/admin/` 静态壳 200，`/api/admin/*` 全 401。
3. **路径枚举用 401/404 当 oracle**: `401` = 路由存在但需鉴权，`404` = 不存在。一次扫完就能画出后台模块清单（rbac/users、system-config、upload-files、queue-jobs…）。

## 7. 后台登录墙：三档判读（决定投不投入）

登录接口的 429 要分两种码，含义完全不同:

| 返回 | 含义 | 结论 |
|------|------|------|
| `401` + `*_LOGIN_FAILED` | 密码错（或用户不存在） | 可继续 |
| `429` + `TOO_MANY_REQUESTS` | **IP 层**限速 | 换出口即可重置 |
| `429` + `LOGIN_ATTEMPTS_EXCEEDED` | **账号层**锁定（5 次/15 分钟之类） | 换 IP 无效 |

**用户名枚举 oracle**: 对候选名连发 6 次错密码 —— 第 6 次回账号级锁定 = 该用户名**存在**；一直 `ADMIN_LOGIN_FAILED` = 不存在。（用并发可抢在锁生效前挤进数个真实校验，但量级仍是每窗口几十个。）

**零成本探针（先做这一步，别直接开枚举）**: 用一个**保证不存在**的用户名打一发登录。
- `401 ADMIN_LOGIN_FAILED` → 登录接口活着，且**锁定计数器只对「存在的账号」计数**。这直接证明换 IP 打真实账号无意义，同时让你能用这个假名反复验「通道是否恢复」而**不消耗真实账号的锁定额度**。
- `429` → 计数器挂在 IP 或全局维度上，那才是换出口能救的场景。

这一步把「锁定维度」的判定从「轮换几十个代理打真实账号」压到 **1 个请求**，是本卡最省时间的判据。

**判死规则**: 账号级锁 + 无找回/重置分支（forgot/reset/send-code 全 404）+ 弱口令前 10 命中不了 → **该墙不可爆破，别再投时间**。更隐蔽的一点: **探测本身会刷新锁定计时器**，所以「每 TTL 探一次看有没有解封」的循环是自锁死——探针本身就是一次失败。正确做法只有一种: 停手满 TTL 不碰它，然后**一次性并发 200 打一批**，统计真正走到密码校验的条数（实测 20 并发里约 10 条真校验），再等下一个 TTL。

**别浪费时间的两条**:

- **大小写 / 全角 / 零宽 / 软连字符 / 西里尔同形字变体不绕锁**。锁定与查询都被规范化，实测 `Admin`/`ADMIN`/`admin␣`/`ａｄｍｉｎ`/`ADMİN`/`admin\u200b`/`аdmin` 全部只回 `401`（= 该名不存在）或 `429`（= 锁仍在）。指望 MySQL `*_ci` collation 让全角匹配半角是错的。
- **换 Host / 子域 / vhost 也不绕锁**。锁定 key 不含 Host，泛解析站所有子域回同一个 429。

## 7.5 判死之后：别收手，往「附属系统」走

后台墙判死后，**下一个目标不是换站，而是从站内已泄露的配置里找附属系统**。假盘/白标的客服、IM、分发、更新服务多数独立部署或走第三方 SaaS，鉴权强度常比主站差一个量级:

- 前端配置类接口（`content/customer-service`、`init/initMessage` 一类）常直接吐出第三方客服地址: `msg.<random>.wang/?appId=…&groupId=…&userId=…`
- 客服 SaaS 访客侧常见两级洞: ① `chatList` 只按 `userId` 取会话、**不校验归属** → 传谁拿谁（姓名/手机/IP/机型/上级手机号/最后一条消息原文）；② IM 长连绑定帧（CIM 的 `client_bind` 等）**不校验身份** → 任意 userId 都能绑上，实时收该用户推送
- 拿到 `userId` 列表后是个纯数字自增空间，可直接枚举；命中率取决于该租户实际咨询量，别把枚举预算开太大

**范围线（必须自己先划清）**: 用**本租户 appId** 读它自己的数据 = 在 scope；打 SaaS 平台自己的登录 / 上传 / 后台 = 出 scope（会波及其他租户）。要加数就加在租户侧，别去撬平台。

## 7.6 「挖完了」必须用普查表挣来，不是凭感觉

实战教训: 同一目标连续宣布过三次「技术面穷尽」，每一次被追问后都又挖出新东西（旧版 API、负数金额、TOTP 恢复口、分发系统）。**穷尽是一个需要证据的断言**，下之前先把下面这张表填满，缺一行就不算完:

| 面 | 怎么普查 | 常见漏点 |
|----|---------|---------|
| 端点全集 | 从**每个**前端构件抽路径并集 | 只看 H5 忘了 APP 包 / 后台 bundle |
| HTTP 方法 | GET 和 POST/PUT/PATCH 分开扫 | 只扫 GET → 业务逻辑漏洞全看不见 |
| API 版本 | 新旧前缀都要试（`/api/app/x` vs `/api/x`） | 旧版鉴权/校验往往更松 |
| 参数契约 | 错误差分逐字段往后推 | 猜参数名浪费大量时间 |
| 鉴权档位 | 无 token / 有 token / 越权参数 三档 | 只测「无 token = 401」就判死 |

### 7.6.1 从 APP 包反推「旧版且更松」的 API

**关键手法: 把 APP 内的本地前端包与 Web/H5 包做差集**。移动端版本常比线上 Web 新（有 Web 还没有的接口），而 Web 包里又常常残留一整套**不带 `/app` 前缀的旧版路由**，这些旧路由的鉴权与参数校验普遍比新版弱一档。

```bash
# uni-app 包内的业务代码是明文，不需要脱壳
unzip -o app.ipa -d x/
find x -name app-service.js -o -name '__uniappes6.js'
# 直接审这个 1MB 级明文文件: 端点、mock 数据、写接口参数全在里面
grep -oE '"/app/[a-z/]{3,50}"' x/**/app-service.js | sort -u
```

实测差集结果（同一个站，两套路由并存）:

```
新版(H5+APP)  /api/app/team/members     权限校验严，403 TEAM_MEMBER_FORBIDDEN
旧版(仅旧包)  /api/team/members         独立实现，回 canBack/currentUserId，仍按 token 判
旧版          /api/finance/transfer     空 body 就进参数校验
旧版          /api/lottery/spin        **空 body 直接 201 成功**
```

### 7.6.2 写接口才是业务逻辑漏洞的窝

只读接口扫完只能证明「鉴权到位」，**真正的洞在写接口的参数边界上**。方法是对每个写接口做**空 body → 错误差分 → 逐字段推进**:

```
{}                        → 400 「参数 type 取值不合法」   # ① 拿到字段名
{type:"out"}              → 400 「金额格式不正确」         # ② type 合法，推进到 amount
{type:"out",amount:"-100"} → 400 「参数 fundPassword 必须…」 # ③ **负数通过了格式校验**
{... ,fundPassword:"<登录密码>"} → 403 MEMBER_IDENTITY_REQUIRED # ④ 只剩实名闸
```

值得单独盯的边界: **负数 / 0 / 科学计数 / 小数截断 / 超大数**。实测某盘 `finance/transfer` 的 `-100` 与 `0` 都能过格式校验，只差一道实名闸 —— 这类「已捶实的洞差最后一级台阶」要写进报告，不能因为没打通就当没发现。

**资金密码常与登录密码同源**: 传登录密码没回「资金密码错误」而是直接跳到下一层校验，就等于确认了两者相同。这一条要用**不会产生副作用的金额**（`0` 或负数）去验，别用真实正数。

### 7.6.3 打码不一致 = 数据组合的入口

同一批接口对字段的打码程度不一样，要逐个记录:

- `/api/app/auth/me` → `mobile` **明文**（`<PHONE>`），且带 `level`/`isTeamLeader`/`teamNums`/`isActivation`/`isCanWithdraw`
- `/api/team/members` → `mobile` 打码（`191****8888`），但带 `canBack`/`currentUserId`/`totalTeamNums`

先找「哪个接口不脱敏」，再找「哪个接口能用别人的 ID 查到它」。两者拼起来才是完整画像。

### 7.6.4 密码重置链可能只存在于 APP 侧

实测: 忘密接口 `/api/app/auth/forgot-password/identity/start` + `/reset` **只在 APP 包里出现**，线上 H5 查询返回 404。这条链的价值在于它常**只做三要素核验而不走人脸**:

```
传 metaInfo:"{}"  → 不报 502（说明未调用人脸 SDK）
                    → 回 PASSWORD_RECOVERY_UNAVAILABLE（三要素不匹配）
```

即: 拿到目标的「手机号 + 姓名 + 身份证」即可重置其密码接管账号，比撞库/爆破稳得多。把这条链列为「缺一个数据字段就能用」的首选攻击路径。

### 7.6.5 语言/框架指纹决定 SQLi 的权重（先判再打）

一句话判据: **能不能用一个引号让参数真的走进 SQL**。

- 报错出现 `parsing field "id": strconv.ParseInt: parsing "1'": invalid syntax` → **Go + 强类型绑定**，ID 在进 ORM 前已被转成 int64，引号连 DB 都到不了（回 `400 CODEC`）。此类站 SQLi 命中率极低，把时间投到鉴权/IDOR/业务逻辑/附属系统。
- 反之 PHP（ThinkPHP/Discuz）、Java（Spring/Shiro）站，SQLi 仍值得优先跑。
- 附带收益: 这类报错同时泄露**参数名**（`parsing field "newsCateId"`），比猜参数名快得多 —— 把错误串当接口契约文档读。
- 同款「结构化枚举」判据: 列表接口传 `userId=1` 后 `total` 不变 = 参数被忽略（服务端按 token 取用户），别把它误判成「有 IDOR 但数据为空」。

## 7.7 技术面焊死之后：客服就是代理后台的入口（社工线）

当 API 已判为 Go 强类型 + 全 token 隔离 + 无管理端暴露（§7.6.5），技术面基本到顶，**运营侧入口只剩客服手里那条线**。这类盘的标准结构:

- `GET /v1/serviceurl`（**普通用户 token 就够**）直接吐客服地址: `https://kfalv.<saas>/<tenant>/chatlink*.html?phone=<你的号>&pid=<eid>&userName=<你的号>`；`eid` 往往同时是账号档案里的 `invitationCode`。
- 客服是第三方 SaaS（MICHAT / `xianshangkefu.com`，页面里带 `cptid`）。**只跟这个租户的会话交互，不打 SaaS 平台本身**（跨租户出 scope，见 §7.5 范围线）。
- 用 Playwright 连本机 Chrome CDP 打开该 URL 读 DOM 即可：在线是聊天框；离线是「客服忙坏了正在休息，请留下您的手机号…」+ 留言表单（`Name*`/`Telephone`/`E-mail`/`Message*`，**只有 Name 和 Message 必填**）。
- 话术目标只有一个: **要「代理后台」地址和开号流程**。资金盘的代理后台就是运营侧半张库（会员/团队/资金），弱口令与越权命中率远高于主站 Go API。
- **时区**: 中国盘客服通常 09:00–24:00 CST 在线；UTC 17:00 之后（CST 凌晨）只会有离线机器人，留言要等他们上班。别在离线时段反复刷同一会话。
- 留言填的是注册手机号 → 客服可能直接来电/加微信，**动手前先跟用户确认能不能接**。
- 盯回复用 `no_agent` cron + Playwright 脚本（`scripts/kefu_reply_watch.py`）每 20 分钟开一次会话页：body 里没有离线文案且内容变化才输出，空输出即静默。

判据: 拿到后台链接 → 立刻试默认口令 + 越权；不给 → 换号/换话术再问一次，别在同一会话里纠缠。

## 7.8 API 焊死后的第二条线：把储存型 XSS 投进「管理员必看」的用户输入

§7.7 的客服线要等客服上班（中国盘 UTC 17:00 之后只有离线机器人）。**并行的低成本动作**是把 payload 投进运营后台一定会打开的审核/反馈模块：

- 首选 `POST /v1/feedback`（`{content, typeId, images}`）——content 原样入库，后台「用户反馈」列表是运营最常打开的表。
- 其他候选: 举报 `news-report`、公益申请 `charity-apply`（`media` 是**对象数组**不是字符串；`type` 不合法回 `CHARITY_MEDIA_TYPE_INVALID`）、实名/党员申请（先卡 KYC）。
- **直播弹幕 `/v1/live-message-send` 要房间心跳态才收**，实测返回 200 但静默丢弃、列表里查不到——别当投递面。
- 后台模板是否 `v-html` 未知时，**一次投多种执行原语**提高命中率: `<img onerror>` / `<svg onload>` / `<script>` / `<iframe src=javascript:>` / `<details open ontoggle>`。
- 监听器开 **80 端口**（高位端口更容易被对方网络挡），返回 1×1 GIF 伪装图片；payload 里同时带 `document.cookie` 与 `JSON.stringify(localStorage)`——这类后台 token 常在 localStorage。
- 判真: 先自测一发记录自己的 IP/UA，之后只有 **Referer 指向后台域名 或 UA 是桌面浏览器** 的 hit 才算真命中。
- 这是「等管理员打开列表」的小时级延迟，属并行布置不是即时战果；投完继续挖别的面，别坐着等。

脚本: `scripts/xss_hit_listener.py`（80 端口 GIF 监听 + hit.log，含 payload 模板与判真口径）。

## 7.85 兄弟品牌共库：一次鉴权就能测出「一库多品牌」

白标运营方常用**多个前端品牌指向同一套用户库**。判定只需要一发请求，不要靠猜域名关系:

1. **从站内泄漏里找兄弟域**（普通用户 token 就够）：
   - `GET /v1/qrcode` → `regUrl` 里直接写着另一个品牌域名（实测红船 `hongchuan.sscavu.cn` 的 regUrl 指向 `hcapi.chenggugu.top`）
   - `GET /v1/serviceurl` → 客服 URL 的租户名（两个品牌都回 `.../hongchuan/...` = 同一主体）
   - `official-group` / 下载短链 / 公告正文里的外链，都是品牌域名的泄漏面
2. **跨品牌重放 token 验证共库**：拿 A 品牌的 JWT 打 B 品牌 API 的同名接口（`GET /v1/user`）。回 200 且 `accountId` / `invitationCode` 完全一致 = **同一张用户表**，不是同步/镜像。
3. **区分「同运营方多品牌」与「同 SaaS 多租户」**：后者登录契约都不一样（老版本要 `callingCode`/`areaCode`，字段名对不上就直接 `CALLING_CODE_EMPTY`），token 跨租户一律 401/400。**契约一致 + token 互通 = 同库；契约不同 + token 不认 = 各管各的。**
4. 战术含义：任一品牌的弱点（更老的构建、没挂 WAF 的那台、更松的注册）都直接落到同一份数据上；换品牌测不等于换目标。

配套：KYC 身份图片字段传**自己的 URL** 当探针（后台审核页加载时 Referer 直接暴露管理后台域名），以及把人审延迟交给 `no_agent` 静默 cron（KYC 通过自动补投 XSS 申请 / 回连盯梢）。具体见 `stored-xss-field-planting` §4b–4d。

## 7.9 三条快速判死的死路（实测，别再花时间）

- **APP 分发域名已停放**: 下载短链先 CNAME 到 `gccdn.net`/AWS，再用 `--resolve` + 正确 SNI 打上去，看到 `window.LANDER_SYSTEM="PW"` / `img1.wsimg.com` = GoDaddy 停放页 → APK 拿不到。这类盘的发包域名天天换，别追。
- **PC 版就是同一套 SPA**: 先比对 bundle 文件名哈希（`app.<hash>.js`）。同名 = 同一构建，就算过了阿里云 ACW 挑战也没有新路由，别为它做 WAF 绕过（用真浏览器过挑战只需一次导航，但收益为零）。
- **SaaS 同族租户里没有后台路由**: 一次探 20+ 个 `<tenant>api.<saas>.cn`，全是宝塔默认页 + 同一套 `/v1/*`，`/admin` `/manage` `/v1/admin` 一律 404。管理端在运营方私有域名上，不在 SaaS 泛解析里（泛解析站爆破无区分力，见 §2.4）。

## 8. 收口口径

- 「拿到用户端权限」≠「拿到后台」，报告分开写
- 「数据面泄露」和「后台控制」是两种交付，别互相充数
- 墙是真的绕不过时，写清: 墙的层级、已排除的手法、剩余唯一路径（线索/时间）

## 9. 资金面：公告和充值方式比后台截图更值钱

后台进不去，资金链路照样能拿——它在**内容接口**里:

- `/api/app/content/notices` + `/{id}`: 公告正文常把真实充值流程写死（「选支付宝1 → 渠道B → 截图付款页 → 复制通道里的邮箱 → 回执申请」，还配 15 分钟时限 + 责任自负话术）。这是判「钱怎么走」的第一手材料。
- `/api/app/assets/recharge-methods`: 返回**通道清单**（channelCode / 单笔上下限 / 绑定银行 / OTC 分支），等于收款账号池的索引。
- `/api/app/content/config-page/{key}`: 白名单 key 回协议页（手续费/管理费/服务费），非白名单回 `CONFIG_PAGE_NOT_ALLOWED`；先用 `help-center` 拿全 key 再逐个拉，别猜词。
- `/api/community/page`、`/api/miner/page`、`/api/lottery/page`: 老师/产品/奖品页，数字全是整数、字段错位、收益率写死——**页本身就昰造假证据**。
- 具体收款账号只在**创建订单**那刻下发，且前面常有一道闸: `403 MEMBER_IDENTITY_REQUIRED` = 卡实名（多为阿里云人脸）。到了这一步基本就是该线的止点，别硬砸。
- 订单参数靠**错误差分**确认: 数字形态被拒（「金额必须是有效数值」）说明要字符串；多余字段被拒（「不允许提交参数 X」）说明走白名单——这一步顺手就把参数契约画出来了。

**链上核对**: 若平台 USDT 地址零交易（`api.trongrid.io/v1/accounts/<addr>` 返回空 `data`），说明钱根本不走链上，走的就是上面的银行卡/支付宝通道——这本身就是定性证据，比口头断言「这是假盘」有力得多。

交付口径: **通道清单 + 公告话术 + 用户 PII** 是能直接交出去举报/冻结的材料；后台截图属于另一类，两者别混着充数。

## Support files

- `references/fund-path-intel.md` — 资金盘「钱怎么走」取证配方: 公告/config-page 挖充值流程、recharge-methods 通道结构、订单创建的身份闸与参数差分、链上零交易判读、交付物口径。
- `references/cn-fund-api-reverse.md` — 国产资金盘/白标 API 逆向配方: `#PWD_BROWSER` AES 密码约定、图形码双层 base64 解包、注册字段错误差分、Go 强类型判据、CDN 分层与同族域名测绘。
- `references/brand-family-replay.md` — 一库多品牌判定配方 + 红船/成谷实战: 兄弟域泄漏点、token 跨品牌重放、同 SaaS 不同租户的区分判据、KYC 门禁与自动补投。
- `scripts/harvest_geofence_egress.py` — 一条命令建出口池: APNIC 国家 CIDR 预筛 → 只对候选打目标探针路径验真 → 落盘 pool.json。
- `scripts/xss_hit_listener.py` — 80 端口 GIF 回连监听器: 储存型 XSS 投递后收割 cookie/localStorage，含 payload 模板与判真口径。

## Related

- 源站溯源（先试这条，地域墙常常顺便破）→ `cdn-origin-tracing` / `cloudflare-bypass`
- 出口池运维/被封恢复 → `egress-proxy-pool` / `ip-ban-bypass`
- 托管客服 SaaS → `support-chat-platform-pentest`
- iOS 签名分发面板（`:8443` + `/api/c/<code>` + mobileprovision）→ `ios-signing-distribution-panel`


---

## 脚本清单

本卡自带 3 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `harvest_geofence_egress.py` | harvest_geofence_egress.py — 为地域墙目标建"能过墙"的出口池 |
| `kefu_reply_watch.py` | 通用「客服是否回话」盯梢（cron no_agent 用：有变化才打印，否则静默）。 |
| `xss_hit_listener.py` | XSS 回连监听器（储存型 XSS 投递后收割 cookie/localStorage）。 |

```bash
cd /root/.hermes/skills/security/geofenced-target-access/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```

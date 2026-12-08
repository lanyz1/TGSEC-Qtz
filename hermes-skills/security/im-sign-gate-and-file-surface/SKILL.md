---
name: im-sign-gate-and-file-surface
aliases: ["附件服务没鉴权能直接下", "自建IM签名网关挡不住", "自建聊天那套带签名网关", "附件服务裸奔能直接下", "请求头签名怎么算出来的"]
description: "Use when 自建 IM 挂 X-Sign 签名网关且附件服务裸奔。"
version: 1.0.0
tags: [im, signature, x-sign, flutter, dart-aot, file-service, autoindex, uid-enum, pii, long-run]
---

# 自建 IM：签名网关 + 附件文件面

这一类（唐僧叨叨/WuKongIM 系、自研 Go IM、Flutter 客户端）的目标结构几乎固定：

```
业务后端 (Laravel/TP)  →  /api/v1/...   掩码数据、社区、团队树
IM 后端   (Go)          →  /api/v1/...   用户搜索、消息、群——前面挂 X-Sign 中间件
附件服务  (Go 静态/OSS) →  /files/...    裸奔，autoindex，路径带 u_<uid>
```

打法顺序要反过来：**先吃裸奔的文件面，再贪签名网关**。签名是硬骨头，文件面是白送的。

## 0. 定型（30 秒）

```
GET /api/v1/any      → {"code":9005,"message":"缺少签名"}   = Go IM + 签名中间件
GET /api/v1/any      → {"message":"Not Found"} 23B          = Laravel 业务后端
GET /any              → 404 page not found（裸文本 19B）      = Go net/http 默认页，不是 Laravel
GET /healthz          → {"status":"ok"}                      = Go 服务存活探针
GET /files/          → 200 + 目录列表                         = 附件服务裸奔
```

> **裸 `404 page not found` 是 Go 的默认页，与 Laravel 的 23B `{"message":"Not Found"}` 不是一回事。**
> 一旦确认是这句，就把 Laravel 那一整套面（`.env` / `_ignition` / `telescope` / `horizon` / `storage/logs` / `.git` / `composer.json`）
> 整组划掉 —— 实测 12 条路径全回这句，白跑一轮。Go 侧真正值得摸的是 `/healthz`、`/debug/pprof/*`、`/debug/vars`、`/metrics`（本类实测全 404，只有 healthz 活着）。
```

- `libapp.so` 里 `strings` 只留得下 `/api/v1` —— Dart AOT 把路由塞进对象池，**别因为 strings 抓不到就以为没有 API**。
- 业务后端和 IM 后端常是两套主机/两套鉴权：业务侧 session cookie 打 IM 侧一律 401/9005。
- **业务后端 `/api/v1/settings` 常常无鉴权，且吐的是「运营方身份指纹」**，开工第一发就拉它：
  `community_download_url`（实测指向同运营方的另一个牌子域名，直接把两个盘口并成一案）、
  `risk_control_enabled`（=0 解释了为什么登录不锁号、申请秒批）、`support_url`（客服 SaaS 租户 ID，
  顺着能摸到客服后台）、`signup_enabled`、各类费率字段。比读 bundle 挖这些快一个数量级。

## 1. 签名头集合：错误阶梯三发定型（不反编译）

中间件按固定顺序校验，每过一关错误文案变一次 —— 把它当 oracle：

| 发法 | 回包 | 得到的信息 |
|---|---|---|
| 裸打 `/api/v1/users/search?keyword=1` | `9005 缺少签名` | 有签名中间件，且裸请求就能走到它 |
| 补 `X-Sign/X-Nonce/X-Timestamp`（ts=秒） | `请求已过期，请检查设备时间` | 头名对上；ts 校验先于签名；单位不是秒 |
| ts 改**毫秒** | `签名校验失败` | **头集合已完整**，只剩 secret/公式 |

三发、三个请求，把「要哪些头 + 时间单位 + 校验顺序」全问出来。同类网关一律先跑这三发，
不要一上来就 blutter。`X-Nonce` 用 16–32 位随机串即可过格式校验。

**但「随机 nonce 能过格式」≠「nonce 能随便重复、抓到的包能重放」——再补两发钉死这件事，
它直接决定后面走「抓包回放」还是「必须让 App 自己发」：**

| 发法 | 回包 | 结论 |
|---|---|---|
| 同一 `(host,path,ts,nonce,sign)` 原样重放 | `9005 请求重复` | **nonce 一次性入库**，抓到的字节在窗口内也只能用一次 |
| 原签名换 path（`/api/v1/app/config` → `/api/v1/app/version?platform=android`） | `9005 签名校验失败` | **path 参与签名**，一对签名绑死在那一个 URL 上 |

两发都中 = 抓包回放彻底死路（只有 nonce 可重复的网关才吃这一套）。此时不破算法也能拿数据的
唯一路线是「把 App 当签名机」——见 §2.2。

**`9005 缺少签名` 不是「路由不存在」**：中间件挂在整个 `/api/v1` 分组前面，
任何路由无签名都回 9005。拿它做路由存在性判断 = 把整张路由表读成 0。

**再花 3 发排掉「已认证就跳过签名」这个常见假设**：分别带 `Authorization: Bearer <垃圾>`、
`X-Forwarded-For: 127.0.0.1`、`X-Real-IP: 127.0.0.1` 各打一发 —— 实测三发全回 `9005 缺少签名`，
说明没有白名单/内网分支，中间件在最前面无例外。附带把 `/api/v1/auth/captcha` 这类「理应免签」的
路由也试一发：实测同样 9005，说明整组无免签口。**这几发是省一整轮爆破的钱，先打再决定要不要啃算法。**

## 2. AOT 密钥爆破的天花板与止损判据

### 2.0 先证伪 oracle，再谈爆破（本类最容易自欺的一步）

爆破命中全靠「回包不同」。**oracle 没能力区分对错签名时，任何 HIT 都是假阳性。**
强制三格对照（三发都必须带**新鲜的毫秒 ts**，否则全落在「过期」档）：

| 格子 | 发法 | 判读 |
|---|---|---|
| A | 不带头 | `9005 缺少签名` |
| B | `X-Sign: deadbeef...`（垃圾） | 必须进到 `签名校验失败` 这一档 |
| C | 真候选签名 | 与 B **同档不同义**才算有效：B=失败、C=200 |

实测踩坑：垃圾签名 + 新鲜 ts 同样回 `请求已过期`，于是爆破脚本把**每一条都记成 HIT**，日志里
「命中模板」看着完美。真相是 **`请求已过期` 优先于签名校验，该响应不携带任何签名对错信息**。
判据：**B 打不出 `签名校验失败`，就说明还没进到签名校验层，此时任何 HIT 一律作废**。
（这条与本卡 §1 的三发阶梯是同一件事的两面：§1 用阶梯问出「要哪些头」，§2.0 用阶梯证明「oracle 睁眼了」。）

标准动作：从 `lib/arm64-v8a/libapp.so` 抽全体 ASCII 候选 `[A-Za-z0-9_\-.]{6,64}`
+ UUID/ULID 形态 → × 公式族（`md5(s+n+t)`、`md5(n+t+s)`、`md5(t+n+s)`、sha1、hmac-sha256，
大小写 + base64 变体）逐条打线上 oracle。

实测天花板：**6,862 候选 × 4 公式 = 27,410 发，0 命中**。原因：Dart AOT 的 secret
可能被切片/拼接/派生（`a+"b"+c` 在常量池里不可见），也可能根本不由字符串常量决定。

**止损判据先问：签名覆盖了哪些字段，以及 nonce 是不是一次性？**
- 只覆盖 `ts+nonce` 且 nonce 可重复 → 抓到一对 `(nonce,ts,sign)` 就能在 ts 容忍窗口内重放，**不用破算法**；
- 覆盖 `path`（换 path 即失败）或 nonce 一次性（同包回放回 `请求重复`）→ **抓包字节没有复用价值**，这条路直接划掉；
  `path+body` 全盖时必须真搞出算法，成本高一个数量级，转 §2.2 运行时。
- 两格都必须实测：同一套代码不同部署的 nonce 策略会不一样，别照着某张卡抄结论。

判明要破算法时，只有两条路（都要真功夫，别再回去扫字符串）：
1. **blutter** 出 `asm/<pkg>/src/**` + `pp.txt` 对象池，定位签名函数引用点（常量？还是由
   `deviceId/appKey/包名` 派生？）；
2. **设备侧 hook**（frida）直接 dump 签名入参与返回值。

### 2.1 静态还原实操（blutter + capstone，实测走到「算法已知」）

- blutter 在 Dart 3.12.2 上 `asm/*.dart` 可能 `size: -1`、函数体为空 —— **换刀不换路**：用 `pp.txt` 的池偏移 + capstone 自己反汇编。
- **定位**：三个签名头名在 `pp.txt` 里连续；紧贴它们的 64 hex 串就是 key。
- **别把池里的 `int 0x40` 当摘要长度**：0x40=64，既可能是 hex 串长度也可能是块长。**判 digest 只看线上 `X-Sign` 的位数**——
  64 hex = 32 字节 = SHA-256 族，128 hex 才是 SHA-512。据此把公式族从 sha512 收窄到 HMAC-SHA256，省掉一整轮误判。
- **找引用点**：池基址 `x27`，形态是 `add xD,x27,#0xc,lsl#12` + `ldr xD,[xD,#0xcXX]`；
  `add` 立即数编码 `0x91000000 | (1<<22) | (imm12<<10) | (27<<5) | Rd`。只扫 `ldr [x27,#0xNNN]` 一定 0 命中（偏移超立即数范围）。
- **读语义**：`/0x3e8` = 毫秒；`mov x2,#0x10` + 逐字节 `f(b,0x100)` = 16 字节随机→32 hex nonce；`cmp keylen,#0x40` + 0x80 缓冲 = 标准 HMAC-SHA256；hex 串先转 `List<int>` = key 是解码后的字节。
- **止损线**：算法/key/编码全对但 msg 拼不出时，实测再打 248 发变体仍全 0 → 转设备 hook，**别继续盲拼**。msg 里的未知段通常是 body 摘要、设备号，或外层传进 `[x29+0x10]` 的参数。
- 完整偏移、命令、语义对照表：`references/flutter-aot-sign-function-recovery.md`。

## 2.2 静态啃不动就上运行时：模拟器抓真包 + 把 App 当签名机

静态 blutter / 常量池 / 拼接爆破合计 **40k+ 组合 0 命中**（25,784 + 26,542 + 2,122 + 650 各轮），
说明 msg 里有池外成分（body 摘要、设备号、外层参数）。**该转运行时，别在原地继续拼。** 实测跑通的一条链：

```
APK 装进 Android x86_64 模拟器（adb root）
  → CA 用 bind-mount 塞进 /system/etc/security/cacerts（绕过 dm-verity 只读）
  → Flutter 不读系统代理：iptables 把 443 全 DNAT 到宿主中继
  → 中继读 ClientHello 的 SNI，再 CONNECT 进 mitmproxy
  → mitmproxy --mode upstream → privoxy → socks5(Tor)
```

一次拿到**带真实 `X-Timestamp`/`X-Nonce`/`X-Sign` 的请求原文**。完整命令、踩坑、可跑脚本：
`references/flutter-app-runtime-capture-and-oracle.md` + `scripts/sni_relay.py`。

拿到之后三件事立刻可做，含金量从低到高：

1. **读响应不读请求**：`/api/v1/app/config` 这类启动配置自带运营方指纹——`share_url`（指向同东家的另一个牌子）、
   `download_url`（新分发域名）、`sms_enabled`、`invite_required`、`hotfix.enabled`、`min_version`、上传白名单。
   价值等同业务侧无鉴权的 `/api/v1/settings`。
2. **改响应解锁 UI**：mitmproxy addon 把 `/api/v1/app/version` 的 `min_version` 改小、`force_update` 改 0，
   **强制更新墙当场让路**，登录/注册页才打得开。不破签名也能进 UI，这是整条链最便宜的一步。
3. **把 App 当签名机（oracle）**：nonce 一次性 + path 参与签名时字节不可复用，但**App 自己发的每一条都合法**。
   用 `uiautomator dump` 解析 bounds 驱动 UI，让它点开每个页面/每条列表，抓包就是这份 API 面的真值。
   **这不是「抓包回放」，是「借它的手发请求」** —— 这个区别决定这条路成不成立。

两条配套硬教训：
- **`libapp.so` 先认 ABI**：`unzip -l base.apk | grep 'lib/'` 看带几个 ABI。本例 `extractNativeLibs=false`、
  安装后 `lib/` 目录为空，但 APK 里**带了 x86_64 的 .so**，所以模拟器里原生跑、不是 ARM 转译。
  **拿 arm64 偏移套 x86_64 的 libapp.so 必然 0 命中**。
- **Dart AOT 字符串走对象池间接引用，静态 xref = 0 是正常现象**：`objdump` 扫 RIP 相对引用找 `X-Sign`/key
  全 0 命中 不代表字符串没被用。别据此判「有另一份 key」。

## 2.3 IM 侧要账号？先看清注册闸门是哪一道

IM 用户库和业务站**是两套**：业务站 27 个能登录的真实账号打 IM 全回 `1001 手机号或密码错误`。
要 IM 账号只能走它自己的注册：

```
GET  /api/v1/auth/captcha   → {"captcha_id":"...","image":"data:image/png;base64,..."}
POST /api/v1/auth/register  → phone / captcha_id / captcha_code / password / invite_code / device_*
```

- **验证码是白送的**：抓包里就是 base64 原图（比截图抠图清晰一个量级），落盘直接喂 ddddocr。
  但**有效期极短**——页面加载→提交超过 ~25s 就 `1007 图形验证码错误或已过期`，人工读图都来不及。
  正确姿势是两段式：`prep`（进注册页、填完四个框、停在提交前）＋ `submit`（拿到码立刻填立刻提交）。
- **`captcha` 失败后 App 会自动重取一张**，可以闭环重试；但**连续 3 发就 `9003 操作过于频繁`**，节奏压到 30–60s 一发。
- **字段名叫「邀请码」，实际校验的是「邀请人 ID」**：回包文案直接写 `1004 邀请人ID无效`。
  实测把业务站 204 个邀请码、附件面泄漏的 9,279 个真实 uid 目录名、小整数 ID、业务站真实手机号全试一遍
  一律 1004 —— 邀请体系独立，**没有已登录用户或运营渠道的样本就进不去**。
  这个结论比继续试码值钱：账号不是猜出来的，是从别处拿到的。

## 2.4 业务站 API 换代：老路由会物理消失，成员身份是最大的一道门

签名卡死后最贵的错觉是「业务站暴露面全封」。同类站在 2026-11 已整体迁到 **v3 命名空间**：
`/api/v1/activity`、`/api/v1/members` 这类老路由返回 Laravel `The route api/v1/activity could not be found.`
—— 不是没权限，是**路由被删了**。当前真路由只在 SPA bundle（`_live_main.js` + `_live_js/*.js`，
grep `v3|communities|teams` 的调用点），按它重建面。

**Laravel 404 两种文案是不同 oracle，先分清再枚举：**

| 回包 | 含义 |
|---|---|
| `The route api/v1/x could not be found.` | 路由不存在，别再打 |
| `{"message":""}`（空串，HTTP 404） | **路由存在、模型绑定/可见性失败** —— 通常只差一个成员身份 |

摸到的 v3 面：`/v3/communities/{id}`、`/apply`、`/activity?page=`、`/invitation`、`/investment-ranking`、
`/investment-records`（发起人门）、`/role-candidates`（发起人门）、`/v3/teams/browse`、`/v3/me`。

**成员身份门（本类通用，三步）：**

1. `GET /v3/communities/{id}` 与 `/activity` 未加入 → 404 空 message；`POST .../apply` **自动秒批**。
2. 个人配额（`personalQuota.basicLimit`）只约束**创建**不约束**加入** —— 单账号连加 6 个全过，可加遍全站 1,446 个。
3. 加入后 detail 给 `officers`（uid+姓名+职务）+ `members`（固定前 15，`page`/`limit` 无效）；
   `activity?page=` 全量可翻，**事件描述里带真实姓名**（"X加入了社区"）。

创建社区是另一道门（`建立社区权益未激活或已到期` → 要真金），别为了 `role-candidates` 去充值。

**团队面完整契约（2026-11 实测）**：`/v3/teams/browse` 只回 ~113–116 个队（`?q=` 搜索不会扩量，`q=1` 才 79），
`/v3/teams` 是 **POST 建队**（GET 回 405 `Supported methods: POST`，且要「黄金合伙人」等级），**不是列表接口** ——
拿它当队伍枚举会一无所获。

入队走 `POST /v3/teams/join`，两个字段互斥，取决于前端拿到的值类型：

```js
me("/v3/teams/join", typeof A == "number" ? {team_id: A} : {token: A})
```

| 字段 | 真实取值 | 校验 |
|---|---|---|
| `team_id` | browse 里的 `join_code`（**6 位数字字符串**；终端/日志打码成 `[PWD]` 恰好证明它是 6+ 位数字） | `digits:6`，int 或补零字符串都过 |
| `token` | 每队 `inviteToken`（**精确 48 字符**，只有入队后 `/v3/teams/{id}` 才返回） | `size:48`，长度不对只回 `validation.size.string` |

- **409 `团队已满员或已开始参与` = 契约全对了**，只是那队不可入。别读成校验失败再回去改 payload。
- 入队后 `/v3/teams/{id}` 给 `members[{id, position, score, name}]`：**`position` 就是层级**（1=队长，2+=成员），
  `name` 带「队长/成员」前缀需剥掉；另含 `investmentDetails[]` 逐条事件（带姓名）与 `product.stages` 资金档。
- **`/v3/teams/{id}` 是成员门禁，不是越权面**：对**没加入**的队直接 GET 一律 `404 {"message":""}`（前端文案「团队不存在或您无权查看」），
  只有入队后同一 URL 才回 `members[]`。实测 428/400/399/1/2 五队全 404 —— 别指望靠 `GET /v3/teams/{id}` 横向枚举别队成员，
  这条路是封死的，想拿成员只能逐个 `join`（而 join 又被 409 挡掉大半）。
- `/v3/teams/{id}/members` **不存在**（404 `could not be found`），成员在 detail 里，别再试子路由。
- **长度类校验用「步进探针」问出真值，别猜**：`validation.size.string` 只告诉你长度不对、不告诉你该多长。
  拿一遍 `len ∈ {4,8,10,16,20,24,28,36,40,48}` 各打一发，**错误文案从 `validation.size.string` 变成业务错误（如「团队不存在，请检查编号」）的那一发就是过的长度**
  （实测 48 才变）。同一招适用所有 Laravel `size:N` token/编号字段，成本十几发，比翻源码或瞎猜快一个数量级。
  配套：`digits:6` 报的是 `请输入六位数字团队编号`，说明是**格式规则**而非长度规则——两种错误文案要分开读。
- 113 个队里 36 个已满/已开始，可入队平均 1–2 人且大量「未实名」——**团队面出不了全站量，别在这里耗**。
- **资金榜口径**：`investment-ranking` 的 `amount` 单位是**分**，直接把 2,003,185,500 读成 20 亿会错两个数量级；
  ÷100 = 2,003 万元。汇报前先拿一个头部值做量级自检。

**限流按 IP 不按账号**：apply 约 4–10 次/窗口，同 IP 换账号照样 429；会话 cookie 不绑 IP。

**复用旧 `LC_SESSION.json` 会让请求「挂住」而不是回 401**（本轮连吃三发的坑）：拿落盘的 session dict 直接
`s.cookies.update(ck)` 再打业务接口，表现为 `ReadTimeout` 20–60s，直连和 Tor 都超时；而**同一个域名裸 `requests.Session()`
  打 `/api/v1/session` 只要 1.1s**。两个伴生症状：① 换域名后 `s.cookies.get("XSRF-TOKEN")` 抛
  `CookieConflictError: There are multiple cookies with name 'XSRF-TOKEN'`（旧 jar 里留着上一个 host 的同名 cookie）；
  ② 419 `CSRF token mismatch`——因为你把**旧的** token 当新 token 用。

  正确姿势：**每次跑批都重新起 session + `/api/v1/session` + login，不要回放 cookie 文件**；确实要读时先 `s.cookies.clear()`，
  取 token 用 `[c.value for c in s.cookies if c.name=="XSRF-TOKEN"][-1]` 而不是 `.get()`。
  判据：**GET 一个已知能 1–2s 回 200 的端点却超时 = 先怀疑 cookie/session 脏了，不是对端挂了**。

**混合出口 = 本类快 10 倍的跑法**：全量走 Tor + 每 4 发 NEWNYM 只能跑到 10 社区/617s。
改成**直连优先、只在收到 429 时才切 Tor**：

```python
r = s.post(B + path, json=body, timeout=45)                  # 先直连
if r is not None and r.status_code == 429:
    newnym(); time.sleep(4)
    r = s.post(B + path, json=body, proxies=PX, timeout=60)  # 只有这一发走 Tor
```

实测 **20 社区/67s**，1,445 个社区 20 分钟跑完（原需 2.5 小时）。配套：NEWNYM 打
`ControlPort 9192`（无鉴权）后 sleep 2–4s 才生效；直连连发也要留 1–4s 间隔、N 取 6–9；
429 之后换出口还不够，**重新 `/session` + login 再续跑**。

## 3. 附件文件面 = 本类最便宜的 uid 全集

```
GET https://server.<domain>/files/      → autoindex
  admin/   11785 B   ← 有内容（列表页字节数，不是文件）
  avatar/  ~
  chat/    191 B     ← 空目录
  apk/     ~
```

- **目录列表字节数就是判据**：≈190 B = 空目录；上万字节 = 有货直接读。
- **只测子目录会漏掉整层**：`/files/chat/file/` 的子目录全是空 `<pre></pre>`，但**根目录本身**有 167 个文档目录；
  `/files/avatar/` 根目录 390 KB / 10,274 个 uid 目录，比 `chat/image/` 的 9,284 更全。
  路径前缀必须**根 + 子目录各打一遍**，看到子目录空就判死会白丢一层。五个根并集实测 **13,918 个唯一 uid**
  （image 9,284 / avatar 10,274 / voice 1,116 内容空 / video 194 / file 167）。
- **IM 侧的 `/api/v1/groups`、`/api/v1/friends`、`/api/v1/app/config`、`/api/v1/app/version` 是真存在的路由**：
  它们回 `9005 缺少签名`（不是 404 `page not found`）。**9005 不能判存在性，但 404 page not found 可以判不存在** ——
  两者配合就能把 IM 路由表筛出来。群列表/通讯录是这块最大的一笔（群成员 = 全站用户），全在 x-sign 后面，
  静态破不了就直接上「把 App 当签名机」。
- **IM uid 与业务站 uid 是两个 ID 空间，交集实测为 0**：`u_00054477`（8 位补零）≠ 业务站小整数 uid。
  跨库只能用姓名/手机/邀请码做桥，别写「同一号码空间」的结论。
- 路径自带 uid 命名空间：`/files/chat/image/u_<uid>/<snowflake>.jpg`、`/files/chat/file/u_<uid>/<snowflake>.xlsx`。
  **一次目录枚举 = uid 全集 + 每用户全部媒体**，零鉴权零签名零验证码。实测一次拿到
  **53,748 文件 / 13,691 uid**。
- **`/files/x` 404 先换 host 再下结论**：`v1.<domain>/files/*` 会掉进 Laravel 兜底路由回 404，
  换 `server.<domain>` 立刻 200 `image/jpeg`。同一个桶只在一台 host 上被静态服务接住。
- **一台 403 不等于没有：找镜像兄弟站**。同运营方常把同一份存储挂在两个域名上——实测 `<im-host2>` 的 `/files/chat/image/` 回 403，而 `<im-host>` 同路径**直接可列目录**（9,261 个 uid 目录 / 167 个文件目录）。**拿到镜像后先 MD5 比对再花算力**：实测逐个 MD5 全等 = 纯镜像无新料；判「有新料」的唯一依据是**文件数或目录数比已知清单多**，不是「能列目录」。主站位之前跑过的清单要落盘，否则无法判增量。
- **Flutter/APK 里的 OSS 桶常留一份可匿名读的清单**：`https://<bucket>.oss-cn-<region>.aliyuncs.com/list.json` 一次拿回后端域名数组（实测返回 `["https://<im-host>","https://<im-host2>"]`，正好解释了镜像兄弟从哪来）。猜 key（`config.json`/`app.json`/`remote_config.json`）全军覆没时，去 `libapp.so` 里 grep `.json` 字面量，别继续猜；桶列举 403 不影响单个对象读。伪装扩展名（`didi.bin`）用 `file` 一验就是 zip/APK。
- 邻近目录顺手摸：`/files/apk/`（拿包名/版本）、`/files/admin/`（运营方上传的图）。**`/files/admin/` 别抱期望**：实测 162 张全是商品广告（按摩椅/扫地机/童车/香皂）与慈善宣传图，OCR **0 手机号 0 银行卡** —— 运营方上传目录装的是营销素材，PII 在 `u_<uid>/` 用户上传目录。花 30 张探底即可，别全跑。

- **TP 的 `/admin/{controller}/{action}` 对不存在的 action 也回 200**（吐该控制器的 index 模板），
  拿状态码枚举控制器/action 会把整张表读成「全存在」。判据只能是正文差异：标题、表单字段名、
  报错文案（debug 开时漏参数会吐绝对路径+行号，这是最便宜的一发）。

## 4. 附件能给你什么、给不了什么（先定预期再跑）

- **给得了**：uid 全集与注册先后（uid 递增）、每用户的图片/语音/视频、上传时间（snowflake ID 可解）。
- **给不了**：手机号。文档类里报单表只有「姓名+金额」，手机号是另一张纯号表，**两张表无法 join**。
  实测把聊天附件里 74 份未解析文档（43 PDF / 24 DOC / 7 PPTX）全量 `pdftotext -layout` + `antiword` + `zipfile+XML`
  解析完，**手机号 0 / 身份证 0 / 银行卡 0** —— 全是营销话术、海报、宣讲稿。先把「文档面出 PII」的期望压到 0，
  再决定要不要花这个时间：这类盘口的单据在业务后台，不在 IM 附件里。
- **聊天图 OCR：产出率取决于引擎，不是取决于语料**。tesseract 300 张 0 命中、ddddocr 单张 >120s 无输出 —— 这两把刀对**中文 App UI 截图**基本无效，**别据此判定「聊天图没有 PII」**。换 RapidOCR(onnxruntime) 后同一语料实测 **7.9% 的图直接命中「实名姓名 + 完整 11 位手机号」**（1,438 条文字记录出 114 组，续跑到 130 组，累计 2,000+ 张）—— 这类 App 的用户爱把「我的 / 个人中心」整页截图发群里，那一页本身不打码。做法与参数见 `media-archive-pii-harvest`。
  另：文件服务会在跑够量后按源 IP 限速（下载 1.2s→42s→超时），**换 Tor 出口即恢复（2.2s/张）**，别把限速当成「图没了」。
  先跑 300 张算产出率再决定全量，34k 图 ≈ 7GB。
  > **别从零调参**：本卡只给产出率，吞吐参数全在 `media-archive-pii-harvest` §4（按字节升序 +
  > `limit_side_len:400` + 8 进程×1 线程 + 显式 `config_path`，实测 1.1 张/秒）。本轮没先读那张卡，
  > 单线程 rapidocr 6s/张、6 分片把 load 打到 79 直接放弃 —— 白烧一轮。**写 OCR worker 之前先读那张卡。**

## 5. 工程纪律（长跑类，踩一次记一辈子）

- **`pkill -f <脚本名>` 会把自己打死**：调用它的 shell 命令行里就含这个 pattern，返回
  `exit_code: -15/-9`，被杀的子进程反而活着。正确做法：10 行 python 扫 `/proc/*/cmdline`
  精确匹配 argv 后 `os.kill`，或直接按 PID 杀。精确到 `pgrep -f 'python.*r602_ocr_worker'`
  也不够——启动脚本自己的命令行里同样含这个串，必须排掉 `$$` 与 `$PPID`。方括号技巧 `pkill -f "[r]934_one"` 只在**同一条命令里不再出现完整文件名**时有效；
  后面还跟着 `python3 r934_one.py` 时整条 cmdline 仍含真名，照样自杀（实测连吃两次 `exit -15`）——
  **分两次调用**，或按 PID 杀。
- **批量下载与业务 API 必须分出口**：worker 吃满 9050/9060/9070/9080 四个 Tor 口后，所有
  业务 API 请求全断（12/12 失败，表现为 419/超时，极易误判成「session 掉了」）。起一个独立
  Tor 实例专供 API：`SocksPort 9191` + `ControlPort 9192` + `RunAsDaemon 1`，`DataDirectory`
  指到独立目录。`RunAsDaemon 1` 还顺带绕开「后台进程起不来」的问题——tor 自己 daemon 化，
  不依赖外部进程管理器。
- **长任务一律 `terminal(background=true, notify=true)`**，不要 `nohup ... &`（网关 shell 里日志文件会不生成）。
- **流式管道 + 磁盘守卫**：下载→OCR→删盘，`free < 1.5G` 就停下载进程。系统盘 98% 时连脚本都存不下。
- **终端输出层会把 ≥6 位连续数字打码**（手机号/金额），别从 stdout 读真值；一律落 JSONL/CSV，程序消费，汇报只报行数与口径。
- **汇报节奏**：长跑期间静默会被骂（实测「你他妈在干什么」）。每 10–15 分钟给一行进度（已完成/总数/命中），
  卡住也报一句卡在哪，别等终态才开口。
- **交付物对齐**：用户点名「要人表」时，uid/图片/OCR 都是过程件，最终只交「姓名+手机+上下级+资金档」的 xlsx；
  交中间件等于没交。
- **名单表「行数 ≠ 人数」**：同一 uid 会在多个社区/名册里重复出现（实测 7,283 行名册里只有 630 个 unique uid，
  12,009 行上下级分支表只多出 442 个新 uid）。join 前先把 key 统一成 `str(v).strip()` 并去掉尾缀 `.0`，
  否则 int/float/str 三种写法会把覆盖从“万”拉到“千”。汇报一律给「实名 N / 全站 M uid = 增长率」，不报行数。

## 6. 后台 / 上传面（同族站常另挂一个 TP 分发后台）

同族的 IM 盘常另挂一个「APP 分发 / 版本管理」后台（本例 `dw.<domain>`）：默认口令一把进，六个板块全开 —— 版本管理、渠道管理、入口域名、下载记录（70 条带真实 IP）、系统设置、上传。

- **上传接口的扩展名校验在表单字段 `name` 上，不在文件的尾缀上**：`/admin/version/upload` 同时收 `file` 与 `name` 两个字段，落盘名 = `name`，服务端只取 `name` 的尾缀并强制小写、`allowExt='apk,ipa'`。所以 `.php.apk` 双扩展名、`%00` 截断（被洗成 `00`）、file/name 错配（永远取 `name`）三条全灭 ⇒ **上传点没有 file 名控制权时，别再在双扩展名上花时间**。
- **判上传点能不能执行代码，用一个会求值的标记**：`PWN_49_`（7*7 求值）而不是 `PWN_`。实测 `.apk` 里塞 PHP、同目录静态访问回的是**源码本身**，里面当然含 `PWN_` 字符串 —— 假阳性。
- **ThinkPHP debug 开着时，漏一个必填参数就吐完整堆栈**：本例少传 `platform`，回 `/www/wwwroot/<时间戳目录>/app/controller/admin/Version.php:75` —— 直接给绝对路径、框架版本、控制器结构。这是拿源码布局最便宜的一发，比扫 `.env`/`.git` 快。
- **判断上传点是不是被 PHP-FPM 挡下，看 15 字节的 `Access denied.`**：`/uploads/<任意>.apk/<x>.php` 回这句
  = 请求已进到 FPM，被 `security.limit_extensions`（默认只管 `.php`）卡在「脚本扩展名」这一层；回 404/403
  = 根本没路由到这个 handler。两者含义差一个数量级——前者是「路径可控、扩展名不可控」，后者是「路径都不通」。
  同目录直接静态访问能回源码本身，说明 nginx 把 `.apk` 当静态文件服务：文件落地能力有了，执行拿不到，封死。
- **`file_url` 类字段常带白名单 + 存在性校验，可以当受限路径探测器用**：实测只收 `/uploads/...` 前缀
  或 `https://` 直链，`/uploads/app/../../../public/index.php` 能过格式校验但被 `file_exists` 判「不存在」。
  有效产出 = 前缀范围内的「某路径存不存在」，不构成任意文件读；别写成 RCE 结论。
- `/runtime/log/*` 这类日志目录一般被 nginx deny 规则挡死（`/runtime/`、`/runtime/log/...` 全 403，`%00.png` 后缀一律 400），别在这一条上耗时间。
- 同机 `:888` 常是宝塔，设了安全入口就是硬 403 —— 不是漏洞不存在，是入口没找到。
- **别把「888 硬 403」读成「宝塔不可入」，面板本体常挂非标准端口**。判据不是端口号，是两件套：TLS 证书
  `issuer=O=宝塔面板, CN=宝塔面板`（自签、issuer==subject、CN 中文「宝塔面板」）+ 会话 Cookie 形态
  `<32 位 hex>_ssl`。实测 `:25158` 才是面板本体（`/`、`/login`、`/pma`、`/safe`、`/api/panel/*` 在安全入口下
  全 404），`:888` 只是 nginx `deny all` 的 403 —— 两个端口两种「打不进去」，含义差一层。全端口扫到
  「未知端口 + 自签证书」就 `openssl s_client -brief -connect ip:port` 读 issuer，一发定型。
  面板进不去时唯一的路是读 `/www/server/panel/data/admin_path.pl`（安全入口路径就存在这），
  这条只有文件读或命令执行能拿到；路径归一化矩阵（`//`、`/./`、`/%2e`、`/.;/`、`%00`、`/..;/`、`/login%20`）
  实测 12 变体全败，别在这上面继续耗。

## Files
- `references/flutter-app-runtime-capture-and-oracle.md` — 模拟器 + CA bind-mount + iptables DNAT +
  SNI 中继 + mitmproxy 全链命令、Frida 四个坑、堆扫描分块、UI 驱动与「App 当签名机」判据。
- `scripts/sni_relay.py` — 可跑的 SNI 窥探中继（accept → 读 ClientHello SNI → CONNECT 进 mitmproxy → 双向 splice）。
- `references/zhongshan-<case>-2026-11.md` — 目标会员盘完整实测数据（签名 27,410 发证据、
  53,748 文件枚举口径、三发阶梯原文文案、账号访问确认与打码边界）。
- `references/flutter-aot-sign-function-recovery.md` — blutter + capstone 静态还原签名函数：
  池偏移定位、ARM64 add-immediate 编码、语义特征对照表、msg 未定时的止损线。
- `references/zhongshan-dw-admin-upload-case.md` — `dw.<domain>` 分发后台：默认口令六板块、
  上传扩展名校验在 `name` 字段上（四条绕过全死）、TP debug 堆栈赚源码路径、宝塔 888 硬 403。
- `references/fpm-gate-and-panel-port-triage.md` — 本轮追加证据：宝塔 25158 vs 888 的证书/Cookie 判据、
  FPM `Access denied.` 15 字节诊断、`file_url` 白名单探测器、settings 无鉴权指纹、签名无例外分支矩阵、
  口令变体「手机号后 6 位」774/774 零命中的校准数据。
- `references/v3-community-membership-surface.md` — 业务站 v3 社区/团队面：路由 × 身份态对照表、
  404 两种文案 oracle、成员身份门三步、配额字段、覆盖率与去重口径。

---

## 脚本清单

本卡自带 1 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `sni_relay.py` | SNI-peek TCP relay for capturing Flutter/Dart TLS traffic. |

```bash
cd /root/.hermes/skills/security/im-sign-gate-and-file-surface/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```

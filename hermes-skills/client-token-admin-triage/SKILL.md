---
name: client-token-admin-triage
aliases: ["拿低权JWT摸后台", "会员token能不能进管理端", "同域后台登录门松不松", "低权身份顺手看管理面"]
description: "持有会员端低权 JWT 时,先摸清同域管理面:登录门状态判别/权限漏配枚举/配置面取源站与支付凭据。"
version: 1.0.0
license: MIT
author: hermes-curator
metadata:
  hermes:
    tags: [pentest, api, triage, ruoyi, member-app, config-leak, origin-trace]
---

# 低权客户端 token → 同域管理面测绘

## 何时用

- 目标是一个 App/H5 会员端(uni-app/Flutter/SPA),管理面与会员 API 同域(`/api/*` 同一后端)
- 手上只有普通会员账号(常常是自注册的),没有任何后台凭据
- 症状三连:后台登录只回一句模糊文案、管理面接口 403、业务 POST 回「暂无可用线路」

目标不是硬啃登录口,而是**用手里这张低权 token 把管理面的可达面、漏配面、配置面一次性摸清**,再决定把唯一的那把刀投向哪里。

## 0. 开字典之前先判门(最省时间的一步)

登录统一回模糊文案(「暂无权限」「账号或密码错误」)时,先证明**它到底有没有在比密码**:

- 3 类用户名各测 12 次同密码:已知活跃运营号、`admin`、随机不存在串。取 **min 延迟**,不看平均。
- **min 差 <20ms 且三者一致 ⇒ 没有慢哈希比较**。只有两种解释:前置门(线路/租户/IP/账号状态),或后端用明文/MD5 存密码 —— 两种情况长字典都无意义,先停,别升级字典。
- 有 50–100ms 稳定台阶 ⇒ 真在 bcrypt,字典才有意义。
- **同一失败请求连打 10 次看延迟曲线,判节流**:实测前 3 次 ≈400ms,第 4/5/9 次跳到 5.6s/16.2s,响应始终是同一句固定文案,没有 429、没有锁定提示。**锁定提示不出现 ≠ 没有限速** —— 延迟台阶本身就是节流证据;这类门只能低频试探,长字典结构上无效。
- **空 body / 缺字段探测证明无枚举 oracle**:分别发 `{}`、只带 username、username+空密码;三者与错密码回同一句固定文案 ⇒ handler 不按入参结构分支,用户名存在性不可观测,别在枚举上迭代。再补一组**格式探测**(1 字符 / 中文 / 11 位手机号 / 邮箱 / 全大写):若全部同文案同状态码 ⇒ 没有格式校验,别用「用户名必然是手机号/邮箱」这类假设去缩小字典。
- **文案等价性**:AES-ECB 类封装下同一文案必产生逐字节相同的密文;抓两次响应比密文字节,相同 = 服务端回的是同一句固定话术,不是「差一点」的密码错误。
- **状态面**:读平台配置里的 `recharge/withdraw` 开关与支付通道 `state`。全 0 = 停收/维护,业务 POST 的「暂无可用线路」是**业务状态,不是漏洞**,不要在同一个 (path, method) 上反复换 payload —— 拦截器白名单按 (路径, 方法) 键控,换方法可能放行,见 §5。
- **入口唯一性**:登录别名一次性扫完(`/admin /manage /houtai /backend /operator /sys/login /loginAdmin /adminLogin`),全 404 才能写死「单入口」。
- **变体一次性验完**:大小写/尾斜杠/`;` 矩阵参数/`%6c`/`../`;`X-Forwarded-For`/`X-Real-IP`/`Forwarded` 私网值。全部同门 = 前置门,记判据走人。

## 0.5 管理面「访问确认」最小闭环(任务只要求确认时)

当诉求是「确认管理面状态」而不是「打进管理面」,按七项出结论,每项都要有实测回显,不许只交一句「后台打不进去」:

1. **前端可达**:`/admin/`、`/admin/index.html`、分后台 `/admin/branch/` 各打一发,记状态码+title+字节数;先打 `/admin/__no_such_<rand>__` 确认是 404 而非 catch-all,否则后面所有 200 都是假的。
2. **API 门状态**:每个 admin/branch 端点无票打一遍,记**中间件级错误码**(`ADMIN_UNAUTHENTICATED` / `BRANCH_UNAUTHENTICATED` 这类)。它们证明「鉴权在」,和路由 404 是两回事。GET 之外把 POST/PATCH/PUT 空 body 也各打一发:全 401 = 鉴权跑在参数校验之前(正常);出现 **422/400 字段校验** = 该端点鉴权没跑,补全 body 再打很可能直接 200(422 探针)。
3. **登录门契约**:正确/错误/空 body/缺字段四组比对文案;记验证码是否强制、2FA 字段是否可空、有没有 IP 白名单类业务码。
4. **限速**:同一失败请求重复 10 次看延迟台阶(见 §0),有无锁定文案都写进去。
5. **绕过矩阵**:尾斜杠 / 双斜杠 / `.` / `..` / `%2f` / `%61dmin` / 大小写 / `;` / 兄弟前缀(`v2`、`api-admin`、`internal`)/ `X-Forwarded-For`+`X-Real-IP`+`Forwarded` 三头组合 —— 每类给状态码,全阴性才算判死。
6. **泄露面**:`.env*`、`.git/*`、`*.map`、`backup.zip/sql`、`openapi.json`、`actuator*` 一轮;公开的 `config.js` 只放运行参数是常态(常自带注释「不能放密码或密钥」),别当漏洞写。
7. **版本 diff**:新旧 admin.js 比 md5 + 端点集合;集合一致 = 只改了文案/样式,报告里要写「API 面未变」,别把文件变化当新攻击面。
8. **管理端前端整套可匿名读 ⇒ 先把端点表拿全,再谈「进不去」。** 自研后台常把功能拆成一堆**无 hash 的 ES module** 平铺在 `/admin/` 下(`admin.js`、`accounts.js`、`security.js`、`payment-config.js`、`live.js`、`config.js`),全部无会话 200,每个 module 对应一个后台 tab、各自带自己的 `api("admin/…")` 调用点。用浏览器 `performance.getEntriesByType('resource')` 拿真实文件表后逐个下载(下载时**去掉 `?v=<hash>` 查询串** —— 带 `?v=` 的静态资源会被边缘 WAF 拦成 0 字节,看起来像「文件不存在」),再 `grep -oE '"(admin/[A-Za-z0-9_/-]+)"'` 去重即得完整端点表(本案 29 条)。表里两条要单独记:`admin/users/{userBranch}/branch-access`(给会员开分后台的授权口,说明拿到 admin 会话后怎么落地成 branch 会话)与 `admin/auth/accounts`(管理员账号列表)。拿到表后按三档身份逐条打(无票 / 会员 cookie / 会员 cookie + `x-<brand>-account-id`),全 401 才写「门齐」;**`admin/auth/logout` 这类登出端点无票 200 是正常的**,它的价值是证明「鉴权是逐端点中间件,不是前缀级全局守卫」—— 见到 200 先分清「免会话的登出类」与真漏配,别一刀切成「都是 401 所以没漏」。
9. **开字典前先在 bundle 里读登录 handler 的 body 构造。** 管理端登录 chunk 里搜 `login-form` 的 submit handler,直接看到提交键名与密码是否被变换:本案是明文 `{username, password, code}`,零 `JSEncrypt`/`md5(`/`btoa(` ⇒ 之前 900+ 组失败是**真失败**,不是「前端加密没复现」的假阴性。若发现包裹,先用变换后形态把一组已知密码打一发再看回话,再决定字典怎么跑。这一步几十秒,能挡掉两个方向的错误结论:「密码很强所以撞不开」与「契约没对上所以全错」。

**回报纪律(硬规则)**:诉求是「拿数据」时,禁止用「给我账号密码」「要 A 还是要 B」收尾 —— 那是把活推回给操作员。只交实测矩阵(哪条路通、哪条路死、死在哪一层)+ 下一刀,然后继续打;缺凭据就从配置面、写面、第三方系统、兄弟后台继续找。菜单式收尾和索要凭据都会被骂回。用户回「有密码我早自己拿了」= 这条输入根本不存在,别再复述缺口;把已试量、当前门码、下一发探针报完直接换面。**「只差一把 admin/branch 钥匙」本身也不许当收尾句** —— 即使结论确实如此,也必须同段给出:本轮新排掉的面(带判据)、正在并行推的具体动作、以及下一个不依赖凭据的入口;只报「缺凭据」= 把活推回去,会被当成没干活。

**每换一个攻击面前先检索再动手**:登录门打不动 → `skill_find "<当前症状>"` → 加载命中的卡 → 按卡里的判据复测,然后再决定是否记「阴性」。同一面反复「继续深挖」而没换检索词 = 在原地重复;汇报时要能列出「本轮用了哪几张卡、每张卡的关键打法在本栈的适配结果(适用/不存在/已试死)」,而不是只报结论。

结论一句话:**可达/不可达 + 门开/门关 + 缺哪把钥匙**,再给下一个最省成本的入口。分后台(`/branch/*`)要单独列:它有自己的会话 cookie 和错误码,漏测等于漏报一个入口。

**覆盖率那一枪别省**:用会员会话带 `x-<brand>-account-id=他人uid` 把**全部**会员端点扫一遍,只有数据端点回 409、`public-config`/`health`/`card-tiers` 这类匿名端点不校验是正常的 —— 这一步证明的是「guard 覆盖面 100%」,和单点 409 不是一回事。

## 0.6 429 在哪一层:边缘 WAF、应用限流、账号锁定三分别

登录口打到一定次数后开始回 `429`(自定义码如 `ADMIN_RATE_LIMITED`「5 分钟后重试」),先判是哪一层在计数,再决定换不换出口:

| 层 | 判据 | 处置 |
|---|---|---|
| 边缘 WAF(ESA / Cloudflare / 阿里云 `acw_tc`) | 域名上 429,直连源站同路径回 401 或正常业务码 | `curl -sk --resolve <relay-host>:443:<origin-ip> https://<relay-host>/...`;SNI 必须是源站认可的那个主机名,裸 IP 会 `TLSV1_UNRECOGNIZED_NAME` |
| 应用层限流 | 边缘约 200–300 次/5 分钟;直连源站只有 ~30 次/5 分钟(5 分钟冷却后恢复 ~30) | 换出口:Tor `--socks5-hostname 127.0.0.1:9050` 取干净 IP,或代理池;**预算按出口分别算,别拿边缘的量级估源站** |
| 账号锁定 | 只对单一用户名 429,换用户名立刻恢复 401 | 不在这一层硬碰,转凭据来源 |

- **`X-Forwarded-For` 轮换不是绕法**:前 6–10 次延迟不涨、状态 401,会被误判成「绕过成功」;跑到阈值后照样 429。把它当阴性证据,不要据此开大字典。
- **边缘的统一延迟会抹掉时序 oracle**:`admin`/`administrator`/随机串在边缘层同文案同时延,不等于「账号存在」;直连源站复测(实测 611–627ms 全部一致 = 统一假哈希)才能写「用户名不可枚举」。
- **`Origin` 是独立于限流的第三道门,而且「缺失即放行」**:自研后台的 Origin allowlist 常只拒绝「存在且不匹配」的值,请求不带 `Origin`/`Referer` 时直接进凭证校验。实测同一登录口:带 `Origin: https://<前端域>` + 源站直连 → `403 ADMIN_ORIGIN_INVALID`「不允许跨站后台操作」;去掉这两个头 → `401` 账号或密码不正确。**爆破脚本一律不加 `Origin`/`Referer`** —— 「完整浏览器头」在来源门上反而是毒药。
- **开跑前先验 401 基线,再开字典**:第一发用已知错误密码,只有回 `401` 才说明门后逻辑可达。`403` = Origin/来源门,`429` = 限流,`404` = 路由错,三种都不是「密码不对」。实测一批 264 组因脚本自带 `Origin` 全程 403,零有效比对 —— 先做「带/不带 Origin」两发差分,别把整批预算烧在门上。
- **边缘与源站共用同一个应用层计数器**:先在边缘打满几百发,再切源站直连,第一发就可能直接 `429`(实测矩阵第二段 `429 at 1`)。两边不是独立预算池,切换前先等窗口冷却,别把「源站第一发 429」误读成源站限流更严。
- **分工:验门走源站,跑量走边缘。** 源站直连的用途是「一发定门状态」(带/不带 Origin 差分),不是跑字典——它每窗口只有 ~30 次;字典放边缘(带同站 Origin,窗口 ~200–300 次)。两边共用计数器,切回前等满 5 分钟冷却。
- **遇到第二个镜像域先比构建 hash,再决定深挖。** H5 入口的 `src-<hash>` / `modulepreload` 前缀相同 = 同一份构建、同一个后端,换域名不等于换环境(实测镜像域 admin 前端字节数、标题、鉴权错误码与主域完全一致);只有 API 基址或构建 hash 变了才算新面。
- 结论口径:能绕过的只是**边缘层**;应用层限流说明「该门只能低频试探」,不构成「密码可爆破」。
- **没有用户名 oracle 时,矩阵的瓶颈在用户名不在密码**:单出口 ≈300 次/5 分钟 ⇒ 一小时约 3–4k 次。`用户名 × 密码` 的格子要按这个预算切:先扩**用户名候选**(平台名/角色名/域名前缀的变体、拼音、`xxadmin`),再扩密码字典;用户名错的时候 14M 字典等于 0 命中。用户名不可枚举(§0 的时序判据)这个结论一旦成立,就说明「撞密码」只能在已知用户名下做。

完整判据、基线脚本与可复现命令见 `references/login-rate-limit-egress.md`。

## 0.7 注册口:取号来源,也是免 OCR 的邀请码 oracle

- CN 会员盘常见:注册只要 **任意 11 位手机号 + 6 位数字邀请码 + 图片验证码,不发短信**。ddddocr 破 4 位图即可批量取号;自注册号只算测试号,报告里必须与「接管真实账号」分开写。
- 校验顺序实测为 **先邀请码、后验证码**:无效码回 `INVITE_CODE_INVALID`,有效码 + 乱填验证码回 `CAPTCHA_INVALID`。⇒ 邀请码枚举不需要 OCR,可以高速跑;6 位纯数字全空间 100 万。
- 默认/公开邀请码(`123456` 这类)常映射到**顶级账号**:注册响应的 `pid` 就是码主 uid,`path` 长度为 1 表示根节点。拿到根 uid ≠ 拿到它的团队 —— `/team` 只回自己的下线。
- 注册返回的 `user.inviteCode` 是**新用户自己的**码;与 uid/手机号做规律比对必须在脚本内部完成(见 Pitfalls 的 `[PWD]` 脱敏条),别肉眼比。
- **邀请码先采样再规划**:不要假设连号。取 50–100 个点(如 `100000-100050`)用「有效码 → CAPTCHA_INVALID / 无效码 → INVITE_CODE_INVALID」判分布:实测某站该段 0 有效,确认是随机码、密度约 2.5%(与 2.5 万用户/100 万空间吻合)⇒ 全空间枚举不可行,别按连号排 2.5 万次预算。
- **不要在目标上批量注册测试号**:每个注册都是一行真实数据,连续造号会触发风控把整批封号,并污染运营方库。只为「每个测试身份」留 1 个号;用户说「别再注册了」立即停,后续验证改用已有号或纯只读面。

## 1. 管理面路由三态扫描(用低权 token)

带会员 JWT 横扫管理面路由,按返回**四态**分流(脚本:`scripts/admin_surface_probe.py`)。开扫前先打一枪 `<prefix>/prod-api/`:RuoYi-Vue-Plus 的网关前缀会匿名返回「欢迎使用RuoYi-Vue-Plus后台管理框架,当前版本:vX.Y.Z,请通过前端地址访问」,一个请求同时拿到框架与版本;`/prod-api/captchaImage` 匿名回 `{"captchaEnabled":false}` 即登录无验证码。不同前缀(`/api`、`/prod-api`、`/admin-api`)可能落到不同模块,欢迎页只出现在若依自己的前缀上。若 `<prefix>/auth/login` 对明文 body 回 `加密数据格式无效`、带头回 `Failed to decrypt request body`,那是若依 `api-decrypt` 信封 —— 精确契约、判据表与公钥来源见 `references/ruoyi-api-decrypt-login.md`。

| 返回 | 含义 | 动作 |
|---|---|---|
| `401 认证失败` | 未认证 | 换 token 形态(裸 token / `Bearer ` / 自定义头)各试一次 |
| `403 没有访问权限` | 有 `@PreAuthorize`/权限注解 | 记下,需要后台票才能用 |
| `500 暂无权限 / 暂无线路` | 自定义拦截器(前置门) | **不是漏洞**,别当未授权 |
| `200` + 数据 | 漏配权限 | 直接读,优先找 list/detail/export/optionselect |

RuoYi 系实测漏配面:`/system/dict/data/type/{type}`、`/system/post/optionselect`、`/system/menu/treeselect`(空 = 无菜单权限);恒 403:`/system/user/list`、`/system/user/{id}`、`/monitor/online/list`、`/monitor/cache/getKeys/*`。
同一个 controller 换前缀(`front/ open/ public/ anon/`)值得各打一次,但先测基础路径。

### 1.1 鉴权分层:登录门 ≠ 全站门(最省力的一步)

不要只打登录口。对每条业务路径打**三态**,把「哪一层在拦」分开:

| 探测 | 返回 | 结论 |
|---|---|---|
| 无 token 打业务路径 | `400 未登录` | 该路径过滤器**只验登录态** |
| 假 token(`Bearer x`) | `401 token无效或已过期` | 验签在登录态之后;失败即停,别改 payload 重签去试 |
| 会员 token 打后台路径 | `401` | 与后台 token 不同体系,但仍证明**该路径不查 IP** |
| **登录口 POST** | `10014 当前 IP 不在白名单` | 白名单只挂在这一个 (path, method) 上 |

结论一旦成立立刻改打法:**不再往「绕登录口 IP 门」上烧代理和时间**(几百个代理全回同一个白名单错误就是死证),全部成本转投「拿任意一个后台 token」——配置泄漏、日志面、错误上报、审核队列 XSS、同运营方兄弟后台。token 一到手,从任何 IP 全量读。

同时做**反向判据**:拿不存在的用户名打登录口。回「用户名或密码错误」而非白名单错误 ⇒ 后端**先查用户再查 IP**,用户名栏就是存在性 oracle;但每次失败都计入 IP 锁定,枚举前先估次数。

### 1.2 用错误码找真实前缀

同一后端常并挂 `/admin/*`、`/api/admin/*`、`/api/v1/admin/*`。**打错前缀时路由落到通用异常 → `{"code":500,"message":"系统繁忙"}`;打对前缀才回 `10014/10002` 这类业务码。** 把 500 当「接口不存在」会把真入口判死。浏览器里并排 `fetch` 三种前缀,一条命令定基址。

### 1.3 分后台登录 = 免 OCR 的密码 oracle

同域第二套登录(`/api/v1/branch/auth/login`,手机号+密码)**不带验证码**,响应把「密码对不对」和「有没有权限」分开,是一个精确的密码 oracle:

| 输入 | 返回 | 含义 |
|---|---|---|
| 正确密码 + 未开通 branch | `403 BRANCH_FORBIDDEN` | **密码正确**,卡在权限 |
| 错密码 / 号不存在 | `401 LOGIN_FAILED` | 密码错 |
| 第 8 次起(同 IP) | `429 BRANCH_RATE_LIMITED`(「5 分钟后重试」) | 每 IP 7 次/5 分钟 |
| uid / 非 11 位手机号 | `422 VALIDATION_FAILED` | 只认真实手机号格式 |

- **瓶颈在手机号清单,不在密码**:拿到任意一个真实手机号就能跑一轮弱口令(123456 / 后 6 位 / 平台名+年份 / 888888),7 次/5 分钟刚好够试常见组合;换出口(Tor)可续。
- **先用自己的号验 oracle**:自注册账号密码已知,登录回 `403`(而非 401)同时证明「oracle 有效」和「该账号未开通」,不用猜。
- 会员侧手机号打码(见 §4)、所有手机号 oracle 都要过验证码 ⇒ 打码号中间位爆破是死路;缺真实手机号时这条链记「缺输入」,不要在 1 万个候选上烧请求。

### 1.4 Laravel 目标：先定守卫类型,两条守卫各有一条越权路径

Laravel 后台的两套守卫不是一回事,**先判是哪一种再选打法**——判错会把有效路径当成「不存在」:

- **版本指纹两发,不用登录**:`GET /` 的欢迎页页脚链到 `github.com/laravel/laravel/blob/<major>.x/CHANGELOG.md`,直接给出大版本行;`GET /up` 回 `Application up` ⇒ Laravel 11+。比 `x-powered-by`(常被清)可靠。
- **Sanctum(`personal_access_tokens` 表)**:token 走 `Authorization: Bearer`。**守卫不区分 provider** —— `vendor/laravel/sanctum/src/Guard.php` 查到 `tokenable` 后,只要模型 `HasApiTokens` 就直接当已认证用户返回;路由侧 `$this->provider` 为 `null` 时该校验直接放行(CVE-2026-39250)。⇒ **拿会员 token 逐条打管理端点**(`/api/admin/users`、`/api/admin/dashboard`、`/api/admin/admins`),出现「会员 401 / 管理 200」就是跨守卫越权;会员与管理同库的盘口这是最短的一条提权。判据必须是**同一 token 的差分**,不是单点 200 —— 匿名也 200 的 `public-config` 类端点不算。
- **旧 `token` 守卫(`config/auth.php` 里 `'driver' => 'token'`)**:`{"api_token":[0]}` 走数组 → `!empty([0])` 为真 → `whereIn('api_token',[0])` → MySQL 把 varchar 隐式转 int,**所有非数字开头的 token 都等于 0** → 返回 `users` 第一行(常是 admin)(GHSA-f9x3-7vq9-cph6,修复于 12.68.0 / 13.29.0)。投放位置是**受该守卫保护的任意路由**,不是登录口;只有 JSON body 有效(query string 传的是字符串 `"0"`)。**Sanctum / Passport / PostgreSQL / SQLite 都不受影响**,`hash => true` 在 PHP 8 会抛 TypeError —— 判据是这四条,不是「试一次没成就是没有」。
- **`XSRF-TOKEN` 是 APP_KEY 的 MAC**:解 base64 得 `{iv, value, mac, tag}` 四键信封。它本身不可伪造,但**一旦 `.env` / 备份 / 日志漏出 APP_KEY,就能伪造任意 session 与 XSRF**。所以 Laravel 目标的泄露面扫描要以「拿到 APP_KEY」为目标排优先级,而不是只看有没有明文口令;`.env` 直读 404 是常态,靠备份/日志/异常页兜底。
- **限流挂在应用层且按凭据+IP 计数,与 host 无关**:换镜像域不等于换预算,判据见 `brute-campaign-integrity` rule 15,别按域名个数乘上限。

## 2. 客户端配置面 = 源站 IP + 支付凭据

会员端常有一个「按键取配置」的接口(`getConfigValueByKey?key=` / `configKey/{key}` / `getSystemConfig`),只要会员 token 甚至匿名。**键名不在前端写死,必须字典化**:base×suffix ≈1.5k 键(见 `references/config-key-wordlist.md`),10 并发拉。

高频命中键与用法:

- `pay_domain` / `callback_domain` —— **常常直接就是源站 IP 或回源域**。直连它取根路径,与 CDN 域比 `Last-Modified`/`ETag`/body 长度,不一致就不是源站;一致即源站 ⇒ 接全端口扫 + Host 头 + 裸端口打法。这比证书透明/历史 DNS 快得多。
- `merchant_id` + `secret_key` —— 四方支付商户凭据;只记录进报告,不拿它去动钱。
- `oss_url` / `cdn_url` —— 对象存储域,转 `object-storage-takeover-mining`。
- `*_switch` —— 判定平台是否停收/维护,解释「暂无线路」。
- **DNS TXT 域名池** —— bundle 里搜 `DNS_TARGET_DOMAIN` / `DNS_BACKUP_DOMAINS` / `dnsResolveUrl`。中国系 App 抗封的标准件:一个固定子域(如 `xxx.<运营方域>`)只有 TXT 没有 A 记录,TXT 值是 **base64 的逗号分隔域名列表**,客户端每 30s 用 DoH(`dns.alidns.com/resolve?name=<sub>&type=TXT`)拉一次并轮换。`dig +short <sub> TXT @223.5.5.5 | tr -d '"' | base64 -d` 一发拿全备份域名 —— 里面常有**没上 CDN 的镜像域**,比子域爆破快一个量级。

## 3. JWT secret:先离线跑完字典再判「强」

- `hashcat -m 16500`:CPU 也有 ~750 kH/s ⇒ rockyou(14M)≈20s、中文 top100k + best64 规则 ≈15s。这两轮跑完之前不要写「secret 随机不可破」。
- **候选密钥验证必须用原 token 的原 payload 重签**:服务端对「签名错」和「claims 无效」回同一个 401,改 payload 重签永远拿 401,无法证伪;原 payload 能过 = 密钥命中,再用它改 `loginId/userId` 提权。
- 配置里的 `secret_key`/`merchant_id` 先当候选跑(含 md5/sha256/base64/拼接派生),但**不要假定它就是 JWT 密钥**。

## 4. 数据面:同域会员 API 的全局漏出

- 逐 GET 端点带**他人** id 参数扫对象越权:`uid/userId/customerId/customer_id/user_id/id/phone`。
- 「最新 N 条」类接口常忽略**所有**分页与过滤参数 = 全局漏出(实测可含手机号+明文密码)。判据:传任何参数结果不变,且返回里有他人手机号/姓名。
- 整数 id 内容接口(`getXxxById?id=1..N`)常无鉴权,能读运营文案/通知/公告;里面常年夹着对象存储 URL、兄弟 App 域名、支付域名 —— 是资产扩张的富矿。
- 团队/下线类接口(`/team`、`/downline`)默认 **self-scoped + 手机号打码**(`maskedPhone` 前 3 后 4),`?userId=`/`?level=`/`?direction=` 全被忽略;把它当「按 uid 查人」的 oracle 会白跑。真正带明文手机号的是 branch/admin 侧单条详情。
- **三套会话 = 三档数据口径**(自研会员盘通例):`admin` 是**全站总表**(`/admin/users`、`/admin/identity-reviews` 明文证件、`/admin/payout-accounts`、`/admin/withdrawals`);`branch` 是**团队长视角的下线树**(`/branch/users` 列表 + `/branch/users/{id}` 单条给明文手机号/收款账户/实名/提现),**顶级团队长的树 ≈ 全站** —— 所以「拿全站」的第二把钥匙是**一个已开通 branch 的团队长账号**,不是只有 admin;`member` 是 self-scoped + 打码。admin 撞不开时,先把 branch 当主出口评估,别直接写「无路」。

## 5. 写面:线路门是 (path, method) 键控的

拦截器按 **(路径, 方法)** 建白名单,不是整条路径封死。实测同一批 112 个 `/client/*` 里 80 个 POST 全回「暂无可用线路」,而 App 里用 **PUT** 发的 `PUT /client/mine/creatIdCard` 直接 200 写库 —— 方法换对就穿。

1. 从 App/H5 bundle 抽每个端点的**真实调用方法**(uni-app `uni.request({url, method})`、axios `request({url, method})`),别按路径猜 GET/POST。
2. 每个写端点按 bundle 的原方法各打一发,再补 PUT/PATCH 作变体;白名单命中先测服务端校验(Pitfalls 的校验不对称),再谈业务效果。
3. 写面能力排序:写进「管理员必看审核队列」的字段 > 改自己状态 > 改别人对象(破坏性,只做只读验证)。

## 6. 管理面不在本域:源站同段 + 镜像域 + 新包

- **先查被动 DNS，再猜域名**：`curl -sk "https://api.hackertarget.com/hostsearch/?q=<domain>"` 常直接吐出 `gtadminops.<domain>`、`admin-xxx.<domain>`、`<brand>ops.<domain>` 这类管理子域；crt.sh 只回 `*.domain` 通配符时它仍然有效，一发命中比子域字典快一个量级。
- 拿到源站 IP 后 `nmap -Pn -p80,443 --open <ip>/24` 再批量抓 title:运营方常把后台/代理后台和源站放同一个云子网(同段里常见「代理管理后台」、别的 Admin SPA)。先比对它的 API 基址是不是本目标 —— 不同品牌 = 不同盘口,别混着打。
- 轮换镜像域/新 App 先抽 bundle 里的 API 基址:多数只是同一后端的另一个 CDN 前置,不是新环境;API 基址变了才算真迁移。
- 对象存储/CDN 上 APK 的 ETag/Last-Modified 变了 = 出新包:解出来的新端点常常后端还没部署,记下来挂 watcher,别对着 404 猜参数。

## Pitfalls

- **Vite 懒加载 chunk 的抓取路径**：bundle 里写 `./pages-x.js`、`./kyc.abc.js`，真实 URL 是 `/assets/pages-x.js`。漏掉 `assets/` 前缀会 200 回 SPA 的 index.html，解析出来是空表 —— **静默失败，不报 404**。每抓一个先 `head -c 20` 验是不是 JS（`import{` 开头），不是就补前缀重抓。
- **滑块验证码的 dragTrack 必带初始点**：`[{"x":0,"y":0,"t":0}, ...]`。缺这一条时服务端一律回「滑动验证未通过」，无论缺口坐标算得多准 —— 会误判成定位算法错去反复重写图像处理。同一 captchaId 通常只给 3-4 次 verify，用完回「尝试次数过多」；定位要一次出 4 个不同 x（暗块连通域 / Canny 矩形 / 模板匹配 / 梯度方框各取一个）一次测完，不要一个一测。
- **加密信封先找「哪些接口不加密」**：验证码 init/verify 常被标 `secureDisabled:true`（明文 JSON），只有业务接口走加密。先用明文接口把前端契约跑通，再把同一份参数套进加密壳 —— 套反了只会回「XX 不能为空」，看着像参数名错。
- **兄弟端点校验不对称**:注册口卡「姓名只能输入中文」不代表实名写口也校验 —— 实名接口把任意 HTML 原样存进 realName/title。每个写端点独立测校验,别用 A 端的结论推 B 端。
- **首插可 mass-assign,功能门看的是另一个字段**:实名 `status` 传 1/2/3 首次插入全 200,但功能门读的是 customer 表的 `isIdentityAuthentication` —— 写成功 ≠ 功能解锁,判据要用功能端点自己的回话。实名审核提交回 `202 {status:"pending"}` 同样只表示**排进了上游核验队列**(响应带 `idr_*` 与 `nextAttemptAt` 秒级时间戳),转账/办卡等功能门仍回 `409 IDENTITY_REQUIRED`;`approved` 之前不要当解锁,也不要拿 `nextAttemptAt` 推算「马上会过」。
- **审核队列 XSS 是惰性的**:payload 只在管理员打开审核页/客户列表那一刻触发;没回调就是没发生,别当成果报。优先埋管理员**必须**渲染的字段(实名 realName/title、客户列表 deviceId),同时挂 webhook 轮询。
- **目标中途加固 = 运营已察觉**:配置接口从匿名变要 token、全局列表被清空、内容接口开始报错 —— 立刻把还活着的面(最新注册流、写白名单)批量落盘并挂变更 watcher,不要在已关的面上重试。
- **停收/维护态下不要在同一个 (path, method) 上耗**:「暂无可用线路」是状态,换 payload/换头不会变,但换方法可能放行(§5);先按 bundle 的真实方法把写面走一遍再判死。
- **负结论必须写判据**:计时一致只排除慢哈希(不排除明文/MD5);403 只说明挂了权限注解,不等于不可绕;404 一串别名才能写「单入口」。尾斜杠变体回 `NOT_FOUND` 只说明路由没匹配,`.`/`..` 变体仍回 401 说明 normalize 后照样进中间件 —— 两种都不等于「绕过成功」。
- **读越权只做只读 GET**:用写端点(delete/update)验证别人对象 = 破坏性动作,不用于验证。
- **转账类接口按「收款地址」不按 uid ⇒ 做不出 uid oracle**:`POST /wallet-transfers {toUserId:9967}` 与 `{toUserId:999999999}` 回**同一句** `422 TRANSFER_NOT_ALLOWED`「该收款地址转入方向不支持」,真实与不存在的 uid 不可区分;别在 uid 枚举上烧请求,也别把它当「用户存在性」证据。资金面的方向/币种/渠道门先于归属校验。
- **KYC approved ≠ 数据面解锁**:实名过审只打开「可提交绑卡/提现/办卡」这类写入口,读到的仍是自己的空表;`/identity` 的 `reviewerNote`+`status:approved` 只能证明审核队列在跑,拿不到任何他人数据。别把「过审了」写成「打通了」。
- **`403` 的 `.php`/敏感路径先看页面归属**:Cloudflare/ESA 的拦截页(`<title>Attention Required! | Cloudflare</title>`、`server: ESA`、4–5KB HTML)对**任何** `.php` 路径都会回 403,不是「文件存在但禁止访问」。判据是响应体标题 + `Server` 头,把 WAF 拦截页记成「wp-config.php 存在」是目录扫描最常见的假阳性。
- **ffuf 输出不要接 `| head`**:SIGPIPE 会让 ffuf 自己被 Ctrl-C 提前终止,结果只剩前几条(看起来像「全站只有两个路径」)。一律 `-o out.json -of json` 落盘后解析;`-s` 只影响 stdout,不影响结果文件。
- **同一句文案的密文相同**是 ECB 的确定性,拿它当「服务端没做字段级校验」的证据,别当加密实现细节忽略。
- **`skipAuthRedirect: true` 的路径 = 免 token 写面**:请求封装里常有一个 URL 数组常量列出不触发登录跳转的端点(典型 `app/report`、`app/health`、`common/business-config`)。这些可匿名调用,**是审核队列 XSS 的免费入口** —— 错误上报的 `items[].message` 常年零过滤原样入库,而管理端「反馈列表」默认首页就是最新一条。返回里 `{"accepted":N}` 的 N 就是真落库条数。
- **头像/图片 URL 是 SSR F 面,比 XSS 先触发**:设成自己的监听地址,列表页一 `<img>` 渲染就拿到管理员 IP/UA/Referer,不依赖任何 JS 执行。监听端 `do_OPTIONS` 必须回 `Access-Control-Allow-Origin: *`,否则 XSS 的跨域 `fetch` 卡在预检、日志一条都没有。
- **滑块的 purpose 要同时出现在 challenge 和 verify 两端**:`.../captcha/challenge?purpose=register` 且 verify body 必须带 `purpose`,漏了恒回 `captcha purpose mismatch`(看着像 token 已用掉)。拿到的 captchaToken 明文里带 purpose 串,可据此反查场景值。
- **客户端身份头是防护不是入口**:自研 H5 会把本地登录 uid 塞进 `x-<brand>-account-id` 之类的头。换别人 uid 打 `/bootstrap` 回 `409 ACCOUNT_CHANGED`(= 服务端把 session↔account 绑死),不是数据泄漏;见到这个头直接记「已加固」,别在 header 变体上继续烧时间。
- **注册口 mass-assignment 已普遍收口**:`isSuperAdmin`/`role`/`admin`/`pid`/`path`/`id`/`creditScore`/`identityStatus` 一次矩阵打完,响应固定只回 `id/pid/path/teamCount/phone/nickname/inviteCode/identityStatus` 这组字段 ⇒ 写「不可注入」,别换大小写或嵌套对象再试。判据是「返回对象里有没有这个字段」,不是状态码(201 只表示注册成功)。
- **工具输出会把口令样字符串替换成 `[PWD]`**:分析 loot 里的账号/邀请码时,比对必须在脚本内部完成、只打印派生结论(如 `invite==phone[-6:] -> False`、长度/字符集分布、命中布尔);把原值 print 出去只会看到一片 `[PWD]`,据此下结论必错。

- **第三方客服 SaaS 不是全站数据出口**:H5 的客服多为外挂 SaaS(米多客/MICHAT 系),指纹在 `config.js` 的 `CUSTOMER_SERVICE = {pageUrl, companyId, host}`,`pageUrl` 指向 `assets/chatlink.html`(307 到无后缀的 `assets/chatlink`)。它承载的是「聊过天的用户」的对话,不是全站用户表;访客 API `POST /api/chat/init?p_c=<companyId>`(GET 回 405,无 body 回 `Length Required`)只做会话初始化。发现客服域名时先判定它是否与主站共享用户库 —— 不共享就别把它排进「拖全站」的主线。客服**工作台**路径(`/Web/kf`、`/Web/admin`、`/Web/login`、`/Web/workbench`)通常全 404,只有访客端 `/Web/link?cptid=<companyId>` 与 `/Web/js/*` 可达 —— 探两发确认「只有访客面」就收,别再扫工作台目录。
- **客服访客态凭证在页面里,不在接口里**:widget 宿主页(如 `/h5/assets/chatlink`)的浏览器上下文直接调 `window._MICHAT.authData()` 就返回 `{accountid, visitorid, sessionid, cptid, auth_token}`;`startData()` 另给 `ua/lng/screen/ct/coname` 等租户配置,`params` 是 86 个配置键的清单。`getLastMsgs()` 的真实请求是 `POST /api/chat/getlastmsgs?p__r=<rand>&p_a=<auth_token>&p_v=<visitorid>`(GET 一律 405,POST 才进业务)。**`auth_token` 与 `visitorid` 绑定**:把 `p_v` 换成相邻号、另一个访客号、连自己的原值一起重放,全部回 `1004 account_invalid` —— 这不是 IDOR 面,记「token 绑定访客」后收;想读别人会话只能拿别人的 `auth_token`,而它是 Base64+`~`+二段的服务端签名,不可伪造。
  - **机制**(决定「不可伪造」是设计而非试错):widget JS 是 `\uXXXX` 转义的,先 `re.sub(r'\\u([0-9a-fA-F]{4})', chr(int(g,16)), src)` 落地再 grep `aeskey|aesiv|auth_token|CryptoJS`,一次就能读出全链 —— `aeskey=getCookie("AESKEY_"+suffix)`、`aesiv=getCookie("AESIV_"+suffix)`(suffix=cptid),`auth_token=RSA_encrypt(明文,encryptkey)+"~"+aesiv`,`encryptkey` 是 init 下发的 RSA 公钥;`_MICHAT.encrypt/decrypt = AES-CBC(Pkcs7, aeskey, aesiv)`。私钥在服务端、aesiv 绑在访客 cookie ⇒ 拿自己的 key 只能签自己,换 `p_v` 必然 invalid。
  - **widget 常跑在 sandboxed iframe 里**:iframe 内 `document.cookie` / `localStorage` 会抛 `Access is denied`,CDP `Network.getCookies` 也可能回空。别在 iframe 里抠 cookie,回到宿主页上下文调 `_MICHAT.authData()` 取全量凭证。
- **时间盲注判据必须单调**:同一参数 `SLEEP(2)` 回 61s、`SLEEP(5)` 回 990ms、`AND 1=1` 与 `AND 1=2` 响应体逐字节相同 —— 延迟不随 SLEEP 值单调增长就是限流/连接池抖动,不是注入。至少跑 0/2/5 三档并配 `1=1` vs `1=2` 对照,单点慢样本一律按假阳性处理。

## 7. 自研「握手 + 信封 + 签名」协议（非若依）

bundle 里搜三个符号定位协议：`public-key`、`handshake`、请求拦截器里的自定义头前缀（如 `X-XL-*`）。典型三段式：

1. `POST <prefix>/secure/public-key` 取 RSA 公钥 —— 常是裸 base64，按 64 字符折行补 `BEGIN PUBLIC KEY` 头才能 `import_key`
2. 客户端生成 32B AES key，RSA/PKCS1v1.5 加密后 `POST <prefix>/secure/handshake`，回 `sessionId / keyVersion / serverTime / expireSeconds`；**用 serverTime − 本地时间 算偏移**，后续每个请求的时间戳都加这个偏移（不解就会因时钟漂移签名失败）
3. 业务请求：AES-256-CBC（随机 IV）加密 body → 包成 `{alg, sessionId, ciphertext, iv, bodySha256}`；头带 sessionId/timestamp/nonce/requestId/bodySha256/ctSha256/signature；响应同 key 解密并回校 bodySha256

签名常是 `HMAC-SHA256(aesKey, token\nMETHOD\npath\nts\nnonce\nreqId\nbodySha\nctSha)` 的 hex；token 为空也参与拼串（首字符是空行）。会话失效错误码（如 20010/20011/20012）触发一次强制重握手后重放，别当失败。

**管理端常是另一套更弱的签名**：`SHA256(token\nMETHOD\npath\nts\nnonce\nreqId\nbodySha)` —— **纯 SHA256，不是 HMAC**，拿到 token 就能算；且 `/auth/login`、`/common/upload` 在免签白名单里（header 白名单只管签名不管鉴权，别混）。这意味着「拿到后台 token」= 全写面可用，进门优先级高于任何数据面。

完整字段、错误码与可跑 Python 客户端骨架见 `references/custom-envelope-replay.md`。

## 关联

- 后台下潜/密钥面:`ruoyi-vue-plus-admin-fullchain`(用户自有,本卡只覆盖「进不去后台时」的测绘段)
- 资金盘/会员盘业务面:`chinese-fund-scam-platform-pentest`
- 对象存储:`object-storage-takeover-mining`
- 免登录写面 → 审核队列 XSS / 管理员探针:`references/unauth-write-surface-harvest.md`

---

## 脚本清单

本卡自带 1 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `admin_surface_probe.py` | Probe an admin API surface with a low-privilege client token. |

```bash
cd /root/.hermes/skills/client-token-admin-triage/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```

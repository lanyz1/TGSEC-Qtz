# RuoYi 系后台：登录之后怎么打

适用：`/prod-apiN` + `Admin-Token` JWT + `{"msg":"请求访问：…，认证失败…","code":401}` 的 RuoYi / RuoYi-Vue-Plus 派生产台（含白标多租户、号商/代理面板）。
目标：从一个低权租户会话里判断「能不能上平台层」，并且不把无效参数面打光预算。

## 1. 权限表就是路由图

`GET /<prefix>/getInfo` 回 `{user, roles, permissions[]}`。

- `permissions` 里 `*:*:*` = 超管；否则逐条就是你能打的路由白名单。按前缀分桶：`biz:*`（业务面板）、`monitor:*`（运维面）、`system:*`（RuoYi 后台核心）、`<tenant>:*`（平台/租户管理）。
- **先记住身份三元组**：`user.userId`、`user.deptId`、`user.roleKey`、`user.chargeId`。多租户过滤键常是 `deptId` 而不是 `chargeId` —— 改 `chargeId` 数据不变不代表 IDOR 不存在，先改 `deptId`。
- 有 `biz:*` 不代表有平台层：`charge`（客户/租户）角色握 130 条业务权限仍会对 `/biz/charge/*`、`/biz/dept/*`、`/system/*` 回 403。**一次性把这三族各打一发，403 就记下，别反复试**，把预算转到已授权的业务族。
- **`system:*` 条数为 0 ⇒ 角色/菜单/重置密码这条自提权线整族判死。** `@PreAuthorize` 会对 `system:user:list` 这类直接回 `403 没有权限`；反之 `system/user/resetPwd`、`system/role/changeStatus` 回 `500 系统异常` **不是**「已过鉴权的洞」，是缺参/异常路径（`resetPwd` 要 PUT + query 参数，不是 JSON body）。用不存在的 id 试过就算验证完，**绝不要拿真实管理员 userId 去确认** —— 那是锁号写操作，不是探测。

### 写接口的鉴权分级：一律拿不存在的 id 当靶

`changeStatus` / `unbindTwoStepAuth` / `setReplyAPI` / `resetPwd` / `setIs*More` 这类会改真人账号状态的端点，探路靶子固定用 `userId=999999`（保证不存在的 id），按响应分四类，四类都**不是洞**：

- `没有权限访问用户数据！` ⇒ 数据域校验存在（`dataScope`/租户比较真的在跑），越权不成立。
- `只能解除该主管下的客服二步认证` / `该账号已被转移到其他坐席！` ⇒ 业务归属校验存在，端点有鉴权。
- `你还没开通机器人托管` / `非法操作！` ⇒ 功能开关未开，先去 `getInfo` 读 `is*` 布尔位，别再换参数。
- `500 系统异常` / `错误ID:…` ⇒ handler 拿到空行后 NPE，既不是越权也不是缺参。

唯一的正向信号是「不存在的 id 也回 `200 操作成功`」——但它只证明**权限门放行**（端点没被 `@PreAuthorize` 挡住），不证明别人那行可写（0 行更新同样是成功）。要证可写，只能建一个**自己名下**的对象再对它打，不要为了确认去写真人记录。方法从 bundle 读（`changeStatus` 是 PUT，其余多为 POST），发之前排除 `@RequestMapping` 兜住的 DELETE 形态。

## 2. 会话与鉴权细节

- 过滤器 **先读 `Authorization: Bearer <jwt>`，再读 Cookie `Admin-Token`**。用 `page.evaluate` + `fetch` 驱动已登录浏览器时必须**手动补 header**；只带 cookie 会得到 `{"code":401,"msg":"认证失败"}`，看起来像「接口要权限」，其实是你没带 token。
- 令牌是 RuoYi 的 `login_user_key` → Redis 会话 UUID，**JWT 签名本身不构成提权**：伪造 payload 也没用（Redis 里没有那个 key）。HS256/HS512 密钥泄露只能用于「伪造一个已存在的会话」，不解决账号。**算法常是 HS512 而非默认 HS256**；拿若依默认 secret 列表各打一发，全 401 就记「secret 已自定义」收手，不做字典。
- 一个 token 在多个 hostname 生效时，先比对 `getInfo` 字节：完全一致 = 同一后端多域名，不是跨租户。
- **登录脚本写的 token 文件会过期，cookie 里的 `Admin-Token` 才是新的。** 遇 401 风暴先 diff 两处：`session.json` 里 `Admin-Token=([^;\s]+)` 的 JWT vs `token.txt` 里的旧串。每次 sweep 前从 cookie 重提并写回，比怀疑签名/权限快一个量级。
- **`/<prefix>/biz/userinfo/csLoginUrl` 这类「给自己发免密链接」的端点被边缘直接掐断：`HTTP 444` + 正文一个 `success`。** 444 是 nginx 主动断连（敏感响应不出网），既不是权限拒绝也不是参数错 —— 换 `csId`/换 method 全是白工，记「端点存在、响应被边缘阻断」并转别的面。**用响应头分辨是谁掐的：`cfOrigin;dur=0` + `server: cloudflare` = Cloudflare 自己合成的响应，源站从未被请求**（同一路径换四个域名打，结果一模一样）；只有源站 IP 的 80/443 可达才谈得上直连绕过，源站端口关着这条线就到此为止。**路径变形（`/./`、`//`、`;.css`、`.json`、`..;/`、`%49` 编码、改 POST）与同 zone 的 `*cs` 兄弟域全部 444 ⇒ 规则按 URL 关键词在整域生效，变形试一轮就够，别铺第二轮。**
- **别把版本门/防爬的请求头当身份用。** `abcCode` + `username` 头只是版本门（缺 `username` 即报「版本不一致」），不代表服务端拿它做鉴权：把 `username` 换成 `admin`、别人的账号名、数字 id、空串，四种取值打同一个归属校验接口，报错一字不差 ⇒ 身份只来自 `Authorization` 的 JWT + Redis 会话。一次四连测结束，不要在这里试冒充别人的身份。
- **`GET /<prefix>/system/config/configKey/<key>` 常无鉴权**（前端登录页要读配置）：`200` + `msg:""` 表示键存在但值为空，不是被拒。值得试的名字：`token.secret`、`sys.jwt.secret`、`sys.oss.accessKey`/`sys.oss.secretKey`/`sys.oss.bucketName`。全空说明该部署没走 `sys_config`（自研配置表很常见），别据此推断「密钥不可读」。
- **换 API 版本前缀不是绕过归属校验的手段，但值得三发：** 同一路径在 `/prod-api`、`/prod-api1`、`/prod-api3` 上的归属报错一字不差（本机实测），`/prod-api2` 回 502 = 该前缀的上游已死（与「路由不存在」不同）。三条前缀各打一发，同时确认「没有版本降级洞」和「哪条前缀还活着」。

## 3. 值得优先试的三个面

### `monitor:operlog` —— 可能不设租户过滤，但多数部署按 createId 锁死
RuoYi 的操作日志表里含**所有**账号的请求参数（改价、改端口、重置密码的表单是明文提交），所以值得看一眼：真放开就是横向拿凭据与口令。

- **方法是 POST，不是 GET。** `GET /<prefix>/monitor/operlog/list` 回 `500 系统异常，请联系管理员，错误ID:…`，照字面读成「日志表不可用」会白丢一条真线索 —— 先 grep bundle 的 `url:"/monitor/operlog/list"` 确认 method（前端是 `method:"post",params:e,data:t`：分页在 query，过滤条件在 body），再用页面内 `fetch` 发 POST。
- **判「有没有租户过滤」用两条对照，不要只看 total：** ①`{"operName":"admin"}` 或任一别人的账号名 → 回 0 条 = 结果按当前账号过滤；②body 里塞别人的 `createId`/`userId` → `total` 不变 = 服务端强制覆盖。两条都成立就是**只有自己的日志**，与 total 多大无关（实测 total=192 全是自己那一个操作人）。
- 先带 `beginTime`/`endTime` 限窗（body 顶层字段与 `params{}` 两种形态都试），避免全表扫描超时；限窗后条数应明显下降，不降说明时间条件没被接管。
- 配套口：`monitor/securityLog/list`（安全日志，字段更少但含登录 IP 与边缘节点）、`monitor/logininfor/list`（登录 IP/账号）。安全日志同样是 **POST + `createId` 硬过滤**，只回自己那几条；它和 operlog 是同一堵墙，验证一次就够，别当两个独立面各打一轮。

### `/common/upload` —— 后缀白名单，不是默认拒绝
- **先测匿名**：不带 token 打一发 `/common/upload`，回 `{"msg":"请求访问：/common/upload，认证失败","code":401}` = 需要登录。于是这条洞的定级是「**任意已认证租户用户**可在官方主域托管任意 HTML」，不是匿名文件托管，报告口径别放大。
- RuoYi 默认白名单常含 **`html` / `htm`**：可往主域传任意 HTML = **同源存储型 XSS/钓鱼页**（可打管理端）。`.jsp`/`.jspx` 一律拒。
- 文件名经 `FilenameUtils.getName` 净化：`../`、`..\`、绝对路径、`%00` 全部退化成文件名，**路径穿越不成立**，别把「originalFilename 里还带着 `../`」当成穿越证据 —— 要看返回的 `fileName`/`url`。
- 存储名会插入随机串再拼后缀（`pwn.jsp.html` → `pwn.jsp_<rand>.html`），不要指望双后缀执行。落盘路径形如 `/profile/upload/YYYY/MM/DD/`，返回 URL 常是 `http://`。
- **文件的公开访问路径带 API 前缀，不带前缀那条一定是 SPA 兜底。** 落盘 `/profile/upload/…` 直接 GET 会回 index.html（看起来「没落盘到可访问目录」），但把同一个路径挂到应用前缀下 —— `/<api-prefix>N/profile/upload/…`（`/prod-api1/…`、`/prod-api/…` 逐个试）—— 就是原始字节、`Content-Type: text/html`。判据只看三条一起：状态 200 + `text/html` + 正文是你上传的内容的**首字节**（不是 index.html 的字节长度）；只回 body 不算，`/profile/*` 的 200 是假命中。
- **上传返回的 `url` 常是 `http://`：直接 curl 会先吃 301 跳 https、再吃 CF 挑战页（`403 Just a moment`）。** 那是边缘拦截，不是文件没落盘 —— 判定必须用页面内 `fetch` 或带 clearance 的浏览器，别据此写「上传成功但不可访问」。
- **再往前一步验证 JS 真的执行**：Playwright 打开该 URL，读 `page.title()` 与 `location.origin` —— 标题变成你写在 HTML 里的标记、origin 等于面板域，才是同源执行；仅「返回了 HTML」只证明静态托管。
- **同源 XSS 的下一步不是「偷 cookie」，是先看 cookie 是不是 HttpOnly。** 面板 token（`Admin-Token`）一般为 HttpOnly，`document.cookie` 拿不到；能用的是同源 `fetch('/<api-prefix>/<path>', {credentials:'include'})` 再外带响应。这决定了 payload 形态，别写「可窃取管理员会话」而没验证过。
- **没有投递通道的同源 XSS 不是已成立的漏洞，只是「已认证内容托管」。** 先把权限表里所有「能往别人眼前推内容」的能力枚举干净（`notice`/`msg`/`message`/`bulletin`/`email`/`sms`/`push`/群发/话术库/工单回复），一条都没有就如实写「存储型 XSS 可执行、无投递链」，不要把上传成功包装成接管。

### `?csId=` / `?userId=` 全端点参数面

权限表里的 `biz:*:list` / `:query` 一条条打太慢，直接把全部 GET 端点 × 三条真实外部标识扫一遍，按「行里有没有别人的租户键」筛。三态对照、量级自检、元数据/内容/凭据三层定级：`references/bola-identifier-sweep.md`。

### `orderByColumn` / `isAsc` —— 有正则校验，不是注入口
- RuoYi 的 `SqlUtil.escapeOrderBySql` 只放行 `[A-Za-z0-9_ ,.]`；塞 `(select sleep(3))` / `updatexml(...)` 会**在查询前就 500 且零延迟**。
- 判据：**500 + 秒回** = 校验器拒绝（不可注入）；**500 + 延迟/超时** 或业务错 = 值真的进了 SQL。只有后者值得继续。
- 同理别在 `pageNum`/`pageSize` 上耗：类型转换在进查询前完成。

## 4. id 路径与方法混淆（会误伤）

- `/biz/<entity>/{id}` 常由 `@RequestMapping` 承接，**GET 也能触发 delete/update**，回 `{"code":200,"msg":"操作成功"}`。
- 发 id 之前先在 bundle 里查该路径声明的方法；批量扫 id 只对确认为只读的 handler 做。
- 已经发出去了：立刻重读 list 端点核对 `total` 与行数，并在报告里写明是否可能触及他人数据。

## 5. 判断这个租户值不值得继续

`total:0` 覆盖全部业务表时，先看资产表再下结论：

- `/biz/userport/list`（或 `port*`）有记录、`createTime` 是当天、到期时间只有几天 ⇒ **试用号商/代理租户**，只买端口不跑业务，**永远不会有粉丝/会话/聊天数据**。此时「没有数据」不是打不进去，是账号性质如此。
- 这类租户的提权方向是**角色/权限**（批量赋值 `roleIds`、创建子账号时塞角色、找 `permissions` 之外的未挂鉴权兄弟接口），不是数据 IDOR。
- **写面三种报错指向同一件事：账号没有租户/坐席归属。** 建客服秒回 `请求超时`（`chargeId` 空）、`sendMsg` 回 `该账号已被转移到其他坐席！`（带 wabaId 时）或 `WS账号已失效！`（带 WS 号时）、所有列表 `total:0`。这三条都不是字段名错、密码规则错或网络超时，换参数只会换来同一句；判死后整族收手、转读面。反过来说，`该账号已被转移到其他坐席！` 是**归属校验存在的证据**，不是参数错 —— 别把它读成「换 csId 就能发」。
- 报告口径：一句话说清「进的是哪一层」（租户面板 / 号商面板 / 平台管理），再给权限条数与 403 清单。把「登录成功」写成「打穿平台」会被当场打回。

## 6. 导出任务面（exporttask）：一条完整的判读链

先读 `getInfo` 的功能开关再决定要不要打：`isExportWs`（导出是否开通）、`isSecpass` / `isCsSec`（二级密码）。**开关为 1 不等于能拿到数据，开关为 0 时所有导出接口一律回「非法操作！」——读到 0 就直接跳过整族**，不要再试 `fileUrl` 变形。

流程固定：

1. `GET /<prefix>/biz/exporttask/list` 看字段与既有任务（只列自己的 `createId`，别人家任务不可见）。
2. 建任务：`POST /<prefix>/biz/friends/exportFriendsTask`、`/<prefix>/biz/account/exportBlock`、`/<prefix>/biz/task/exportAccountTask` 等。**必须带窄条件**（1 小时时间窗 / 单个 `csId` / 单个 `chargeId`）：不带条件等于让服务端对大表做一次全量 SELECT + 落盘，是可用性风险，也会拖慢自己正在跑的任务。
3. 轮询 list 读 `status`：**`0` 排队、`1` 成功且 `fileUrl` 有值、`2` 失败**。`2` 的典型原因是全表扫描超时/失败（`friends` 这类百万级表不带窄条件必然 2）——不是权限拒绝，别据此下鉴权结论。
4. `GET /<prefix>/biz/exporttask/getFile?fileUrl=<值>` 下载。**同一路径用 POST 常回 `500 系统异常`，下载一律用 GET。**

判读要点：

- **`fileUrl` 是服务器绝对路径**，形如 `/home/<deploy_user>/export/<name>_<chargeId>_<ts>.xlsx`：即使一行数据都没拿到，这一行也泄露**部署系统用户名**和导出目录，作为独立的信息泄露发现记录。
- **归属校验按任务记录的 `createId`，不按路径**：文件名里嵌着自己的 `chargeId` 就能下；换成别人的 `fileUrl` 下不了。`isSecpass=0` 时 `secPassword` 传空即可——这是校验顺序/设计选择，不构成越权。
- **判「跨租户导出」的唯一硬证据是文件内容**，不是任务能建成功。`200` + `Content-Disposition: attachment` + **0 字节** = 导出跑通但查询被租户条件过滤（本租户 0 行）⇒ 导出面不是越权点，**立刻停止换 `chargeId` / `csId` / `taskId` 重试**。只有文件里出现别人的 `chargeId` / `csId` / 手机号才是洞。
- 按 id 的导出（`exportAccountTask?taskId=<别人家真实 id>`）回 `200` + 0 字节 + 无 `Content-Type` = 静默拒绝，不要读成「成功但空」。

### 建号时的批量赋值：先建、再读回、再删

- 创建子账号类接口（`/biz/customerservice` 一类）接受 `roleIds` / `chargeId` / `deptId`：**塞别人的 `chargeId` 和更高 `roleIds`，再 `GET /<prefix>/biz/customerservice/{newId}` 读回实际落库值**。服务端若强制覆盖（`chargeId` 改回自己的、`roleIds` 只剩 `[100]` 客服），这条提权线当场判死，不必再去试 `system/user` / `system/role`。
- **建号接口秒回 `{"msg":"请求超时。","code":500}` ⇒ 不是网络问题，是租户外键没落。** 空体已回「用户账号不能为空」（说明字段名与校验都对了），补齐合规字段后仍瞬间超时：handler 在建号时去取调用方的 `chargeId` 并撞上空值。**这种空壳租户建不出任何子账号**，换 `login`/`userName`/密码规则/remark 全是白工 —— 记一次、收手，转读面。
- **`200 操作成功` 的建号响应不代表字段生效，唯一可信的是读回值。**
- **建号回 `500 系统异常` 不是字段名错，别继续换部门/角色组合。** 补齐 `deptId`（先 `GET /biz/customerservice/deptTree` 拿真实部门 id，通常是一棵 `集团 → 公司 → 测试部门` 的小树）+ `postIds` / `roleIds` 之后仍回「系统异常」= handler 在「插 sys_user → 绑角色 → 分配坐席配额」这条链上整体抛异常，与参数无关；连打十次后报错会转成 `操作过于频繁`（**建号端点带小时级频控，冷却 3 分钟复打仍未解**）。判据齐了就记「建号面在该租户不可用」，不要再拿它当进另一套面板的入口。
- **客服/账号列表对别人家的 `chargeId` / `csId` 恒回 `total:0`** = 列表按会话租户强制过滤（与 `dataScope` 取值无关），跨租户列客服不成立。别把 0 行读成「参数名写错了」再换一轮标识 —— 真正的判据永远是「返回行里有没有别人的租户键」。
- **每个测试账号用完立刻 `DELETE` 并重读 list 确认 `total` 回到 0**，报告写明「建 N 个、删 N 个、list total=0」，否则污染后续用户表分析。

## 7. 登录后越权普扫：按正文分桶，并识破三个假阳性

- **`system/menu/treeselect` 不是发现，但它是这条产品线的功能全貌。** 低权租户角色也能拿到整棵菜单树（实测 192 节点）：按一级节点归档就得到厂商交付的功能边界。**树里没有「域名 / 租户 / 代理 / 套餐 / 授权」模块 ⇒ 租户侧无法自绑域名，白标部署只能由厂商超管侧开** —— 于是「某个客户部署不在任何租户数据里」是结构必然，不是枚举没做够。拿到这个结论就停手，别再拿客服名/账号表/DNS 全量去追那个部署。
- **菜单树的外链是厂商文档，常常比租户权限表更全。** `getRouters` 里某节点的 `externalLink` 指向 `https://<vendor-host>/userManual.pdf` 一类文件时，整份拉下来抠路由表：能捞出**租户菜单里根本没有的模块**（安全日志、全局设置、审查账号列表、余额记录）。拿到名字再回 bundle grep 对应 URL 打一发 —— 模块存在但当前租户 `total:0`/403 就记「模块存在、无该租户数据」，比继续 fuzz 接口划算一个量级。
- 用既有 token 把端点表整表 GET 一遍判 BFLA 时，**按正文 `code` 分桶，不按 HTTP 状态**：`500 系统异常，请联系管理员，错误ID:…` = 路由存在但 handler 缺必填参数抛出（不是越权）；`403 没有权限，请联系管理员授权` = 权限层挡住（记一次就够，别反复试）；只有 `200` + 业务数据才是命中。实测 806 条里 419 条「200」，其中 416 条是缺参 500，真 200 只有 `system/menu/treeselect`（任何登录用户都通，只返回自己可见的菜单）和 `system/user/profile`（自己）——**这两条永远能通，不许当发现报**。
- **`/common/download?fileName=<绝对路径>` 对任何被拒路径都回 `HTTP 200` + `0 字节`。** 传自己刚导出的 `/home/<user>/export/…` 和 `/etc/passwd` 得到同一形态，既无 404 也无 403 —— 这里的「零字节」是**拒绝**而不是空文件；任何下载/穿越结论只能读正文字节，不能读状态码。
- **`/biz/exporttask/{id}` 详情即使对自己 list 里的任务也回 403**（详情挂平台管理员权限），详情路由上的 IDOR 不成立；下载只有 `getFile?fileUrl=` 一条路，别在详情 id 上烧预算。
- **带 `chargeId` 的模块端点（`counterWorker/*`）服务端按会话租户强制覆盖**：body 里塞别家 `chargeId` 仍 `total:0`，本租户没有这类对象时永远 0 —— 这与「参数被忽略的全局读」不同，是按会话分片的正常行为，判死后转别的面。

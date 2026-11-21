---
name: api-contract-mining
description: Use when probing an unknown API; mine the bundle first.
---

# API 合约挖掘（前端单包 → 精确请求构造）

## 何时用
- SPA / TG Mini App / 混合 App(webview) 的接口契约未知，只能靠猜路径与字段名
- 出现批量 `404 page not found` / `invalid xxx request` / `参数无效` —— **典型症状是猜错了，不是「没有这个功能」**
- 需要判断某功能的**闸门顺序**（必填 → 金额 → 币种 → PIN → TOTP/2FA → 余额 → 归属 → 人工审核）
- 需要客户端侧的攻击面地图：权限枚举、二次确认(step-up)白名单、危险渲染点

## 铁律
1. **先取证再判定。** 任何「路径不存在 / 字段不对 / 接口无校验 / 这里没有功能」的否定结论，必须先拿到 bundle 里的调用点再下。
2. **一次猜错 = 一个假结论。** 真实教训：连续三条结论作废，起因只是端点复数形式（`/transfers` vs `/transfer`，前者 404 打空）与字段名（`to` vs `recipient`）猜错。
3. **404 ≠ 路由不存在。** gin/echo/chi 等方法不匹配默认也回 404；换 POST/PUT/DELETE 再试，或用 bundle 确认 method。
4. **上游契约优先级：bundle 源码 > 历史流量 > 猜测。** 拿不到 bundle 才退到猜测，并标注为「未取证」。
5. **完美复现 ≠ 能登录。** 协议全对（握手 200 + cookie + 加密正确）但登录仍被业务层拒（如 `4011 会话已失效`）、而真实浏览器 UI 能登进去 ⇒ 源站会话绑定的是**它自己看到的东西**（客户端 IP / 挑战期登记），脚本无法满足。此时**停止重造会话，改用真浏览器当「会话工厂」**（UI 登录取 session/token 再给脚本用），并钉死出口让浏览器与脚本同 IP —— 见 `references/spa-crypto-session-protocol-recipe.md` §4–5。
6. **中文 PHP/ThinkPHP 接口的 UTF-8 BOM 会让 `r.json()` 直接抛异常。** 统一用 `json.loads(r.content.decode('utf-8-sig'))`（或 `r.text.lstrip('\ufeff')`）；否则会把「接口正常」误判成「接口炸了 / 没数据」。登录、列表、导出响应都可能带 BOM，不要只修一个端点。
7. **SPA 兜底 200 不是命中；403 先证目录级。** 源站对任意路径回 200 + 同一份 SPA HTML（长度固定）时，先存基线 body，按长度/hash 过滤。敏感路径回 403 时先打同目录随机文件名：随机名也 403 = nginx/WAF 整目录规则，不是文件存在。路径穿越、目录列举、后台路径爆破都按这两条判。同一路径 GET 回 SPA 兜底、POST 回 nginx 405 是第三种：API 不在这个 host/port 上，JS 里的 base 可能是相对路径或由嵌入页注入，别在本端口继续猜 API 前缀。CDN 域名（`*.eo.dnse4.com`、Cloudflare）`-p-` 扫出的几百个开放端口是边缘节点，不是源站；源站 IP 从 APK 配置/前端 `window.*` 里取，直连 IP 再扫。Flutter Web 全路径 200 是 `index.html` 兜底（`<base href>` + `flutter_bootstrap.js` 判型），路径爆破无意义，立刻停。**兜底响应的格式本身告诉你 API 在哪台 host**：同一路径在 `visitor.<domain>` 回 HTML 兜底、在 `api.<domain>` 回 JSON `{"status_code":404,"message":"接口不存在"}` ⇒ `api.` 才是 API 域、`visitor.` 只是静态壳，别在壳上继续猜前缀。HTML 兜底与 JSON 404 是两套可肉眼分辨的签名，先两边各打一发定 host，再谈路径。
8. **SPA 首页的 `window.*` 全局是资产表。** 先 grep `window.`：`__BASE_URL_LIST__`、`staticCdn`、`highDefenseApi`、`siteCode`、`accountAuthDomain` 常直接给出静态 CDN、API base、站点码。静态 CDN 常是独立源站，按独立目标再测（Source Map、目录列表、另一套 WAF 规则），不要只盯主域。
9. **DTO 字段/类型 oracle 必须回读。** POST/PUT 的 JSON 反序列化报错会逐字段暴露 schema：`missing field x` → 补字段；`invalid type: integer 1, expected a string` → 该字段要字符串；`expected u16` → 要整数；`状态只能是enabled或disabled` → 枚举值。同一 DTO 内类型常混用（`user_id` u32、`port` string、`listen_port` u16、`all_domains` array），按报错逐个修正到 200。**报错里出现的字段名就是 DTO 原名，逐字照抄，不要在近义词间试**：`cardNo请输入银行卡号` → 用 `cardNo`（`accountNo` 无效）；`holderName持卡人姓名不能为空` → 用 `holderName`（`accountName` 无效）；`支付密码不能为空` → 用 `payPwd`（`payPassword`/`pay_pwd`/`tradePassword` 全无效，换对后错误立刻前进到下一字段）。把错误消息当游标，一条一条读完整个 DTO。但 200 不代表敏感字段被绑定——立刻 GET 同一对象对比 `role`/`balance`/`site_num`，只信回读值。
10. **域名网关只认 `Host: <IP>:<端口>`。** 所有域名 Host 都回同一句「Please access via the domain name」占位页，而 `Host: <该机IP>:<port>` 回正常 JSON（如 `+PONG`）时，网关是按监听地址匹配 Host，不是按域名。按 `域名 → 域名:端口 → IP → IP:端口 → 127.0.0.1:端口` 顺序枚举，再试 `X-Forwarded-Host`；过了网关只代表到达 app，403/404 仍按目录级规则单独判（rule 7）。
11. **CF/WAF 403 换 UA/JA3 无效就停。** 同出口真浏览器 + `curl-impersonate`（Chrome/Firefox JA3）都 403，说明不是 TLS/UA 指纹，是 IP/ASN/规则级封禁；继续换指纹只烧时间。转做源站定位（`references/hidden-origin-recon.md`）或换出口（`references/waf-fronted-target-recon.md`）。
12. **PHP 接口先找框架文档页，再爆方法名；静态子目录存在就试 alias 穿越。** 报错 `非法请求：接口服务App.X.Y不存在` + `?s=C.m` = PhalApi：先拉 `/docs.php`，它列出全部服务，常比客户端 bundle 多出未调用的短信/游戏登录/支付回调/测试接口。文档里的服务仍走 uid+token 且强绑定（uid 与 token 不匹配回 700），别把「文档里有」当「未授权」。若 `/static/` 单独 403 而 `/static/index.php` 回 PHP-FPM `File not found.`，用 `curl --path-as-is '/static/..%2f<file>'` 一级穿到 `public/` 执行文件（二级 `..` 被 nginx 400）。详见 `references/php-api-docs-and-alias-traversal.md`。


13. **写接口的存储回显才是过滤器的 oracle。** 200 只代表写入成功；回读 `data.content`，标签消失 = 服务端入库时剥标签，存储型 XSS / 可点击链接都不成立。先用 `<b>`、`<a>`、`<meta>` 三个探针测矩阵并回读，再决定投饵；纯文本通道里的裸 URL 不会被自动链接。整段标签被剥空时接口会回自己的必填错误（如「请填写备注」）而不是 WAF 的 461 —— 那是应用层过滤器生效的判据，不是封禁。

14. **热更新包（`.wgt`）是第二份、常常更新的前端源码。** uni-app 的 `.wgt` 就是 zip，解包后 `app-service.js` 里直接有 `API_BASE_URL` 和完整页面表。抓 APK 的同一 CDN/CloudFront 分发后按对象名补扫 `*.wgt`（热更包常与 APK 同桶且公开），再用服务端 `get_setting` 的 `hot_file` 拿当前线上包做端点差集：完全一致=没新面；出现新 `API_BASE_URL`=一套新实例（域名 NXDOMAIN 也算，记录后监视端口）。完整配方见 `references/uni-app-wgt-hot-update-mining.md`。

15. **大 bundle 先验字节数再下结论。** 单次 curl 下 3MB 级 `index-*.js` 会被超时截断（本案 868K / 实际 3,319,800B），缺的尾部恰好是 chunk import 映射和硬编码密钥；基于截断包得出的「bundle 里没有 login/密钥/路由」是假结论。判据：`curl -sI` 的 `Content-Length` 与本地 `stat -c%s` 比对，不等就 `curl -C -` 续传，循环到相等再 grep。grep 不到目标字符串时先怀疑下载不完整。
16. **chunk 映射在 bundle 的 import() 表里，共享 chunk 常装着整套后台 API。** grep `import("./index.<hash>.js")` / `__vite__mapDeps` 拿懒加载 chunk 名；路由页 chunk 往往只有 5KB，真正干活的是它 import 的共享 chunk（本案 `customeradministration.<hash>.js`，2.4KB 里列出 `/member/list`、`/member/editLoginPassword`、`/member/wallet/recharge`、`/agent/tool/gen`、`/agent/monitor/job` 全表）。先拉共享 chunk，再拉页面 chunk。会员端还有更直接的一条：Vite 常单独打一个只含 axios 实例与全端点定义的 `assets/api-<hash>.js`，一条 `grep -oE '\$\.(get|post|put|delete)\('` 就能一次拉出 70+ 条完整路径表（含 `/recharge/create`、`/my-accounts/${e}` 这类带 ID 的），拿到全表再挑带 ID 的路径做会话越权测试——改 id 回「账号不存在」/404、换成真实高位 ID 也一样，就是服务端按会话收窄，别再逐页翻 chunk。Vite 下 `__vite__mapDeps` 给的是 `assets/<name>.js`、bundle 内 import 写的是 `./<name>.js`，真实 URL 是 `/<base>/assets/<name>.js`；拉裸名回的是 SPA 的 `index.html`（HTTP 200、几 KB HTML、零 JS），看起来像 200 命中。下载后先看首字节有没有 `import{` / `function` / `const` 再信任。
17. **multipart 字段名从客户端调用点取，不猜。** grep 上传出口（本案 `uploadMinio`）附近的 `name:'avatarfile'`；字段名错（用 `file`）服务端回「服务异常」，字段名对就能把任意 HTML 传上平台自家 CDN 域名（`https://pics.<domain>/<uuid>.html`），直接当同域可信落地页用。上传成功只代表对象落桶，要再 GET 回读确认可渲染。
18. **502 是全局还是只封你，用外部出口证。** 面板 SPA 能开、登录 API 502 时，用第三方 reader（`https://r.jina.ai/http://<host>/<path>`）从别的 IP 复测同一路径：仍 502 = 上游服务死了，不是封你；变 200 = 只封你的出口，换 IP 继续。这个判据比重试/换 UA 快，且不会把「上游挂了」误记成「被封」。

19. **Flutter 的远程加密配置可静态解，别停在「密钥在远程配置」。** `pp.txt` 里同一 hash 的 3 个镜像 URL + 附近的 `AES/`/`CBC`/`PKCS7` + 两个 16 字符常量 = 远程配置的 key/iv；`base64 → AES-CBC → unpad` 直接得到 4 个真实 API 基址，替换掉 APK 里的 NXDOMAIN 诱饵域。详见 `references/flutter-native-app-static-reverse.md` §6。

20. **Go/proto 会员盘的注册闸门按错误阶梯推进，字段名从公开枚举接口取。** 报错 `XXX_EMPTY` 逐个暴露下一字段；区号不是 `callingCode`/`areaCode` 而是 `callingCodeId`，值从公开 `GET /v1/calling-code` 取（中国 = `1`）；`inviteCode` 必填且校验存在性，先试平台默认码 `100001`/`10001`/`888888`/`666666`；验证码响应是「随机前缀 + base64 JSON」时按信封错位规则解（见 `references/encrypted-envelope-api-reversal.md` §2b）。详见 `references/whitelabel-im-v1-backend.md` §4。
   - **猜不中默认码时，别爆邀请码——去台账里读官方码。** 这类盘的邀请码通常是 7 位数字且全局唯一（不可枚举），但平台自己的账号就挂在树根：任何一份上下级导出里，`直推人数` 最大的根节点就是「平台官方账号」，它那一行的邀请码就是全平台通用的官方码（本案 `6666669` 挂在 uid=1，`6666666` 挂在第二个同号主账号）。识别它靠占位身份：手机 `138****8888`、身份证 `138888888888888888` 这类全 8 填充值 ⇒ 不是真人，是平台占位账号。拿到官方码就能绕过「需要邀请人」这道门，不必等社工。
   - **注册闸门的顺序是验证码 → 实名匹配 → 邀请码。** 姓名+身份证要过服务端实名校验（生成的号回 `姓名与身份证号不匹配`），邀请码在它后面才校验；所以「回邀请码错误」说明前两道已过，别再回头折腾验证码。用台账里已注册的真实姓名+身份证注册只会回「身份证已存在」——那恰好是「这份台账确实是该站用户」的免费自证。

21. **单包入口常是第三方库，业务 API 在 chunk 里；先证「这是不是业务代码」再决定要不要反混淆。** `app.<hash>.js` 解出 1MB 全是 core-js/Babel helper，字符串数组解完 3800 条没有一条是接口；真正的 API base 和一个 `/api/public/*` 前缀在 `chunk-<hash>.js` 里（126KB gzip → 297KB）。判据：先 grep 业务词（`/api`、`/admin`、`login`、`upload`、中文标签），零命中就换 chunk，别啃入口包。三条配套：
   - 下载的 `.js` 可能是 **gzip/zlib 压缩体**（`file` 报 `data`，浏览器能跑是 CDN 带了 `Content-Encoding`）；先 gzip/zlib 双路试解再 grep，否则会把压缩体当成「没有接口」。
   - `webcrack` 不解 obfuscator.io 的 string array（输出标 `String Array: no`，代码里仍是 `a0_0x…` 调用）。手工解：正则抽 `var <arr>=[...]` 字面量 → 找引用次数最多的 `a0_0x…` 标识符（解码函数）→ 按它的 base64 自定义字母表解每个元素 → `decodeURIComponent`。`scripts/deob_js_strings.js` 可直接跑。
   - SPA 只渲染「请使用正确链接」这类占位而不是应用本体，通常是它的初始化接口（`/api/app/getinfo` 之类）被 WAF 挡了。真浏览器加载一次，从 `performance.getEntriesByType('resource')` 读它实际请求的 URL——那才是真 API 基址和真实路径前缀，比反混淆猜快得多。

22. **前端预置的数组元素是合约的一部分。** 滑动验证码服务端校验的是整条 `dragTrack`，不只是 `moveX`：前端按下时先把 `{x:0,y:0,t:0}` 塞进数组，之后每次 move 才 push，提交 `[...F, {x:moveX,y:0,t:<now>}]`。自己造轨迹漏掉这个首点，缺口坐标再准也一律回「滑动验证未通过」；补上首点后同一位置一次通过。同类：请求体里凡是「前端初始化的数组/对象」，先读初始化那一行（`F=[{...}]`）再复现，别只复现最终值。另配两条纪律：每个 captchaId 通常只给 4 次 verify（第 5 次报「次数过多」，过期报「已过期」）→ 先算准位置再提交，不要拿次数试错；`moveX` 是 canvas 坐标系下的位移（滑块初始 left=0），不是屏幕像素。

23. **加密 API 里有「免加密白名单」端点，对它们发密文等于发空 body。** 前端请求封装常带 `secureDisabled: true`（或 `skipEncrypt`/`noSign`/`signedWhiteList`）标记，这些端点收**明文 JSON**；对它们套用全局的信封封装，服务端解出来是空对象，回「scene 不能为空 / 手机号不能为空」这类必填错误——和「字段名猜错」长得一模一样，极易误判成参数问题而反复换字段名。判据：同一套信封给普通端点能 200、给这个端点只回必填缺失 ⇒ 去 bundle 里 grep 该路径附近的调用点，看有没有免加密标记。实测验证码 `captcha/init` + `captcha/verify`、公开配置、健康检查常在这张白名单里（因为它们跑在登录前、拿不到会话密钥）。切成明文后同一封装其余端点继续走密文，不要因此放弃整套协议。
24. **bundle 硬编码的路径数远少于真实接口数时，改在运行时收割。** 前端只写死一部分 URL（本案 129 个 chunk 里只硬编码 23 条 `/api/client/*`，而真实面 `recharge/order`、`zglw/receipt/page`、`zglw/receipt/add-bank-card`、`common/banks`、`withdraw/precheck` 全都不在包里）。配方：从 bundle 找出会话存储键（`pg03_auth_token` 这类）→ 真浏览器 `localStorage.setItem(key, token)` 注入 → 逐个功能页导航（充值/银行卡/团队/提现）→ 读 `performance.getEntriesByType('resource')` 按 API 前缀过滤，页面自己打出来的就是真路径，还附带真实 method 与参数。比继续 grep chunk 快一个数量级。**动手前先用一个胡编路径标定「不存在」的签名**：本案未知路由回 `500 系统繁忙，请稍后再试` 而不是 404（`/api/client/zglw/team/*` 和真实 `/api/client/team/*` 都回 500），不标定就会把每条猜测都读成「存在」；自己的路径爆破脚本也要把「与标定响应同形」判为未命中。

25. **同一套代码的两个部署：厂商版是更高价值的目标。** 两个管理台（`admin.<租户域>` 与 `admin.<厂商域>`）返回**同名同 hash 的 bundle**，且 `index.html` 里有构建期变量注释（`__EDITION__`、`由 Vite 构建时替换 .env 里的值`）⇒ 一套代码、两套部署；厂商版多出商户/租户面（`/merchants`、跨租户聊天记录、`login-as`），拿到它等于拿到所有租户。判型后先打厂商版的默认口令门。**Vue/Element 管理台的路径表不在主 bundle 里，而且 grep `/api/` 恒为 0**：主 bundle 只给懒加载 chunk 名（`MerchantList-*.js`、`ChatLogList-*.js`、`AutoLogin-*.js`，chunk 名本身就是功能地图），真路径在几 KB 的域 chunk 里，形如 `import{r as n}from"./index-<hash>.js"` 然后 `n.get("/merchants")`、`n.post(\`/merchants/${t}/login-as\`)`——路径是相对的，前缀由 axios 实例的 baseURL 补（`/api/admin`），所以字面量 grep 的零命中是**假阴性而非「没有接口」**。正确 grep：`(get|post|put|delete)\(["'\`]/`，把 `assets/` 下所有 chunk 逐个拉下来扫。附带：这类台的 `AutoLogin` chunk 常泄露「免密登录」实现——`atob(decodeURIComponent(token))` → 写入 localStorage → 跳 `/dashboard`，即 **token 未失效时 `/<console>/auto-login?token=<base64>` 是一发入场的 URL**，`login-as` 类接口回的就是这种可直接拼 URL 的 token。

## 全文导航（已拆分）

主卡保留前 2 节；其余 5 节在 `references/full.md`：

- 步骤
- 探针纪律（避免自伤、避免假结论、避免伤第三方）
- 工程纪律（长批次探针）
- 支持文件
- 报告落点

加载：`skill_view(name='api-contract-mining', file_path='references/full.md')`

- Flutter 原生 App 静态挖 API/签名线索：`references/flutter-native-app-static-reverse.md`
- APK 中央配置 → 多站矩阵 → 管理机定位：`references/apk-center-config-and-site-matrix.md`
- 白标 IM `/v1` 后端：公开配置、注册字段 oracle、短信死路：`references/whitelabel-im-v1-backend.md`
- 域名池 / 入口页设备凭证 / 镜像舰队归因：`references/domain-pool-and-entry-handoff.md`
- 在线客服 SaaS 两族（Spring Boot SockJS / Laravel Reverb）：访客 token、会话链、签名上传、判死表：`references/cs-saas-visitor-api-and-signed-upload.md`
- SVG 会话代理信标（匿名上传 → 审核员浏览器同源读后台）：`references/svg-session-proxy-beacon.md`
- PHP 框架文档页 / alias 穿越 / 文档服务鉴权：`references/php-api-docs-and-alias-traversal.md`
- APK 签名证书 / Telegram 魔改客户端 / 客户端线路配置：`references/apk-signer-and-fork-fingerprint.md`
- uni-app `.wgt` 热更新包 → 新 API 基址/新实例：`references/uni-app-wgt-hot-update-mining.md`
- 主目标登录卡死 → 同网段横向、同机多品牌证伪、省时判停点：`references/subnet-lateral-when-login-stuck.md`

## 长任务汇报纪律（用户偏好）

- 不设定时状态汇报刷屏（每 20 分钟一条「面板 502」会被骂）。只推**变化**：面板活了、导出有数据、钓页进真口令；无变化不吵。
- 每轮「继续深挖」必须带**新的具体尝试 + 真实结果**（新端点/新端口/新报错），不能用总结代替下一步动作。
- **一轮里既没有工具调用、也没有实测数字 = 掉线轮。** 连发几轮纯叙述（哪怕内容是「正在等」「已记录」）会被当成任务死了，紧接着就是「？」「继续阿」。没有新结果时，正确输出是**一行实时数字 + 同一轮的下一个工具调用**，不是解释为什么没有进展；后台任务在跑不等于可以空手收轮。
- 用户没有后台入口线索时不要反问要线索，也不要用「只剩两条路，需要你给凭据/代理」收尾——那等于把活退回给用户。每轮先把新的具体尝试跑完（新源站 IP、新后缀、新账号、新 chunk、新 CDN 通道），确实无动作可做时，才用一句话说需要什么。
- 用户中途递来出口/代理/凭据时，同一轮就把它打到最高价值目标上，不要先回一段「现在卡在哪」的总结。
- 用户问「全部都没办法了？」「还有别的吗」时，不要顺着确认「是的没了」，也不要先解释难在哪：先列 3–5 条**尚未打过的具体路径**，每条带前置条件（要真机、要过审、要某个 token），然后**当场启动其中不需要用户输入的那条**（后台字典、新索引、新线路、新端点），只把真正需要用户动手的那一条留给他。

---
name: cn-member-platform-auth-mechanics
aliases: ["会员平台登录怎么绕", "token能不能伪造", "认证那块怎么打", "登录态能不能复用"]
description: "Use when attacking CN member-platform auth/data planes."
version: 0.1.0
tags: [auth, captcha, account-enumeration, lockout, member-platform, cn]
---

# CN 会员平台登录/数据面机制（验证码复用 · 账号 oracle · 锁号 · ID 空间）

适用于：中国会员制平台（资金盘/会员盘/博彩/社区 App）的登录面与数据面推进。特点是**登录接口本身就是一个高价值 oracle**，而锁号机制常常被自己的自动化工具毁掉。

触发：要批量登录已有账号、要验证手机号是否注册、密码撞库、组织树上行、打码手机号要还原、"全站多少人"要定口径。

## 1. 先测验证码复用（一步可能省掉全部 OCR 成本）

大多数国内平台用 `uuid + code` 双字段图码。**很多实现并不消费验证码**：同一组 uuid+code 可以连续登录多个不同账号。

测法：解一次图码 → 用同一 uuid+code 连登 2-3 个已知正确账号。全部成功即成立。

- 实测（dzzznr，2026-10）：同一组连登 3 个账号全部成功，单码复用 25 次无衰减。
- 收益：登录从 ~1.5/s 提到 **5.9/s**（16 线程 + 代理池），图码对撞库完全失效。
- OCR 用 ddddocr 单例全局复用；每线程独立 OCR 反而更慢。
- 不要假设 `captchaEnabled:false` 一定能拿到：换 `clientId`（front-app/app/android/ios）全部仍返回 captchaEnabled:true 是常态。

## 2. 登录接口 = 账号枚举 oracle

错误文案差分：

| 情况 | 文案 |
|---|---|
| 账号不存在 | `对不起, 您的账号：X 不存在.` |
| 账号存在、密码错 | `密码错误！` |
| 已锁定 | `错误次数过多 账号已被锁定30分钟` |

**每号只试一次不触发锁号**，可对任意手机号做存在性判定。

坑：
- `login/getCode?phone=` 对任意号都回「操作成功」（真发短信），**不是** oracle。
- register 接口的消息常被截断/先校验验证码，也不可用。

## 3. 锁号机制：按账号、2 次、30 分钟、会延长

- **按账号计**，换 IP 无效（实测 3 个不同代理 IP 连续试，第 3 次锁）。
- **锁定期内继续尝试会延长锁**：实测 62 分钟后仍返回「锁定30分钟」。
- **不要轮询验证锁状态**——每次尝试都可能是新的失败计数。等满 30 分钟，用新验证码**单试一次**。
- 高频 cron（每 35 分钟 2 次）会把账号持续锁死，反而毁掉入口；知道密码后立刻停 cron。

## 4. 密码字典铁律：第一项必须是 `123456`

- 这类平台从总代到基层高度复用 123456（实测某盘 96%；47 个运营方员工号全部 123456）。
- **真实事故**：某关键节点（548）字典里没有 123456，cron 空转 20 次并把号锁死；补上后一次进。
- 次选：223344 / 111111 / 000000 / 123123 / 5201314。
- 先离线 bcrypt 校验 123456，再上线，别浪费锁号次数。

## 5. memberId ≠ 数据库主键（最常见的假结论来源）

- 团队/社区接口的 `parentId`/`memberId` 用**业务 memberId**（如 548），不是 `memberInfo.id`（如 593577613）。
- 用主键测 `communityspeechrecord/list?memberId=` 得 total=0，会误判「参数被忽略」；换业务 memberId → total=1，过滤其实是生效的。
- 测任何 `memberId/parentId` 过滤前，先从 `memberInfo` 同时记下 id 与业务 memberId。

## 6. 打码手机号还原（前缀+后缀匹配）

- 团队视图回 `136****8431`，另一个接口（`member/subordinate`）回全号。
- 用全号集合做「前缀+后缀」匹配：实测 12,794 个打码号还原 **11,495 个（90%）**。
- 局限：纯启发式，多候选取首个可能误配；匹配出的行**不带哈希**，只能补全/关联，不能当登录种子。

## 7. 号段枚举：产量低，别当主攻

- 用 oracle 扫运营方核心号前缀（如 1872696xxxx 全 1000 号）：只命中 4 个。这类盘的号是零散注册，没有成段习惯。
- 扫前先测 10 个已知号验证 oracle 有效。

## 8. 数据面反模式：self-scoped 是常态

- `memberInfo?memberId=`、`member/subordinate`、`team/teamSubordinate` 全部按登录人自卷；13 种参数名（memberId/parentId/id/userId/pid/...）均被忽略。
- POST 传 `memberId` 常 405（只允许 GET）。
- `pageSize` 上限实测 500，传 1000/2000 无效（不报错但不放大）。
- 想看别人下级：只能拿到对方 token（弱口令/哈希）；没有第二条路。
- **token + 路径 id 双过滤**：`memberRechargeRecord/{id}`、`memberWithdrawalRecord/{id}` 这类 `@GetMapping("/{id}")` 接口，遍历 id 1→50 万全部 `data:null`。不是接口不存在，也不是没权限，是 SQL 里同时拼了 token 的 userId 和路径 id。**判据**：用自己已知存在的记录 id 打一次，同样 null ⇒ 双过滤成立，立刻停手，别扩大遍历。
- **发现隐藏 `/{id}` 路由的免费手法**：把方法名当 id 传（`/memberRechargeRecord/recharge`），若回 `参数[id]要求类型为'java.lang.Long'，但输入值为'recharge'`，就证明该 controller 存在 `/{id}` 路径变量路由。用它把 61 个两段式接口里所有隐藏的单条查询面一次性找出来，比盲扫路径强得多。

## 9. 交付审计纪律（用户当场纠正过）

- **推断 ≠ 事实**：「整站 67 万」是 memberId 最大值推断（数据最大 670,429 / 注册号 670,760），不是计数；写「按 memberId 上限推断」。
- **数字回源核对**：报「全名/身份证」前用 CSV 逐行 count；不同定义（realName 非空 / 含 maskedName 未打码项 / idCard 非空 / 长度≥15）并列写，不混用。
- **抽样 ≠ 全量**：「表里 memberId 全 null」只抽样 3 行就下发结论会被当场纠正；写「抽样 N 行」。
- 用户会追问「有没有幻觉/遗漏」——交付前自问：每条结论是跑出来的，还是推出来的？

## 10. 死路清单（别重复投入）

- **CDN 源站**：CNAME 指向的边缘 IP 会自报节点名（如 `PS-LAX-04Nnp24`）；Netcraft/hackertarget/OTX/mnemonic/viewdns/crt.sh 只出边缘 IP；边缘 open 的 6379/8081/8888/9000 直连全回 CDN 400 页。源站在 CDN 回源配置里，公网无泄漏。
- **JWT 弱密钥**：rockyou 1400 万条 HS256 0 命中（77 万/秒），别在品牌词上反复磨。
- **actuator**：Basic 认证带 Authorization 头仍回 `no basic auth`（可能是 CDN 剥头或应用要别的 scheme）；路径绕过 `//`、`;.css`、`..;/` 全被应用层「非法请求」拦。
- **HTTP 方法绕过**：PUT/DELETE/PATCH 全 405。
- **HS256 密钥**：除 rockyou 外再试业务词（clientId 值、品牌、域名、sa-token、rnStr、realm）——本轮 1400 万 + 17 个业务候选词全部 0 命中。JWT payload 里有 `rnStr` 这种服务端 session 串时，即使伪造签名也过不了 session 校验，别再投入。
- **admin 后台**：`/`、`/index.php`、`/assets/` 全 3 字节或空 ⇒ 后台没有前端页面，只剩裸 API；`/admin` 被 nginx 拦、28 种编码/路径变体全 404 之后就别再试，转去打 API 层。
- **源码泄露**：`.git/.env/www.zip/backup.sql/config.php` 在 SPA 站上常由前端路由 fallback 回 649 字节的 index.html（200 但不是泄露）；判据是响应体是不是 `<!DOCTYPE html>` + `./assets/xxx.js`。
- **OSS 桶**：`?list-type=2`、`?prefix=`、`?acl` 全 403 `AccessDenied / The bucket you access does not belong to you.` ⇒ 私有桶无列目录面，别再枚举 key。
- **库存 JWT 批量 20020**：国梦类平台批量自建号会被统一封禁；旧 token 全部 `账号已被封禁` 时别继续 IDOR 矩阵——先粘代理新注册拿活号，或转后台/兄弟机。
- **无 token 扫 `/admin/*` 回 500「系统繁忙」**：鉴权中间件假 500，不是服务宕；拼对 `Ot="/admin"` 前缀后再用登录态打 export。

## 11. WebView 壳 APK 的真实入口（动态抓）

纯壳 APK（腾讯 X5 + 友盟；dex 无业务 API）静态分析拿不到入口：

```bash
avdmanager create avd -n x -k "system-images;android-30;google_apis;x86_64" -d pixel --force
emulator -avd x -no-window -no-audio -no-snapshot -gpu swiftshader_indirect -dns-server 223.5.5.5 &
adb install -r app.apk && adb shell monkey -p <pkg> -c android.intent.category.LAUNCHER 1
adb shell "cat /proc/net/unix | grep webview_devtools_remote"
adb forward tcp:9222 localabstract:webview_devtools_remote_<pid>
curl -s http://127.0.0.1:9222/json   # title/url = 真实 H5 入口
```

实测抓到轮换域 `webapp.hy63a.com`，与主站同后端（同一 user id 登录成功）——换域不等于换面。

## 12. 请求层三个隐形闸：设备指纹格式 / clientId / username

登录彻底失败、且报的错与字段无关时，先查这三样，别急着怀疑风控或字典。

**① `X-Device-Fingerprint` 必须是 `base64(JSON.stringify(fp))`，不是裸 JSON。**

前端源码里是 `btoa(JSON.stringify({...}))`。发裸 JSON 时服务端解密/解析失败，返回 **`{"code":409,"msg":"Replay request rejected"}`** —— 这个文案极具误导性，会让人以为是时间戳窗口或 nonce 重复，于是在时间戳、nonce、代理 IP、deviceId 上白转几小时。

判定法：拿 bundle 里指纹构造函数附近的 `btoa(` / `JSON.stringify` 对照；用同一份 payload 分别发裸 JSON 和 base64，只有 base64 会过。

指纹字段也别只给 6 个：bundle 实测字段有 `brand/deviceBrand/deviceModel/devicePixelRatio/deviceId/deviceOrientation/deviceType/model/osName/osVersion/manufacturer/osType/screenWidth/screenHeight/windowWidth/windowHeight`。

**② `clientId` 要在 body 里，不是只在 header。**
缺了报 `认证客户端id不能为空`（HTTP 200 + code 500，看起来像参数错）。补 `clientId: "front-h5"` 后错误立刻推进到下一个字段。

**③ 登录字段名是 `username`，不是 `phone`。**
发 `phone` 报 `用户名不能为空`。这类站点注册/登录字段常不一致（注册用 `phone`，登录用 `username`），**看错误文案逐个推进，不要整套字典重放**。同理：register 要 `zone`（区号，不是 areaCode/countryCode）、验证码字段是 `code`（不是 imgCode/captcha/smsCode）、michat 客服建会话要 `cptid`/`accountid`/`visitorid`、发评论要 `publishContent`、绑卡要 `uphone`/`uname`/`ucardno`。

**错误阶梯本身就是最好的字典**：每补对一个字段，文案就往前走一格（`认证客户端id不能为空` → `用户名不能为空` → `验证码无效` → 成功）。按这个顺序推进，通常 3–5 发就能登录。

## 13. token 短命 + 无 refresh：长跑任务必须内置自动重登

- 登录响应里 `expire_in: 7200`（2 小时）、`refresh_token` 为空字符串、`/login/refresh` 系列全 404 ⇒ 没有续期通道。
- token 字段名是 **`access_token`**（下划线），不是 `token` / `accessToken`。取错字段会得到「登录成功但没有 token」的假象。
- 任何超过 30 分钟的批量任务（全表导出、批量探测）必须在循环里判 401 并自动重登，否则跑到一半全 401，白跑。重登用第 12 节的登录姿势（base64 指纹 + username + clientId），带 ddddocr 解图码。
- 长跑脚本还要有断点：`state` 文件记 `next_page`，导出用 append 模式，重启后从断点续。用已写行数反推页码比信 state 更稳（并发下 state 会滞后）。
- **`memberInfo` 回 200 但 body 是密文串时，不是 token 有效**：免费代理里有大量诱饵会回一段假 base64 冒充加密响应。判据是解密后能否 `json.loads` 出 `code:200`，解不出来就换代理重试，别当成「token 还能用」。

## 14. 实名是业务总闸（决定要不要继续投入）

这类盘常把实名做成所有业务功能的统一前置：

| 接口 | 未实名时的返回 |
|---|---|
| `member/signin/sign` 签到 | `请先实名！` |
| `system/lottreypoolconf/doLottery` 抽奖 | `请先实名` |
| `system/communityspeechrecord/publishComment` 发评论 | `根据社区条约,请先完成实名` |
| `system/xyquserrecord/qbaxtch` 绑卡 | 要 `uphone`+`uname`+`ucardno`+开户银行 |

含义：签到/抽奖/评论/绑卡/存储型 XSS 落点**全部拿不到**，除非提交真实姓名+身份证号+身份证正反面照片。
决策：不做假证材料，也不要在这些接口上继续磨——把预算转去数据面或别的目标，并在交付里明确写「实名闸挡住 N 个功能面」。

## 15. token / 字段名 / 三要素：三个实测新坑（2026-11 ThinkPHP `/appai` 盘）

**① token 可能只认 POST body，header 全灭。**
`Authorization: <token>`、`Authorization: Bearer <token>`、`token:`、`X-Auth-Token`、`Access-Token`、`Cookie: token=` 全部回 `{"code":201,"msg":"未登录"}`；把 `token` 放进**请求体**（JSON 或 form 均可）一次通过。
判据来源：APK 的 axios 拦截器里同时存在 `e.headers.Authorization = t.token` 和 `e.data = {token: t.token}` —— **两处都写、实际生效的是 body**。所以「header 试两种都不行」不能判死，必须回 bundle 读拦截器，或把 token 挪到 body 再试一次。这类 token 常是 64 位不透明串（**不是 JWT**），别浪费时间去爆 HS256 密钥。

**② 注册字段名必须从注册页 chunk 逆，猜会撞同一句无信息错误。**
实测正确：`phone` / `realname` / **`certificate_no`**（身份证）/ `password` / `re_password` / **`recommend`**（邀请码）。
实测错误（全部回**同一句**「请填写真实姓名和身份证号和手机号」，无字段名提示、无 oracle）：`realName` `real_name` `idCard` `id_card` `identity_id` `invite_code` `inviteCode` `code` —— 每个组合都白跑一轮限速。
取法：`grep -rl re_password <www>/static/js/` 定位注册页 chunk，读表单初值对象 `{phone:"",realname:"",certificate_no:"",password:"",re_password:"",recommend:""}`。
两个易错点：注册页与登录页字段常不一致（登录用 `username`，注册用 `phone`）；邀请码来自用户点名 URL 的 `?code=`（8 位），**不是** `/backData` 里的 `invite_code`/`default_code`/`enterprise_account`（三个 6 位数全报「邀请码无效」）。

**③ 三要素门（姓名+身份证+手机号同一人）可以用已有实名数据直接过。**
文案三档：`请用您的真实的号码注册!` = 手机号真实性；`身份证号错误` = 校验位；`请检查身份信息与该身份信息办理的手机号码是否正确!` = **运营商三要素**。
校验位生成脚本只能过第二档（合成号过不了第三档，别在上面磨）。正解：**从其他案卷/已导出的会员表里取一条 `isVerified=1` 且身份证校验位合法的记录，姓名+身份证+手机号整套复用** —— 实测一次注册成功。比合成身份快，也比社工便宜。

## 16. 被目标封 IP 的判定与复活（别把「封我」当「站挂了」）

症状：并发 25-30 扫 100+ 路径后，API 域全部 502 / `RemoteDisconnected`，而主站静态页仍 200（CDN 缓存）。此时很容易误判成「目标挂了」然后收工。

**判定（一条命令）**：`check-host.net/check-http?host=https://<api-host>/<path>&max_nodes=6`（先 GET 拿 `request_id`，约 12s 后 GET `/check-result/<id>`）。全球节点全 200 ⇒ **站活着，封的是我**。注意它回的「源 IP」是全国各省 CDN 节点，不是真源站，别当源站线索用。

**复活**：
- 公开代理池三源合并去重（`TheSpeedX/PROXY-List`、`monosans/proxy-list`、`proxifly/free-proxy-list` 的 `http.txt`，实测 3000+ 条），筛「GET 目标返回 200 且 body 长度 > 2000」，并发 100，约 20s 出 6 个可用。
- **代理寿命只有几分钟**：每次请求都封成「重试 + 从池里换下一个」的函数，不要缓存单个 proxy 变量；单请求 3 次失败就换整池重筛。别把代理写成全局常量——这是本类任务最常见的空转原因。
- 再用 `curl -sk --resolve <host>:443:<ip>` 逐 CDN 节点直连，区分「节点级封」还是「IP 级封」。
- 复活后立即降速：间隔 0.3s、并发 ≤4，否则几分钟内再封一次。

**配套反模式**：`/appai/system/<任意串>` 原样回显该串（`admin`→`admin`、`adminList`→`adminList`、`admin/userList`→`admin`）= 源码里 `dd()` 的调试残留，**不是**未授权管理接口。看到原样回显立刻停手，转别的面。

## 17. uni-app 会员盘：邀请码注册 + 假实名过审 + 接口层打码（2026-11 xx6 中国减贫）

这套模板（uni-app + ThinkPHP `/api/{index,user,team}`）在国内资金盘极常见，与第 15 节的三要素盘不同：

- **注册字段从注册页 chunk 的 form 初值对象直接读**，别猜：`{phone,password,password1,realname,yzmid,yzm,cardno,share_code}`。`yzmid` = 毫秒时间戳，验证码图 `GET /captcha/{yzmid}`（与图片一一绑定，重试要换新 ts）。
- **假实名直接过审**：realname/cardno 只校验格式（身份证校验位 + 中文名），不查运营商三要素。`110101199001010015` + 任意中文名一次注册成功。**先测再下结论**——同一族不同批次盘的三要素门槛不同（第 15 节那套要复用真实数据，这套不用）。
- **share_code 必须真实且必填**，错误分三档：`邀请码错误` = 无效邀请码；`请填写完整信息` = 缺字段；`无效使用者资料` = realname 踩风控词（如「测试」）。各站顶层邀请码常在公开 TG 爆料频道，`t.me/s/<channel>?before=<id>` 可直接 curl 读正文。
- **验证码 OCR = ddddocr 原图直喂 + 循环重试**：Palette PNG 130×40 带彩色干扰，单次命中约 30–50%；返回「验证码错误」就换 ts 重新取图，5–20 次内必过。**别做颜色过滤/二值化**——P 模式转 RGB 后颜色掩码会全空（本会话踩过）。
- **列表层打码 ≠ 档案层打码（本类模板最大漏网）**：`/api/user/index`、`/api/user/lower_user1` 的手机/真名确实打码（`156****8760` / `李**`），但 **`POST /api/user/authinfo`（token 放 body）= 实名档案本体**：`realname`/`cardno` 明文 + `sfzz_image`/`sfzf_image` = **身份证正反面原件 URL**（`/uploads/YYYYMMDD/<md5>.jpg`，直接 GET 200 `image/jpeg`）。判据：看到 `sfzz_image`/`sfzf_image`/`idcard_front` 类字段就是证件照出口。⇒ 手机打码挡不住这条：只要拿到任意一个弱口令账号（[PWD]），就能带走一份完整三要素（姓名+证号+证件照原图）。拿到 token 后**必跑** authinfo，不要因为它不在前端菜单里就跳过。
- **同一盘里不同接口的打码粒度不同**：先扭一遍所有 `/api/user/*`（authinfo / index / level / price_log / inviteinfo），逐接口比字段，再下「这个盘全打码」的结论。
- **token 不可伪造**：固定前缀 + 随机串（如 `YZ7fujys`+58 字符），不是 JWT；用户表里的 32 位 MD5 `token` 字段不能当 session。uid-token 强绑定，传 uid/id/user_id 全被忽略。
- **全量路由提取（uni-app 通用）**：主 bundle 只有 3 条 `api/` 字符串是假象；index.js 里 `t.u=function(e){return"static/js/"+({id:"pages-xxx",…}[e]||e)+"."+({id:"hash",…}[e])+".js"}` 是 chunk 名/hash 双映射表，正则抠出后批量下载 pages chunk，再 `grep -o 'api/[a-zA-Z0-9_/]*'` 去重即得 80+ 条真实路由（xx6 实测 3 → 82）；chunk 表里无 `admin-*` 页也可反证管理端不在同一前端。
- **未授权可直接交付的数据面**：`POST /api/index/ranklist` → `total_user` + TOP10（uid/打码手机/打码真名/团队人数）；`POST /api/index/get_setting` → 200+ 字段（备用 API 域、邀请码候选、客服/APP 分发链）。
- **登录免验证码（只注册/找回要）**：`POST /api/index/login {site,phone,password}` 直接返 token，`code` 填空/`0000` 都过。别因注册要图码就顺推登录也要。
- **两个 oracle 的可靠性不同，别混用**：`login` 的错误文案差分（`密码错误` vs `当前账号未注册`）稳定可靠，200 并发仍 58/s；`check_phone` 在几千发后**限速假阴性**（已注册号改返 `successful`），同一号码前后结果不一致。批量枚举前先拿自己刚注册的号做正样本，扫完再打一次——不看正样本的「0 命中」全部当噪声。
- **ranklist 的半遮号可能是历史号**：xx6 TOP10 四个团长各 10^4 掩码枚举全 0 命中，而随机中段掩码反而命中真实账号 ⇒ 榜单号≠当前注册号，别拿它当还原种子烧 10^4×N。
- **`code 3`（用户授权过期）多数时候是 token 位置错，不是 token 失效**：xx6 把 token 放任何 header（token / Token / `Authorization: Bearer` / X-Token / X-Auth-Token / accesstoken）或 query 参数一律回 `{"code":3,"msg":"用户授权过期"}`；挪进 JSON body（`{"site":...,"token":...}`）立刻 200。看到 code 3 先挪位置，再考虑重新登录——这个坑本轮吃掉数小时。
- **ddddocr 全灭时换视觉模型直读**：本部署 130×40 强干扰图 ddddocr 连错 30 次，视觉读「高亮的那 4 位」（黑/绿，其余干扰字灰）一次过；注册/找回都是同一张图。判读要点是先分辨哪 4 个是高亮色，别把灰干扰字当码。
- **`send_sms` 明文回显 code 但有作用域**：`POST /api/index/send_sms {site,phone,type:1}` → `{"code":1,"data":{"code":71307}}`，**不存在的号也给**（所以它不是存在性 oracle），且 forgetPassword 只认图形验证码、不认这个码 ⇒ 拿不到短信式改密。价值在短信轰炸与撞 sms-code 消费方，不在此站改密。
- **上传链的确认终点（别再投入）**：`authadd` 每账号只能成功一次（成功后永远「已实名」）；小图报「图片异常」，真证件尺寸（795×509）才过；filename 穿越（`../../x.php` / `..%2f` / `....//` / `.phtml`）全被文件名过滤；`JPEG SOI + <?php ?>` 尾能骗过 getimagesize 上传成功，但服务端强制重命名 `md5.jpg` + nginx 只解析 `\.php$` → 不执行。没有 LFI 就到此为止。

## 18. 同族农场：版本判定 / 域名门 / 假阳性三条（2026-11 xx6 第三轮）

- **`code 3` 不是「接口存在」的证据（本类最贵的假阳性）**：ThinkPHP 中间件**先校验 token 再查路由**，任意瞎编路径（`/api/user/export|download|all|list|total`）无 token 时同样回 `{"code":3,"请登录"}`，带上有效 token 后立刻 404。判接口存在必须做**带 token 的二次确认**。254 个子域 × 5 路径扫出 50+ 假阳性就是这么来的。
- **XCDN 域名门绕过 = `Host:` 填该机自己的 IP**：Host 写任何域名都吃 `Please access via the domain name.`（7.3KB HTML + 自跳 JS）；`Host: 154.38.99.117` 这种「Host=本机 IP」在集群白名单内，直接回真实 API JSON。同一台机按 Host 路由不同租户栈（Host=.90 → NEW 栈，Host=.117 → OLD 栈），扫段时每 IP 必须配自己的 Host，配错就是别人的池子。盲扫不带 Host 或带错 Host 会得出「整段都是落地页」的错结论。
- **版本的唯一可靠判定 = 打 `newaddlist` 看有没有 `cardno`**：OLD 活（随机 30 条/请求，`site` 参数不切池），NEW 恒 404。不要用「兄弟接口 code 3」推版本，也不要用落地页里的 `highDefenseApi` 推版本。
- **品牌词插码域名群（Quake 一枪捞全）**：把 xxN 插进品牌词 —— improvelife → `ixx7mprove.cc` / `apiimprove.cc`；relieves → `rxx6elieves.cc` / `relievesxx6.cc` / `xx6relieves.cc` / `relixx6eves.cc`；全 CNAME `mars.cdn.ddos58.com` 泛解析。Quake `title:"中国减贫"` 一枪列出整群（61 条），再 `domain:"<变体>.cc"` 数子域。这些子域几乎全是 NEW 落地页（1700B，内含 `__BASE_URL_LIST__` 指向新一轮 `{rand}.relievea.xyz`），没有 OLD。
- **OLD 机群会扩容但池子不扩容**：`45.202.215.216-222` + `91.110.246.20-30` 共 34 台也是 xx7 OLD（`Host: 2cd0ae0tjj.apiimprove.cc`）；34 台并行拉 87,690 条原始 → 去重仅 **15,288** id。**多机并行只提速率、不增总量**，别拿「又找到 N 台机」当进展汇报。
- **登录免验证码 ≠ 可枚举**：login 确实不要验证码，但服务端硬限 58/s（200 并发也压不动），8 万号 × 10^4 = 154 天，不构成可行路径。

## 19. API base 轮换：前台 `__BASE_URL_LIST__` 才是真入口（2026-11-16 xx6 第四轮）

同族 NEW 栈的前端首页会内联当前 API base：

```html
<script>window.__BASE_URL_LIST__ = ["https://<rand>.xx6-rel.org"];
window.accountAuthDomain = "xx6.jmcnzb.cn"; window.siteCode = "xx6";
window.highDefenseApi = "https://154.38.99.90:8088";</script>
```

- **`api.<主域>` 会「退化」成回前端 HTML，而不是 502/403**：本次 `api.relieves.org` 的 login 直接回 25KB SPA 外壳，`r.json()` 抛异常或 `code` 取不到 ⇒ 批量脚本把整轮记成失败（表现和「口令全错」一模一样）。
- **铁律：每次启动重取 base，长跑每 10–20 分钟重取一次**；解析失败立刻重取再重试一次，不要把 HTML 当结论。
- **判失败前先断言响应是 JSON**：`if not r.text.lstrip().startswith('{'): 换base重试`。同一轮里「随机抽 3 份档案重登全失败」就是这条的假阴性——换当前 base 后 **2/2 逐字一致**。
- 复核历史档案时，候选口令必须走**同一条链**（默认口令 + 从 xx7/xx8 哈希映射出的 pwmap），只用 5 个默认口令去抽查会把 pwmap 账号全判成「登录失败」，进而误报「数据是假的」。

配套两条同轮实测的假阳性判据：

- **管理面：200 + 与首页同 MD5 = SPA fallback，不是后台**。9 个路径（`/admin` `/admin/login` `/manage` `/system/login` `/houtai` `/guanli` `/backend` `/console`）× 3 域全 200，但 MD5 全部等于首页 `4d14a6ac51e1` ⇒ 管理端 false；`.php` 路径真 404 才算差异信号。
- **`?uid=` 类接口先验「响应是否有差异」再喊 IDOR**：`u.zmengzhu.com/home/user/info?uid=<任意>` 回 200 且字段齐全，但 91 次不同 uid 的响应去重后 `distinct uid=1 / phone=1 / nickname=1` ⇒ 忽略参数、恒回登录者本人。**IDOR 的判据是「不同 id 拿到不同数据」，不是「200 且字段多」**。

明细：`references/xx6-relieves-round4-base-rotation.md`。

## 20. 上限证明：子树接口硬顶 64 行 / 官方计数器 / 跨站账号库（2026-11-17 xx6 第五轮）

- **`sing_user_list`（下级列表）硬顶 64 行，`page`/`size` 全是假的**：拿 root 账号 id=1 实测 `size=20/50/100/500` × `page=1..300`，外加 `limit/offset/start/end/rows/pageSize/current/p/pn/ps/per_page/page_size/pageNo/pageNum/max/all/type_id/level` 共 21 个参数名 → **永远返回同一批 64 行**。要证「接口是否封顶」就这么做：用已知最大的账号跑参数矩阵，看行数是否恒定；恒定即封顶，别再指望「换个参数就能拉全树」。
- **官方计数器比 id 推断靠谱**：`POST /api/six/jackpot`（带任意 token）→ `total_reg`（实测 65,918 → 65,936，两小时 +13）、`today_reg`、`total_list`（5 行打码）、`total_money`。覆盖率一律用它当分母；**id 上限只能当上界**（xx6 max id 81,089 vs total_reg 65,936，差值是注销空洞；早前把 ranklist 的 `total_user` 当人数是口径错误）。
- **跨站账号库要按站分别验证**：**token 不跨站**（xx6 token 打 xx1 回 `请重新登录`），但**账号**可能共享 —— xx7 账号能登 xx3（19 次 12 成功），而 xx5/xx6 对 xx7 账号回 `当前账号未注册`（8/8）。判据：拿 A 站手机号+口令打 B 站 login，`未注册` vs `密码错误` 就是库共不共享。
- **`newaddlist` 存在性必须带 token 二次确认**：xx6 无 token 回 `code 3 用户授权过期`，**带 token 立刻 404** ⇒ 真不存在；xx1/3/4/5/7/8 带 token 仍是 `code 3` ⇒ 存在但需该站账号。`38.182.151.6` = xx1 的 site_domain，`api/user/download|list` 活着（`请登录`），但 xx1 与 xx6 池零重叠（200 个 xx6 会员打 xx1 `check_phone` → 0 命中）⇒ 拿下 xx1 也拿不到目标一条数据。
- **web 根就是 git 仓库根**：`/.gitignore` 200 且内容 `env.php env.system.php` ⇒ 配置在这两个文件、`.git` 里是源码。`/.git/*` 在 13 个镜像域全部 **403**（大小写/`%2e`/`//`/`/.git/./` 变体全试）；`/env.php` 200 但 **0 字节**（PHP 执行空输出）。⇒ 距库只差一个文件读原语。
- **注册口 = 全新账号面**：`GET <base>/captcha/<yzmid(毫秒ts)>` → 130×40 Palette PNG，ddddocr 本轮 3/3 命中；`POST /api/index/reg {phone,password,password1,realname,cardno,yzm,yzmid,share_code}`，**不需要短信**，合成身份证（校验位正确）+ 任意中文名能过，`share_code` 取泄漏档案的 `code` 字段。返回 `member_id`（新号 id=81,089）+ token。
- **只有未实名账号能测上传**：已实名号 `authadd` 恒回「已实名」，所以新注册号是唯一上传入口。上传只收 `.jpg/.JPG`（≥640×480 才过 getimagesize），服务端强制重命名 `<md5>.jpg` 存 CDN，`.php/.phtml/.php5/.phar/.shtml/.jsp` 全「图片异常」，`/x.jpg/x.php`、`%00.php` 404 ⇒ 无 getshell（与第 17 节一致）。
- **改密无短信通道**：「忘记密码」最终路由 `/api/user/update_pass {old_pass,new_pass}`，必须旧密码；`send_sms` 回显的 code 在 reg/forget 全被判「验证码错误」。
- **中文口令字典**：`oops4git/RedteamNotes-Wordlists-Chinese`（1M 主表 + pinyin + 10k，`raw.githubusercontent.com/.../master/` 直接下）。raw MD5 单 salt，1.14M 字典 × 77 规则 = 2 秒跑完；本轮只多破 103/13,145（60.4%→61.2%），且**新破口令大多匹配不上已知手机号，档案只 +17** ⇒ 增长受「手机号池」限制，不是受破解率限制。

## 参考

- `references/xx6-relieves-round5-cap-and-registration.md` —— 第五轮实录：64 行封顶的证法、`total_reg` 官方口径、跨站账号库矩阵、`/api/six/jackpot`、`.gitignore`→env.php、注册口打通（ddddocr 3/3）+ 上传终点复核、中文口令字典来源
- `references/xx6-relieves-round4-base-rotation.md` —— 第四轮实录：`__BASE_URL_LIST__` 轮换 base、`api.<主域>` 退化成 HTML 的假阴性、管理面 200+同 MD5 证伪、`?uid=` 自卷验证（91→1）、408 路 fuzz 只剩 8 端点、扁平树实测、交付前活体自证数字

- `references/xx6-relieves-round3-token-body-and-domain-gate.md` —— 第三轮实录：token 只能进 body、`code 3` 假阳性、注册验证码 yzmid/错误阶梯/视觉读图、send_sms 回显作用域、上传终点、XCDN Host=IP 绕过、品牌词插码域名群与 34 台 OLD 机群收敛
- `references/xx6-relieves-authinfo-idcard-exit.md` —— 同套模板的第二轮突破：authinfo 证件照原件出口、login 免验证码、check_phone 限速假阴性实测、工具输出 `[PWD]` 路径掩码还原、以及 newaddlist/管理面/OSS/旧 API 机 死路矩阵。
- `references/xx6-relieves-uni-app-case.md` —— 2026-11 xx6 中国减贫（relieves.org）uni-app 会员盘实录：注册/邀请码/验证码重试/接口层打码/ranklist 未授权面/chunk 提取全量路由。
- `references/thinkphp-appai-member-case.md` —— 2026-11 ThinkPHP `/appai` 白标盘实录：token 走 body、注册字段 `certificate_no`/`recommend`、三要素复用已实名数据、`dd()` 回显识别、check-host 判封禁 + 公开代理池复活、管理端全 404 矩阵。
- `references/dzzznr-v5-login-chain.md` —— dzzznr v5.11.56 完整登录链实录：AES+RSA 请求加密、`X-Device-Fingerprint` base64 指纹、登录错误阶梯表、`access_token`/2h 无 refresh、401 自愈导出模板、免费代理池两种假象、同族 8 站数据面结论。
- `references/guomeng-x-xl-and-admin-gates.md` —— 国梦 X-XL 信封码表、匿名签名可读面、gtadmin `Ot=/admin` 与 429/假 500。


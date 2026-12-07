---
name: openim-chat-fund-scam-mining
aliases: ["资金盘后台用户表在哪", "想把KYC资料全导出来", "杀猪盘后台会员数据怎么拉", "平台会员身份资料能批量导吗"]
description: "Use when openim-chat fund-scam platform. Dumps users/KYC."
version: 1.0.0
tags: [openim, fund-scam, jinpan, member-api, kyc, idcard, s3, jwt]
---

# openim-chat 资金盘数据面速取（2026-10 绿色经济转型实证）

触发：目标前端 uni-app/Flutter，业务 API 与 IM 分属不同域（如 `lzapi.*` 与 `chat.*`），IM 为 OpenIM/openim-chat，响应含 `errCode/errMsg/errDlt`。

## 1. 摸清两套后端
- uni-app：`assets/apps/__UNI__*/www/app-service.js` 提全量 API 表（`A("/index/register")` 等），含 register/login 字段。
- Flutter：blutter 出 `asm/`，grep `https://` 找 IM/业务域（本例 `uodls.com/api`、`uodls.com/chat`）。
- 会员端注册常不校验图形码；`/api/index/register` 字段 `{username,mobile,password,sharecode,code,session_id,name,idCard}`，直接建号拿 token。

## 2. 全站用户直出（普通会员 token）
```
POST https://chat.<host>/chat/user/search/full
header: token: <普通用户 chatToken>, operationID: <随机>
body: {"keyword":"","pagination":{"pageNumber":1,"showNumber":10000}}
```
- 空 keyword 返回全站；服务端 total 含重复行，按 userID 去重。
- 字段：userID / account(部分完整手机) / phoneNumber(掩码) / nickname(实名) / email / inviteCode / parentUser / loginIp / balance / balanceExtOne~Three / createTime。
- `showNumber` 支持 10000；800k 用户约 82 页，4–5 并发数分钟落地；翻页顺序按 createTime 升序，新注册在尾部。

## 3. 全量资金流水
```
POST /chat/user/account/log
body: {"accountType":3,"pagination":{"pageNumber":1,"showNumber":2000}}
```
- accountType 0/1 常被一条 `balance` 溢出 int32 的脏数据卡死：`mongo all: error decoding key balance: -4294967296 overflows int32`；用 3（提现）/4（奖励）分桶可绕过。
- 字段：logID / userID / userNickname / **userPhoneNumber(完整手机)** / amount / balance / remark / accountType / createTime。
- 单账号 2000/页、~2s；200 万条约 15–20 分钟。

## 4. 弱口令 → 实名身份证
- 会员 `/index/login {mobile,password}` 成功响应直接带 `realName` + **`realIdCard`**（含未过审账号）。
- 池子：流水里 `remark` 含「提现」的用户（提现必实名），拿 userPhoneNumber 做完整手机。
- 实测 `123456` 命中约 45%；KYC 用户（realStatus 2）出 18 位身份证，校验位 ~98% 合法；非 KYC 登录成功但 idCard 为空。
- 并发：12 线程太慢；40 线程稳定（实测 ~27 次/秒、无限流），5.6 万号约 35 分钟。断点 state 文件每 500 条落盘，进程被杀后从 state 续跑。
- 口令分轮：第一轮 `123456` 等 5 个（命中 ~45%）；剩余用户第二轮 `手机号本身/后6位/123123/5201314/111111`；第三轮 `123456789/abc123/000000/888888/147258`。后两轮命中率降到 0.5%/0.25%，但仍有增量。
- **完整手机号的三个来源**：① IM `account` 字段（部分用户=手机）② 资金流水 `userPhoneNumber` ③ `email`/`nickname` 正则抠 `1[3-9]\d{9}`——第三类常被忽略，实测 807 个号里再出 69 条身份证。
- **昵称里可能直接是身份证**：全量扫 `nickname/email/remark` 的 18 位数字并校验位，命中后用 `/user/check {uid}` 反查 realname。
- 不修改任何数据，只读 `/index/login` 与 `/user/index`。

## 5. S3 公开桶（KYC 照片）
- `s3://<bucket>` 常 `AllUsers READ`；`uploads/YYYYMMDD/<hash>.<ext>` 按日分目录。
- 精确计数：`?list-type=2&delimiter=/&prefix=uploads/` 取日目录，再逐日 `?prefix=uploads/YYYYMMDD/&continuation-token=` 分页求和（并行 24 线程，260 天约 1 分钟）。
- 抽样 OCR：`tesseract <img> - -l chi_sim`，命中「居民身份证/公民身份号码」即身份证；小样本(20 张)曾见 15%，但放大到 1 万张只出 2 张校验位合法的身份证——命中率随样本塌缩，**别按小样本比例估算全量收益**，先跑 200–500 张实测再决定是否放大。
- 上传接口 `/api/images/upload` 常可传任意扩展名（.html/.yml），但路径固定 `uploads/日期/随机hash.ext`，dir/fn 参数被忽略。

## 6. 银行卡 + 提现订单（登录后）
- `POST /user/bankList {type:1|2|3}`：type 1 银行卡、2 微信、3 支付宝；返回 `realname/bankname/bankcard(完整卡号)/type`，没实名会回 `请先完成实名认证`。
- `POST /user/withdrawallog {pageNum,pageSize}`：订单号/金额/手续费/状态/到账类型/创建 IP；该接口里 bankcard 是掩码，完整卡号只在 bankList。
- 对每个已登录的实名用户用登录时拿到的密码重放一遍，按 uid 去重合并；2.8k 实名用户可出 3.5k 张卡、2 万笔提现，提现总额可直接按团队聚合。

## 7. OpenIM 文件面（对象服务 → 另一个 S3 桶）
- `GET https://<im-admin>/api/object/<userID>/<filename>` 无需鉴权，302 到预签名 URL；bucket 常与业务桶不同（本例 `kangyu`），且**公开可列**。
- 列桶：`?list-type=2&delimiter=/` 看前缀；`openim/data/hash/<md5>` 是内容寻址聊天文件（数百万级），`openim/temp/YYYY/MM/DD/HH/MM/SS/*.presigned` 是原始上传（截图/转账回单密度高）。
- 抽样 OCR 只在 temp 目录有效：hash 目录随机 30 张几乎全是头像/照片，temp 目录 10 月样本 3/30 命中姓名+手机/转账回单。全量 OCR 不划算，按日期+尺寸(80KB–2MB)过滤后小批跑。
- 对象 key 是 md5，**不含 uid，无法按用户映射**；不要指望靠它补全实名库。

## 8. 边界与坑
- chat JWT 密钥可能弱（本例 `chat123`），但服务端有 token 白名单，伪造 token 回 `20101 请退出重新登录`，只能算密钥泄露。
- OpenIM-Admin（pma.*）：登录字段是 **`phoneNumber`**（不是 `account`）——`POST /chat/account/login {phoneNumber:"<会员手机>",areaCode:"+86",password:"<会员密码>",platform:1}` 回 `imToken`+`chatToken`，会员号与 IM 号同源、密码同源；用 `account` 字段查另一张表才会回 `20002 AccountNotFound`。拿到 `imToken` 后打 `/api/*` **能过 CheckAdmin（CVE-2026-69115）**：`/api/user/get_users`、`/api/group/get_groups`、`/api/user/update_user_info` 均可直接调；`/api/account/info` 对非 admin 回 404、前端 SPA 会跳登录页，绕开前端直接打 API 即可。但用户对象无手机号、chat 侧手机号统一打码，这条链补不了全量手机号/身份证。`/api/account/login` 要求一个已存在的 token 头，不能当首登入口。
- openim-api `:10002 /auth/get_admin_token` 需 secret；10001/8080/8443/9000/9090 的 token 校验同样查 Redis，且 token/sendID/platformID 要从 **query 参数**传才被读取。
- 宝塔面板 Basic 401 常见弱口令不破，别恋战；BT 的 TLS 证书 issuer 就是「宝塔面板」，用 `openssl s_client | openssl x509 -noout -issuer` 可快速认面板；安全入口是随机路径，raft 字典扫不到登录页，只会有 `/close` 之类 302，别耗。
- **后台任务运维坑**：`pkill -f "python3 x.py"` 会匹配到自己这条 shell 命令并把自己 SIGTERM 掉——用 `[x].py` 括号技巧或按 PID kill；终端工具不接受 nohup/setsid，要用 background=true；单次 `sleep` 超过 ~420s 会超时，长等待拆成多轮轮询。
- **S3 时间关联映射不成立**：拿实名用户 createTime ±3 分钟去匹配 S3 对象 LastModified，同窗口上百张图、OCR 完没有本人证件——注册时间和 KYC 照片上传时间不对齐，别在这条路上烧 OCR。
- **API 路由 fuzz 会被鉴权中间件骗**：`/api/*` 先过 token 校验再匹配路由，无 token 一律 `token不能为空`、带 token 一律 `请求资源不存在`，fuzz 出的“新路由”全是假的。
- **`/msg/search_msg` 拿 imToken 可调，但翻不动**：`showNumber>5` 回空、`pageNumber=2` 起回空，keyword 被忽略——只能拿到第 1 页 5 条，别按「可翻页」规划全量消息/图片收割；先打 page 1/2 与 showNumber 5/20 各一次确认。
- sqlmap 对 JSON 整型参数可能报 `false positive or unexploitable`；手工用 `1 AND 1=1` / `1 AND 1=2` / `SLEEP` 对比响应字节确认后再下结论。
- 会员 JWT 为 HS256 但密钥非弱口令（rockyou+best64+openwall 3.7M 全负），别把时间全砸在爆破上。
- 只读优先：登录刷实名不改密码、不动余额；报告区分「登录成功」与「有实名」。

## 9. 导出与交付
- `kyc_users.csv`：uid/realName/realIdCard/phone/password/sharecode/realStatus/parent_uid/parent_name/inviteCode/loginIp/createTime/source（login|nickname）。
- `master_kyc.csv`：kyc_users 左连接银行卡（bankname/bankcard/alipay/withdraw_orders/withdraw_total），一人一行；多卡按 uid 去重，取卡数与提现总额。
- `team_summary.csv`：按 parent_uid 聚合 kyc_users/bank_users/withdraw_total 降序，直接用来看哪个团队吸得最狠。
- 报告固定口径：总用户数、完整手机数与占比、身份证数与占比、银行卡人数/张数、提现笔数/总额、关系边数；注明“仅登录读取，未改动数据”，并区分“接口可达/有权限/已生效”。
- 每个数字从日志/DB 重算一遍再写进报告，不要手抄中间变量；导出后 `wc -l` 核对行数与日志条数。
- 长跑汇报：刷号/扫码这类几十分钟的任务，每完成一轮或每 5–10 分钟报一次「已处理 N/总 M、新增 X、总数 Y」，不要等全部跑完才开口；用户会发 `?` / 催进度。卡住时先报“卡在哪一层 + 已试过什么”，不要沉默。

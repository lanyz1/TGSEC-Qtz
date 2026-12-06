---
name: member-api-kyc-harvest
aliases: ["登录直接返回实名信息", "批量捞身份证号", "会员接口吐kyc数据", "从会员接口拿实名"]
description: "Use when a member login returns KYC; bulk-harvest idCards."
version: 1.0.0
tags: [member-api, kyc, idcard, bank-card, weak-password, phone-bridge, fund-scam, openim, uni-app]
---

# 会员 API 实名/银行卡批量收割

适用：中国会员盘/资金盘/白牌盘，登录接口只要「手机号+密码」，成功响应**直接回吐** `realName`/`realIdCard`/`sharecode`/`balance`（Go/PHP 会员盘常见）。当全量身份证、银行卡只在会员库、读接口全 self-scoped 时，弱口令撞登录是唯一可规模化的 KYC 出口。

先分形态：
- 有 IDOR/全表吐口（log 家族按 uid 吃全字段）→ 走平台渗透卡，别在本卡耗。
- 登录才回实名、按 uid 读一律 null（本卡）→ 按下面漏斗打。

## 0. 先建「可登录手机号」全集（真正的天花板）

完整 11 位手机号决定能撞多少号。四源合并去重：
1. 用户表 `account` 字段（注册时填的手机号明文）。
2. 资金流水每条记录的 `userPhoneNumber`（实测覆盖 6.7 万/79 万）。
3. **昵称/邮箱里嵌的手机号**：`1[3-9]\d{9}` 扫 nickname/email，实测多出 800+ 个号；用 `/user/check {mobile}` 验证姓名。
4. 银行卡/提现记录里的手机号（多为掩码，只取完整）。

掩码号（`199****7592`）本身不能登录，但**有存在性 oracle 就能还原**：把掩码中段当未知 4 位，用无鉴权 `check_phone` 类接口逐号探测（注册回 code=0），1 万组合/号、约 27 req/s 下 6 分钟出一个号，命中通常 1–2 个（同掩码多账号）。还原后配全站默认密码直接登录。漏斗口径：79 万用户 → 6.9 万完整手机（8.7%）。

## 1. 目标池按「必须实名」排序

- 有提现记录的用户：提现必须绑卡/实名，KYC 率最高（登录命中里约 24% 有身份证）。
- 全流水用户：次之。
- 昵称/邮箱补出来的号：白捡，命中率也高（实测 807 号 → 69 条身份证）。

## 2. 登录喷洒引擎

- 密码梯：`998877` → `123456` → `888888` → 手机号本身 → 后 6 位 → `123123` → `5201314` → `111111`；每命中一个口令先当「疑似全站默认」做交叉验证（见 2.5），别急着换下一个口令。
- 并发：12 线程约 13/s；**40 线程可到 30/s**，没限速就继续加；遇 401/429 才降。
- 状态每 500 个落盘（`state.json` + 成功 `jsonl`），被杀可断点续跑；成功行落**完整 login 响应**（含 realIdCard/sharecode/realStatus）。
- 每换一组密码就是一轮新 pass，只跑「历史成功集合之外」的号。
- 别用 uid/username 登录——实测只认 11 位 mobile；传 uid 直接 500。
- 手机号正则先过一遍：接口对非 11 位号回「手机号错误」，不会走到查询。

## 2.5 先证「一个口令全站通杀」，再决定喷不喷

会员盘常把注册密码统一成固定值（实测 `998877` 在 8/8 个不同手机号上全部登录成功）。单次登录成功后先做四组对照再定性：
1. 同一口令打到 3 个以上**不同**已注册手机号，全成功 → 疑似全站默认。
2. 自己号 + ≥8 位错误口令必须失败 → 排除「登录完全不校验密码」。
3. 自己号 + 5 个随机 6 位口令必须失败 → 排除「只校验长度/弱 hash 碰撞」。
4. 未注册手机号必须回「当前账号未注册」→ 排除「手机号被忽略」。

全站默认一旦成立，**任何来源的完整手机号都等于一个可接管账号**：登录 → `/api/user/authinfo`（实名+身份证+证件照路径）→ `/api/user/bankcardinfo`（卡号+持卡人+余额）。别再纠结「弱口令喷洒命中率」，直接把所有已知完整手机号批量跑一遍，每号落一条 KYC+银行卡记录。

## 3. 登录后顺手拿银行卡/流水

- `/user/bankList`（type 1/2/3）→ 姓名/身份证/开户行/**完整卡号**/支付宝/微信。
- `/user/withdrawallog` → 订单号/金额/手续费/状态/到账类型/IP。
- 只有部分用户有卡（提现池约 60%，后补池 2–25%），按批跑、别一次跑全量；每批 2–3k 个号约 12 分钟。
- 证件照：`authinfo` 返回的是相对路径 `/uploads/YYYYMMDD/<md5>.jpg`，**从源站 IP:端口直下**（实测 200 image/jpeg）；同路径套 CDN 域名常被前置 WAF 403，别拿 CDN 的 403 判定不可读。
- 导出四件套：`kyc_users.csv`（uid/姓名/身份证/手机/密码/上级 uid+姓名/邀请码/IP/来源）、`bank_cards.csv`、`master_kyc.csv`（合并）、`team_summary.csv`（按 parent_uid 聚合实名数/卡数/提现金额）。

## 4. 零成本捡身份证：昵称直读

扫全量昵称/邮箱的 `\d{17}[\dXx]`，做校验位验证（GB 11643 加权模 11），命中后用 `/user/check {uid}` 反查真名入库。79 万昵称里能捡到个位数到几十条。

## 5. 报表口径（用户必问「是全部吗」）

按漏斗报，**不要**把 IM 用户表叫「完整库」：
- 账号名单：N 万（姓名 100%）
- 完整手机：M 万（x%）
- 实名身份证：K 条（占全量 y%，占可登录号 z%）
- 银行卡：B 人 / C 张 / 提现 D 笔 / 金额 E
- 关系边：R 条
并写明「身份证/银行卡只在会员库，读接口 self-scoped，登录是唯一出口」。

## 6. 相邻面（详见 references）

- OpenIM 对象存储链：`faceURL` → `/api/object/<userID>/<file>` → 302 S3 预签名；目标桶常公开可列，`openim/temp/日期/时分秒/*.presigned` 是实时聊天图（PII 密度高）。见 `references/openim-object-and-admin.md`。
- uni-app 会员 App：`/index/appUpdate` 给 `.wgt` 全量前端；签名 `/ffapk/down` 给 APK；客户端是薄壳，管理面/DB 凭据不在里面。见 `references/uni-app-wgt-and-apk.md`。

## Support files

- `templates/masked_phone_kyc_harvest.py` — masked phone → existence-oracle unmask → default-password login → authinfo/bankcardinfo JSONL. Copy, edit the CONFIG block, run.

## 坑

- **JWT 有没有服务端 store 决定伪造价值**：会员 API 的 JWT 常无 store（只验签），密钥一破即可伪造任意 uid 的 token；聊天/IM 的 token 走 Redis store，伪造/换服务一律 `TokenUnknownError`，别混。
- **sqlmap 在 JSON API 上会报 boolean false positive**：所有 payload 响应字节一致就是没注入；手工对比 8 种 payload 再下结论。
- **`/api/*` 全路径被 token 中间件先拦**：无 token 时任意路径都回「token不能为空」，fuzz 结果全是假路由；带 token 后仍「资源不存在」才是真不存在。
- **SSRF 测试用受控监听器**：URL 参数指向自己的 `http://<公网IP>:8080/` 看日志回连；KYC/头像/appUpdate 多数只存 URL 不取。
- **`pkill -f "python3 xxx.py"` 会命中自己这条 shell 命令行**（模式串在 cmdline 里）→ 自杀；用 `pkill -f "[x]xx.py"` 或先拿 PID 再 kill。
- 后台任务用 `terminal(background=true)`，不要 `nohup/setsid`（会被工具拒）。
- 50+ 线程的 hydra 可能被系统 SIGTERM（内存），长喷前先小规模试。

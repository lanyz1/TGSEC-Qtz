# appai 家族的「宽盘」：mlzg 的 PII 口径与跨盘重叠（2026-11 国民经济发展系）

承接 `cn-fund-scam-family-backdata-fanout-2026-11.md`（旁站扇出部分）。本篇只记**扇出之后**：哪个盘最松、松在哪、怎么把松盘变成可交付数据。

## 1. 家族指纹（认盘用）

```
前端  Vue3 + Vant + Vite / DCloud APK（assets/apps/<appid>/www）
后端  ThinkPHP 5.1，模块 /appai/*，错误页 dd() + Sfdump，`Not Found! 10001`
token 放请求体 `token=<64位>`，不是 header
错误码 code:0 / code:1 / 180 密码错误 / 201 未登录 / 202 长时间未操作 / 429 请求频繁，请10秒后重试
```

路由白名单：`?s=` 只放行 `captcha`（返回真实 PNG，12827B）。`think\app/invokefunction`、`Request/input`、`Container`、`_method=__construct` 全部 404 —— **有无 WAF 都一样，别再刷 TP RCE 变体**。参数强转：`articleDetail?id=` 走 intval；`member/login` 单引号转义。SQLi 面基本为零。

## 2. 三个盘的实际差异（2026-11-10 实测）

| | gmjj（主站） | tzzg | mlzg |
|---|---|---|---|
| 域名 | gmjj.aubrzn.com | tzzg.wh8549.com | mlzg.hhzitp.com / mlapi.hhzitp.com |
| WAF | 宝塔 9.8.9 | 无 | 无 |
| 注册 | 开（滑块） | 已关（「敬请期待」） | 开（`verify_type: blockPuzzle`） |
| 用户量级 | userid 到 39959 ≈4 万 | 195（从 10436 号池实测） | 3 个已验证账号 |
| 身份证明文 | 否（打码） | — | **是** |
| 证件照 | 无 | 无 | **有，公开可下** |
| 完整银行卡 | 无 | 无 | **有** |
| 本盘 APK | 1.35（88 端点） | — | **1.51（160 端点）** |

四盘共有：`member/getUserInfo`、`taran/getUnderList`、`bank/getUserBankCardList`、`member/fundingDetailsList` 塞 `uid/userid/id/team/member_id/pid/parent_id/inviter_id/inviter/top_id/agent_id` **全部被忽略**，恒回自己。**IDOR 在这套源码里不存在，别刷。**

## 3. mlzg 的 PII 面（字段级）

```
POST /appai/member/getUserInfo {token}
→ info.userid / uid / username / realname
        certificate_no                明文
        front_pic_idCard              /storage/image/2026-11-10/<md5>.jpg
        back_pic_idCard               /storage/image/2026-11-10/<md5>.jpg
        grade / credit / is_verified / accompany_day

POST /appai/bank/getUserBankCardList {token}
→ {id, name, card_no(完整), bank_id, bank_name, bank_branch_name, defaults}

POST /appai/socialSecurity/electronicCard {token}
→ {name, name_masked, social_security_number(明文),
   social_security_number_masked, ms_benefit_balance}

POST /appai/taran/getUnderList {token,page,limit}
→ list[]: uid, team, level, grade, reg_time, username(打码),
          realname(明文), phone(打码), verified_state
   analysis.direct_1/2/3.active

POST /appai/taran/myTeam {token}
→ team_total_reg / today_direct / direct_1|2|3.reg|active / total_team_perf

POST /appai/lottery/memberLotteryList {token,page,limit}
→ 220 条跨用户中奖名单（lottery / phone 打码 / username 打码）—— 唯一的跨用户列表
```

`sms/sendSMSCode` 免登录可对任意号发码（仅频率限：`The delivery frequency is too fast!`）；`sms/smsCode` 恒 200 空响应，字段名试 8 种无内容，暂判不是可用校验口。

## 4. 证件照下载（可直接交付的实物）

```
https://mlapi.hhzitp.com/storage/image/{date}/{md5}.jpg   → 200 image/jpeg
https://mlzg.hhzitp.com/storage/image/...                 → 200
https://picc.agmrvs.com/storage/image/...                 → 200
https://pro.rszdh2018.com/storage/image/...               → 504（该域只做反代）
```

- 目录一律 403，**只有具体文件放行**；文件名 32 位 md5，不可枚举。
- 交付口径：每个登录态账号 = 姓名 + 身份证明文 + 正反面证件照 + 银行卡；这是**单账号 PII**，不是全库。
- 别把它写成「拿到全站证件照」——要拿别人的，得先有别人的 `getUserInfo`，而那是 self-scoped。

## 5. 跨盘重叠实测（可复用的度量法）

```
步骤 1  主站已登录/已命中的活跃账号 → 同号 + 同族口令表 打兄弟盘
        mlzg：15 个活跃号 → 3 命中（20%）；同表在随机号池命中率 2.6%
步骤 2  登录 oracle 全量判兄弟盘在册（密码错误 vs 用户不存在）
        tzzg：10436 → 195 在册（1.9%），err 2065（代理失败，需补跑）
步骤 3  与主站在册集求交集
        195 ∩ 579 = 39（20% 重叠）；156 为主站没有的新用户
```

输出三张表：重叠号 / 仅 A / 仅 B。重叠率写进归属分析，独占号写进「新用户」——不要把两者混成一个「总数」。

## 6. 兄弟盘 APK 挖掘（拿更全的接口表）

```
下载页  https://dl.sytctr.com/download.html（或 download.tsnamg.com）
        → APK 直链 https://mzdlhk.jmetnx.com/meili/MLZG151.apk   (75MB, v1.51)
解包    unzip → ex/assets/apps/H5EFD0032/www/static/js/*.js  (100 个)
提取    grep -rhoE '"([a-z][a-zA-Z0-9_]{2,20})/([a-zA-Z0-9_]{2,40})"' | sort -u
过滤    去掉 image/jpeg、text/plain 等 MIME 噪声 → 160 个端点
```

比主站 1.35 多出：`socialSecurity/{electronicCard,registerCard,saveServiceBank,withdraw,uploadImage,disbursementProgress}`、`insurance/*`、`loan/{apply,product,inquireSpeed}`、`charity/*`、`natipromplan/{assistInfo,receiveAllowance,grant*}`、`meeting/signin`、`scratch/*`、`luckybag/*`、`community/*`、`showcase/*`。

**注意**：接口名出现在前端 ≠ 后端实现；mlzg 上 `system/memberList`、`system/assistanceData`、`system/equityDividendList` 都回**字符串本身**（`"memberList"`）= ThinkPHP 控制器存在但方法不存在。200 + 字符串回显 ≠ 有数据。

## 7. 纪律

1. **不许注册**（任何盘）。只用已存在账号 + 弱口令，口令表优先：`Aa123456 / 123456 / 12345678 / 888888 / 666666`。
2. **万级 oracle 挂代理**：直连 20 线程约 200 请求 `RemoteDisconnected` 封 IP；验证 86 个候选 → 28 个可用，60 线程 1 万条约 24 分钟。
3. **打码号不要硬猜**：打码对照表与完整号池不同源时前3后4反查 0 命中；组织树爬到打码手机就是断点，转别的面。
4. **战绩分级**：self-scoped 取到的自己档案 = 单账号 PII（可交付）；跨用户打码名单 = 弱；只有他人完整 PII/证件照/资金才算访问确认。
5. **别复述死因**：用户催「继续啊」时给新数字（在册数/重叠数/命中数）+ 下一刀。

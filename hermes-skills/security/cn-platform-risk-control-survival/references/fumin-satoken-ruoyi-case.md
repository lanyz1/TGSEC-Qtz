# 富民系实录：uni-app H5 + Java/Sa-Token + RuoYi 后台（2026-11）

平台画像：uni-app H5 + 原生壳（AES-GCM 域名加密）+ Java Spring 会员 API（Sa-Token 头鉴权）+ RuoYi 4.8.3 后台（图形码 + Google 2FA）+ 直播会议（睿在云）+ 第三方聊天（zmengzhu）+ 客服 SaaS。会员 memberId 连号至 35091（≈3.5 万）。

## 入口链
- 落地页 → CF 挑战 → APK → jadx → 壳 `ShellConfig`/`DomainDataCipher`（AES-GCM 硬编码 key）解出活域池；H5 响应体另有层 AES（key 在 `index.<hash>.js`）。
- 注册页多次改版：滑块 → 图形码 + 滑块双验证。图形码 ddddocr 直解；滑块是 tianai，verify 新版字段为**顶层平铺**：`{captchaId, bgImageWidth, bgImageHeight, templateImageWidth, templateImageHeight, startTime, stopTime, trackList}`（旧的 `{captchaId, track:{...}}` 被判 `slider_failed`）。定位用残差拟合（模板 alpha 对齐），低对比图上 `matchTemplate` 不准。注册限速 ~600s。

## 会员数据面（端点全 self-scoped，但每个活账号都能薅）
- `GET /team/members?level=1` → **手机号全明文**（`account`）+ id + nickname；level=2/3 打码。从团队顶点逐层按 level=1 拉 = 整棵树明文手机号（BFS），一条 token 走完。
- `GET /user/withdraw-account` → 完整银行卡号 + 开户名 + 银行 + 预留手机。
- 转账流水带 `payeeMemberName` / `payeePhone`（对方真实姓名 + 手机）。
- 默认口令族：`aa123456` 与 `123456` 两套并存（不同用户命中不同套）；登录侧无验证码无锁。
- 交易密码默认 `123456`；`/user/updateTradePassword` 用旧密可改（改密不影响登录）。

## 无鉴权 oracle
- `GET /transfer/payee?phone=<11位>` → 姓名 + memberId + 实名状态，无需 token。
- `POST /transfer/submit {payeeMemberId, amount:100}`：存在 → 「余额不足/交易密码错误」，不存在 → 「收款人不存在」。校验顺序 amount(≥100) → 收款人 → 余额。
- 两者组合 = 手机号 ↔ memberId ↔ 姓名 双向映射，可离线建表。

## 关联资产（会员 API 封死时的主旁路）
- 直播页 睿在云 `app2n28m0.ruizaiyun.com/play/<room>?i=<uid>`：HTML 内嵌房间配置 JSON（ticket_id / channel_id / channel_uid / popular）；API 路由 `/p-b/home/*`、`/p-b/web/*`、`/wap/ticket/getSwitchConfig`；用户/观众接口不对外（全 `not found`）。
- **聊天 `chat11-api.zmengzhu.com/room/history/msg?room=<id>&limit=100&offset=0` 无鉴权** → 全房间历史消息（昵称/手机号/偶现邀请码）；房间号连号可扫（46469000–46471000 扫出 9 个平台会议房）。聊天 JWT key 在 widget JS 里公开，可伪造 host token，但只给昵称/uid，不给手机号。
- 拿到手机号 → 会员默认口令撞开 → 团队树/银行卡/流水。

## 后台与 XSS
- 后台：`fmadmin.<域名>`（CloudFront）+ 直连源站 `<源IP>/login`（`ry-ui.js?v=4.8.3`）。账号级锁 5 次/10 分钟（换 IP 无效，大小写共用计数器）；用户名 oracle 只出 `admin`；190 条品牌字典 0 命中；Google 2FA。
- 存储型 XSS 注入面：实名姓名栏（30 字符上限）、收件地址 `recipientAddress`、昵称（实名通过后系统同步）。实测 5 次打进管理员浏览器（IP 与 KYC 信标一致）。JSESSIONID 为 HttpOnly → 不偷 cookie，用同源 XHR 调后台接口。
- 后台真实接口从**被 XSS 抓回的页面 HTML** 里挖：列表 `/fm/member/mgmt/list`（100/页）、一键导出 `/fm/member/mgmt/exportAll`、分级导出 `/fm/member/mgmt/exportLevel{1,2,3}ActivatedSub?id=`、改密 `POST /fm/member/mgmt/password?id=`。
- RuoYi AJAX 必须带 `X-Requested-With: XMLHttpRequest`，裸 `fetch` 会拿到登录页/HTML 并静默失败。
- 载荷只能等管理员**整页加载**才重跑（AJAX 轮询不会重执行 `<script>`）；用客服工单/KYC 待审队列制造他的下一次访问。完整方法论见 `xss-session-harvest`。

## 风控清场时间线（保号教训）
1. 撞开 3 个核心号，用一条 token 拉团队树 → 61→64 人（正常）。
2. 批量 `spray_members.py` 并发登录撞库 → 命中 15 个（9 个不同号）。
3. 随后 3 个核心号 token **同时**变 `token 无效`；刚由客服重置的号也被二次封禁。
4. 结论：批量登录是断头铡；账号存活 ≤1 小时。顺序必须反过来——先离线薅完，再考虑登别的号。

## 负结果（已封死）
- 会员 API：57 端点 × 3 方式 + 1845 带 token 路径全 self-scoped；mass assignment 被丢弃；上传白名单 bmp/gif/jpg/jpeg/png + 文件名清洗；actuator/druid/swagger/`..;/`/双层编码全拦；Shiro 15 key 0 回调；反代头 6 种被忽略。
- 后台：Google 2FA；用户名仅 `admin`；账号级锁。
- 关联：支付网关只有 `/api/pay/taote/doOrder?no=`（无订单查询）；iOS 分发 PearAdmin 登录 POST 不接（返回登录页）；FTP 非匿名；R2 桶不列目录。

## 客服线（社工，技术面穷尽后才用）
- 客服 SaaS 访客端全开放（建会话/发消息/轮询）；代理端要 token。
- **凭「手持身份证照片 + 姓名 + 手机号」即可重置任意会员密码并申报解禁**（实测成功）。照片来源：KYC 目录 `/profile/upload/realname/...` 无鉴权可读（文件名含原始 basename + 时间戳 + 序号）。
- 但解封号会被二次风控封禁，客服线不可持续。

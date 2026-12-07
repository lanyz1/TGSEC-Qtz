# 案例：Vue3+Vite H5 + ThinkPHP 会员盘（2026-11 中国梦/泰宇星空系）

目标：`https://cdn.tyyxj431.com/h5`（title「中国梦」，民族资产解冻话术），后端 PHP 7.3.33 / ThinkPHP 风格，网宿 gccdn 前置。
本文件只记录**可复用的结构与判据**，不记账号密码。

## 1. 前端形态与挖法

```
/h5/                       Vue3 + Vite SPA，SPA fallback（任意 path 200 HTML）
/h5/js/index-<hash>.js     主包 ~438KB，含路由表 + import 别名
/h5/js/chunks/<名>-<hash>.js   60+ 懒加载块，chunk 名是语义化的
```

chunk 名直接告诉你它是什么，先按名筛选再全量 grep：

| chunk | 内容 |
|---|---|
| `index-764fa5c4.js` | team 页（`users_list` / `team_info` / `search_detail`）|
| `add-524c3c96.js` | 添加银行卡（字段全表）|
| `index-041a7bae.js` | withdraw 页 |
| `payment-*.js` | 支付密码设置 |
| `fileList-*.js` / `fileDetail-*.js` | 关于我们 / 法律文件（见 §5）|

**导出别名反解**：主包 `import{Af as ab, mf as ad, vf as af}` 是压缩后的短名；
`api.mine-*.js` 里才是 `ab=users_list / ad=team_info / af=search_detail`。
拿两张表做交集才能确定某个按钮打的是哪个端点——只读 chunk 会看到一堆无意义的 `w()/r()/d()`。

**登录加密离线复现**：CryptoJS AES passphrase，信封 `{ct, iv, s}`（s=salt）。
密钥硬编码在 bundle。用 `cryptography` 写一套 encrypt/decrypt 后注册/登录/改密全自动，不需要浏览器。

## 2. 两个数据出口（本类的核心）

```
POST /api/team/users_list
→ {"total":2,"list":[{"user_id":36458,"username":"13615847071","mobile":"13615847071",
   "level":2,"amount":0,"commission":0,"create_time_text":"2026-11-12"}]}

POST /api/active/my_level1_users_new
→ {"id":36456,"nickname":"13615847071","recharge_money":"0.00",
   "isshiming":0,"user_level":1,"act_sign_text":"未激活"}
```

- **两个接口的手机号都是明文**，没有打码，所以 `masked-phone-recovery` 那套在这里用不上。
- 过滤条件写死为 token uid：`keyword/status/level/page/limit/user_id` 全部被忽略（用 md5 逐字节比对证明，见 SKILL §2d）。
- 二级字段：`team/team_info` 的 `children/fanyong/rate` 是**三段 base64 包裹的 JSON**，先 b64decode。
- 结论：**全站数据的钥匙 = 一个真实有下级的 token**。自造下级只能证明链路成立，不能滚雪球
  （自己造的号是叶子，拉出来还是自己那一棵）。

## 3. 占位符上级（200,000 次白打的坑）

`userInfo.agent_phone` base64 解出 `138****9898`，**所有账号都一模一样**（含不同邀请码注册的号）。
先按 SKILL §2c 判为占位符，但仍跑了一轮：10,000 个中间 4 位 × 20 个弱口令 = **200,000 次登录，0 命中**。
教训：占位符确认后立刻停手，不要做笛卡尔积。

## 4. WAF 两个可复用点

- **按出口 IP 封**：同一路径在 `u1` 出口 403、`u2..u10` 200；被封后换 Tor 电路（socks5h 每用户名一条独立电路）立即恢复。
  `sleep 280` 不自动解封。
- **`X-Forwarded-For: 127.0.0.1` 绕过该 CDN 的 403 规则**：`/api/user/*`、`/api/team/*` 全部放行。
  两者叠加后面几乎无成本。报告里单列一条「WAF 封禁可绕过」。

## 5. 运营方溯源：法律文件页 → 香港公司 BRN

`fileList-*.js` 硬编码 5 份「寰宇銀河航空航天科技有限公司（HYYH Aerospace Technology Limited）」的文件：
英文章程 18 页（`about/en/001-018.jpg`）、中文章程 15 页、BR、CR、NNC1 9 页。
图片路径 44 个全 404（运营方只做了入口没传文件），**但公司名已经拿到**。

```
web_search "<中文公司名>" 香港 注册
→ totalcredit.hk/companies/<slug>/  免费：BRN / 注册日期 / 公司类型
→ ICRIS 付费查董事
```
实测：BRN `79137472`，注册日 `2025-11-11`（盘上线前一年，"为这盘新注册"的强指征），
`Private company limited by shares`。opencorporates 对港公司 404，别在它上面耗。

国内备案主体（`渝ICP备2025074039号 → 重庆芳霖祁科技有限公司`）配平另一半链。
企查查/爱企查/天眼查/gsxt 对无登录请求普遍是反爬拦截页（200 但 23KB 壳 / 302 / 419），
不等于公司不存在，法定代表人当没拿到，别写成「查无此公司」。

## 6. 直播只是廉价校验项

`GET /api/Video/video_list` 未授权，直接给 m3u8（`oss.zbqxym.com` 直播桶，GetObject 全开、ListBucket 403）。
固定 15 分钟流程：m3u8 → 全 ts（实测 125 片/72MB）→ `cat *.ts` 合并 → ffmpeg 抽帧 → vision 看 2-3 帧。
本案：20 分 47 秒全程单人政策宣讲，零 PPT / 零名单 / 零手机号，场景检测 `gt(scene,0.35)` 0 帧。
`live/chat|danmu|comment` 类接口 12 条全 404（纯播放器）。预期就是阴性，别当提数主线。

## 7. 实名门（本变体较硬）

`sfz_status`：0 未提交 / 1 待审 / 2 通过 / 3 驳回。
审核员身份会写回 `sfz_audit_admin_id` / `sfz_audit_admin_name`（实测 `46 / zhangshun001`，另有 `baiyifan`）。
合成身份证 3 次全部「证件不符」——姓名/证件号/图片三者比对；
`id_card_image` 传 `http://127.0.0.1:6379` 之类**不触发 SSRF**（只存字符串，不下载，beacon 零命中）。

## 8. 端口/源站面（负结果，别重复）

网宿 gccdn 全节点（`174.35.116.88` / `61.110.221.16` / `175.41.0.131`），
`138.113.36.61` 一类是 CDNNetworks(Meteverse) 新加坡节点，`x-req-id` 前缀 `PS-AMS` 自报阿姆斯特丹。
`138.113.36.0/24` nmap `-sT` 报满屏 open 是 **CDN 泛端口假象**（逐 IP banner 验：Timeout/Refused/Reset，`-sV` 全 `tcpwrapped`）。
Quake `cert:` 0 命中（证书不进 CT）、不索引 JS、中文 body 不支持、favicon 功能未开。
→ 源站 IP 不在公开测绘库，这条结论已用 6 条不同语法验证过。

---
name: member-app-client-api-mining
aliases: ["APP客户端接口挖数据", "抓app的client接口", "从APP里扒接口", "手机上那个app接口怎么挖"]
description: "Use when mining a CN member app /client API for data."
version: 1.0.0
license: MIT
author: hermes-curator
metadata:
  hermes:
    tags: [pentest, member-app, uni-app, client-api, config-oracle, global-leak, admin-gate, cn-fund-ponzi]
    related_skills: [mobile-app-pentest, chinese-fund-scam-platform-pentest, ruoyi-vue-plus-admin-fullchain, admin-credential-hunt, object-storage-takeover-mining, cdn-origin-tracing]
---

# 会员 App 客户端 API 面挖掘（`/client/**`）

## When to Use

- 目标是中文会员盘 / 资金盘 / 白标 App：uni-app 壳（`assets/apps/__UNI__*/www/app-service.js`）或 H5（`/static/js/index.*.js`）
- 会员侧 API 集中在 `/client/**`，请求体是自封装加密（`{"o":"<base64>"}` 这类），后台 `/api/**` 打不开
- 用户要「注册一个号、验证进库、拿全站用户数据」

本卡只讲**会员端 API 面**与**后台门判定**。加密/APK 细节见 `mobile-app-pentest`，后台下潜链见 `ruoyi-vue-plus-admin-fullchain`，平台家族话术见 `chinese-fund-scam-platform-pentest`。

## 流程（一步兑换下一步）

### 1. 解包 → 去混淆 → 抽 API 与密钥

- APK：`unzip -q app.apk -d apk`，业务代码在 `apk/assets/apps/__UNI__*/www/app-service.js`
- H5：`curl -s <host>/static/js/index.<hash>.js -o index.js`（hash 从 index.html 取）
- javascript-obfuscator：先找字符串表函数与旋转 key（形如 `}(a1_0x1b04,0xd2a23)`），还原字符串表再正则抽 `"/client/..."`
- APK 与 H5 常是同一份代码（对比 `manifest.json` 的 `id`），别重复挖

### 2. 加密层 → 写请求封装

- 搜 `CryptoJS.AES` / `encrypt` / 32 字节常量；常见 **AES-256-ECB + PKCS7 + Base64**，请求与响应都包在 `{"o":...}`
- 封装 `enc(dict) -> {"o": b64}` / `dec(json) -> dict`（骨架见 `templates/member-client-kit.py`）
- **ECB 是确定性的**：同一明文必得同一密文 → 两次响应密文相同即可判定「文案没变」，无需解密就能做差分

### 3. 注册 / 登录（拿合法 token 与「进库」证据）

- 邀请码注册；图码 `GET /api/captchaImage`（或等价路径）→ ddddocr 识别，`code`+`uuid` 成对回传
- 注册响应常直接回完整 customer 对象（含 `showPassword`、`inviteUserId`、雪花 `id`）→ 「账号已进库」第一证据；再用 `getCustomerInfo` + 全站最新注册流交叉验证
- 客户端登录常限「账号只能包含数字」（手机号），且存在性 oracle：存在的号回「密码错误」，不存在的号回另一文案

### 4. 端点测绘（GET 优先）

- 从 JS 抽全部 `/client/**`，按 `list|page|record|log|detail|info|select` 分组
- **GET 面通常不受线路门限制**：App 用 POST 调的读接口，先手工 GET 一遍；POST 回「暂无可用线路」不代表这组数据拿不到
- 每端点先空参调用，按返回分三态：200 有数据 / 业务校验（缺字段）/ 线路门

### 5. 配置键 oracle（最高 ROI）

- `getConfigValueByKey` / `...NoLogin` 接受**任意 key**：`base × suffix`（`_url/_key/_secret/_switch/_domain/_list` 等，千级）并发打 10 线程，保留非空值
- 常见高价值键：`pay_domain`（**常直接写成源站 IP**）、`oss_url`、`merchant_id`、`secret_key`、`kefu_url`、`download_url`、`*_switch`
- 拿到 origin IP 后直连验证（同一 SPA、任意 Host 都回），再 `ffuf -fs <SPA字节数>` 过滤，真实路径常只剩 `/api` `/static`

### 6. 全局泄漏猎取

- 「最新注册 / 我的团队 / 全站播报」常漏 WHERE：判据 = 换 `pageNum/pageSize/时间范围` 结果不变 **且** 第二个账号看到同一批别人的数据
- 命中即 `showPassword` 明文口令 + 手机号 + 注册 IP；挂 cron 每 2 分钟增量收——固定 LIMIT 的端点只能增量，别指望翻页
- 「按 id 查详情」逐个试 `uid/userId/customerId/customer_id/id/phone`；self-scoped 的会忽略参数回自己

### 7. 后台门判定（花字典之前必做）

- 对 3–5 个确定存在的用户名（createBy/updateBy 里抄）+ 1 个随机不存在用户名，各 10+ 次打登录，记录文案与耗时中位数/最小值
- **文案完全一致且耗时差 <10ms → 口令没进校验**（线路/地域/状态前置门）→ 停字典
- 客户表存明文口令 ≠ sys_user 也快哈希，计时不能自证；必须再用「存在 vs 不存在」「正常 vs 禁用」的文案差分确认登录真的校验口令
- JWT 侧：`hashcat -m 16500 jwt.txt rockyou.txt`（CPU PoCL 约 757 kH/s，rockyou 18 秒）＋平台词/规则；全负即判 secret 强，别扩字典

### 8. 平台状态监控 + 自动反打

- `payChanelList` 的 `state`（0=关）+ `recharge_switch`/`withdraw_switch`：全 0 = 停收，POST 面全断
- 挂 10 分钟 watcher：状态或文案一变 → 写 flag 并自动起爆破/业务链；另挂 2 分钟增量收割。不靠人盯

## Pitfalls

- **「暂无权限」不是密码错误**：先做第 7 步差分；uniform 文案 + uniform 计时 = 门，30 万字典也打不穿
- **客户 JWT 能过认证但权限为空**：`/api/system/user/list` 403、`configKey` 500「暂无权限」都是这个原因，不是 token 失效；别在后台 API 上继续耗
- **线路门 ≠ WAF**：同一路径 GET 200 / POST 线路错 = 平台停收；换 IP、UA、Host、XFF 全无用
- **别把「最新 10 条」当可分页**：参数不变量 = 固定 LIMIT，只有增量收割能扩量
- **路径变体绕不过前置门**：大小写/斜杠/矩阵参数/%编码/`../` 全同一门；确认后立刻转向数据面
- **管理端通常只有一条登录路由**（`/api/login`）；`adminLogin`/`manage/login` 等别名全 404
- **负面结论写成判据**：`请求失败` 可能是参数类型错（看错误里的 `java.lang.Integer`）；`暂无可用线路` = 停收；`暂无权限` = 前置门或权限缺失，三者别混

## 交付物

- `vote_users.csv` 类：全站榜单/投票用户（id + 真名 + 头像 + 计数）
- `harvest_registrants.csv` 类：增量最新注册流（手机号 + 明文口令 + 注册 IP）
- `config_hits.json`：配置键命中（支付凭据 + 源站）
- `REPORT.md`：定性 + 攻击链 + 负结果判据

## 关联

- 加密/逆向：`mobile-app-pentest` · `apk-recon` · `gambling-api-crypto-reversal`
- 后台：`ruoyi-vue-plus-admin-fullchain` · `admin-credential-hunt`
- 平台家族：`chinese-fund-scam-platform-pentest`
- 存储/源站：`object-storage-takeover-mining` · `cdn-origin-tracing`

起步骨架：`templates/member-client-kit.py`（改 BASE/KEY 即可复用）。

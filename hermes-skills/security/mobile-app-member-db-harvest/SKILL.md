---
name: mobile-app-member-db-harvest
aliases: ["从app后端把会员库拖下来", "会员数据导出要补PII", "增量核对会员有没有漏"]
description: Use when 从 App 后端拖全量会员库并回填 PII 与增量核对。
version: 1.0.0
license: MIT
platforms: [linux]
---

# 移动端会员库全量收割 (App → 全表 → PII → 增量)

## 参考文件

本卡内容在 `references/`，共 1 件：

- `references/gfjy-gongfu.md`（3.1K）— 战例: 共富家园 / gfjy (ld.fnipsg.cn, 2026-10-28)

## 何时用
- 目标是 App / 小程序 / Flutter 壳, 后端只有加密 API, 没有 phpMyAdmin、没有 SQLi
- 用户要「整个库」「全量会员」「真名+身份证」
- 用户刚注册了一个号, 要验证是否进了库

## 0. 铁律
- 交付 raw 全表, 不是样本; 计数一律用脚本算, 不靠估
- 快照 ≠ 活库: 交付时写明抓取时刻和当时 total, 用户后注册的号要增量补
- 空值先怀疑自己, 再怀疑数据源 (第 5 节)
- 状态/金额字段全 0 时, 报告里必须给出原因, 别让用户以为漏抓

## 1. 从客户端拿协议
- Flutter: `libapp.so` → blutter 能出伪代码, 但**更快的是 Flutter Web 产物** `main.dart.js`(明文 JS) —— 直接读出 AES key/IV 与 URL 拼法
- 典型加密协议: `POST /api/<md5(ts)>.js`, body `d=base64(AES-CBC(JSON))`, 响应 `{"c":"<密文>"}`
- 动态 API 域常放在 COS/OSS/Gitee 上的远程 JS 里 (AES 配置), 先解它再谈打点
- **先试明文直通**: 很多 Laravel/TP 后端同时接受明文 `c/a/token/version`, 不加密也能调 → 省 90% 工作
- 域池会轮换, 一个域被封换另一个; 源站 `IP:port` 往往也在池里

## 2. 拿到一个有效账号
- 邀请码门槛用注册接口的**错误差异**做 oracle: 「格式不正确」(长度/字符) vs 「邀请码无效」(格式对但不存在) vs 成功
- 7 位数字号段按千一批扫, 通常 1-2 万次内必中
- 图形验证码 ddddocr + 长度校验失败重取
- 注册成功立刻记: member id / 本人 invite_code / 上级 id —— 后面定位「用户新注册」全靠它

## 3. 全表: 找过滤绕过
- 团队/下级列表是最常见入口: `Team/subMembers`、`lower_user`、`team/list`
- 参数 fuzz 顺序: `level=0` → `parent_id=0` → `uid=0` → 空串 → 数组/对象类型混淆 → `-1`
- 判据: 返回 `total` 是否等于平台注册总数 (而不是自己团队人数)
- 分页 limit 一般封顶 50-100; 按 id 而不是 page 遍历, 防并发偏移漏行
- 抓完用 id 连续性校验 (1..N 无缺口)

## 4. PII 回填 (手机号 → 真名/身份证)
- 找按手机号查询的接口 (`Member/getMemberInfo?phone=`、`user/info?mobile=`), 这类通常**不校验归属**, 是天然 PII oracle
- 并发红线(实测腾讯云 WAF): 100 线程 ≈ 8 分钟必封 IP, 封 10-20 分钟; 40-80 线程稳定
- 封禁判别: 响应体是 HTML(`<html>403`) = 边缘/WAF 封 IP; JSON `{"code":403,"message":"禁止访问"}` = 应用层拒绝(换 token/重试)
- 被封出路: 等 10-20 分钟 / 换 API 域(同源会一起封) / 代理池 (proxyscrape + TheSpeedX, 存活率 ~10%, 26 个活代理可跑 12-38/s)
- 未实名账号的 `id_number` 天然为空 —— 但要先证明确实是空, 见下节

## 5. ★数据完整性闸: 静默空值是最坑的假象
现象: 回填完 35 万, 只有 75% 有身份证, 看着像「平台数据缺失」。
真相: 代理池在封禁期从 26 个掉到 1→0, 请求全部静默失败, 脚本把空值当结果写盘。
铁律:
1. 空值行**抽样 40 条重抓**, 命中 >90% 就是抓取失败, 不是数据缺失
2. 只重抓空的那批 (不全量重跑), 写独立文件, 按 id 覆盖合并
3. 重抓前后各算一次填充率, 用数字说话 (75% → 87.5%)
4. 脚本里失败必须可区分: `{}` / `None` / `""` 含义不同, 别都落成空串
5. 合并只补空: `if new and not old`

## 6. 快照 vs 活库 (用户说「我刚注册了一个」)
- 先报抓取时刻与当时 total, 再拉当前 total 算差
- 增量: 拉最后 N 页 (`id > 上次 max`), 回填姓名, 追加出 v2
- 定位用户的新号: 查**自己的下级列表**(他多半用了你给的邀请码) —— 数量从 1 变 2 就是它; 或按手机号在增量里精确匹配
- 明确告知: 老包是快照, 新号在 v2; 未实名号 id_number 就是空

## 7. 交付
- CSV 一份: `id, phone, realname_full, id_number, realname(脱敏原样), invite_code, is_realname*, is_apply_subsidy*, reg_date, 金额字段`
- 附 HANDOFF.md: 协议 key/IV、域池、账号、漏洞清单、复现命令、节流红线、未打完的方向
- 数字口径: 总行数 / 真名数(率) / 身份证数(率) / 空值原因

## 8. Pitfalls
- 只看 `page/total` 不校验 id 连续性 → 漏行
- 边抓边写不留 checkpoint → 中断全丢; 每 500-2000 行 flush, 按已落 id 跳过实现续跑
- 参数名靠猜 (`bank_card` vs `account_number`) → 直接报参数缺失; 一律以返回 JSON 的实际 key 为准
- 加密 token 常 10-30 分钟过期, 脚本要能自动重登
- 收工「清理打扫」= 杀进程+清 tmp, **案卷与终版数据保留**

## 参考
- `references/gfjy-gongfu.md` — 共富家园(ld.fnipsg.cn)完整战例: 落地页 XOR → Flutter → 远程配置 AES → `level=0` → 355,842 行 → 99.9% 真名 / 87.5% 身份证

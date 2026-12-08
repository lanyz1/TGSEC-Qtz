---
name: whitelabel-admin-api-takeover
aliases: ["管理接口被IP白名单挡了", "后台加了锁怎么绕", "CDN后面的管理接口", "管理端只让内网进"]
description: "Use when a CDN-fronted admin API is IP- or lock-gated."
version: 1.0.0
tags: [admin, cdn, waf, ip-allowlist, lockout, brute, privilege-escalation, whitelabel]
---

# 白标 Admin API 多边缘差分与提权

## 脚本清单

本卡的可执行件在 `scripts/`，直接调，不用自己拼：

- `scripts/edge_probe.py`（2780B）— python3 edge_probe.py https://api.a.com https://api.b.com ... python3 edge_probe.py --rate https://api.a.com 1
  `python3 scripts/edge_probe.py` ｜ 无参数

占位符 `<host>` / `<token>` 按现场替换；带 `-h` 的先跑一遍看全参。

## 何时用

- 管理端登录被 `您的 IP 已被禁止访问` / `账号已被锁定` / `登录失败次数过多` 挡住
- 目标同时挂多家 CDN（不同子域走不同厂商），或有一批镜像域名 + 直连 `IP:port` 兜底线路
- 白标 / 资金盘 / 会员盘的 admin API（Laravel 风格 `/api/admin/...`，`{"status_code":..}` 信封，token 形如 `<id>|<random>`）

## 铁律

1. **先抽池，再打登录。** 单域名打不动时，答案通常在池里的另一条边缘，而不是更强的字典。
2. **每条边缘单独做方法矩阵。** GET 通不代表 POST 通；POST 502 不代表全池 502。
3. **应用层 IP 封禁读的是 app 看到的客户端 IP。** CDN 前置时 app 看到 CDN 边缘 IP，客户端封禁在这条道上往往失效——用会回显 IP 的报错验证，别凭猜。
4. **超管号基本不可爆**（失败计数跨锁窗口保留，每个解锁窗口只有 1 发）；目标是员工号。
5. **拿到任意中权账号 = 全量访问确认**：先试 `POST /api/admin/admins/<超管id>/login-as`——一发直接换超管会话，不写库、不新增账号、日志只留一条 login-as；不行再用 `admins.create` 建 role 1 超管、`admins.edit` 重置超管密码或解锁。
6. **一条轴阻塞立刻换轴**：其他站点、其他边缘、旁路系统（客服/IM/对象存储）、旁站源站。汇报只报结果和变化；报完立刻在新轴下第一刀，不停在计划上。

## 步骤

### 1. 抽域名 / 边缘池

收益从高到低：

1. **热更包 / 客户端包**（uni-app `.wgt`、APK、H5 bundle）里硬编码的远程配置 URL——解包后 grep `https?://` 与 `*domain*.json` / `*api*.json`。
2. **公开对象存储里的配置文件**：桶根 403 ≠ 对象不可读，按上一步拿到的 key 直接 GET。
3. **会员端 SPA 的 API 推导**：`${location.protocol}//api.${host}` 这类拼接 → 每个前端域名都试 `api.<域名>`。
4. **客服话术**：用会员号问客服「网页版/APP 下载链接」，会给出一串官方活线路（常含直连 `IP:port`）。
5. 证书透明（crt.sh）、被动 DNS。

细节命令见 `references/domain-pool-extraction.md`。

### 2. 边缘方法矩阵（决定打哪条）

对每条边缘：GET `public-config` 判是否同一后端（比 `site_name` / `app_version`）→ 用**不存在的用户名** POST 登录（不消耗真账号）→ 分类：

| 结果 | 含义 |
|---|---|
| `200` + JSON `status_code` | 透传，可用；记 app_version 是否同后端 |
| `502` / `405` / 空 body | 该边缘不转发非 GET，换下一条 |
| `您的 IP: x.x.x.x 已被禁止访问` | 透传但被应用层封；若 x.x.x.x 不是你的出口 IP，说明这条道能绕客户端封禁 |
| `401 请先登录` / `400 账号或密码错误` | 透传且未封，**最佳通道** |

一键跑：`scripts/edge_probe.py <host...>`；测吞吐：`scripts/edge_probe.py --rate <host> 100`。

### 3. 认证面（按优先级）

1. **员工号短字典**（员工号通常不锁）：名字变体 + 中文 top1000 先跑。
2. **中权号提权**：拿到 token 后立刻验证提权链——`POST /api/admin/admins {role_id:1}` 建超管，或 `PUT /api/admin/admins/<超管id>` 重置密码 + `POST .../unlock`。
3. **超管号**：只在确认锁语义后、用单发高概率口令试；**连试等于自锁**。
4. **设置面**：持该实例超管时才可 `PUT /api/admin/settings` 改 `security.login_fail_lock_count` / `login_fail_lock_minutes` 关锁（只对本实例生效）。

锁的三类语义与实测方法见 `references/lockout-semantics.md`——**先测后用，别假设**。

### 4. 导出

CDN 边缘通常只卡非 GET → 全量导出走 GET 分页（`per_page=200&page=N`），别依赖需要 POST 的导出任务。PII 主战场是 KYC 表（实名 + 身份证号 + 影像路径）和收款账户表（卡号常全明文）；用户列表接口多半对手机号打码。

## Pitfalls

- **免费代理轮换是最后手段**：存活率 2–5%，实速 1.5–2 次/秒，且混有蜜罐代理会回 `REMOTE_ADDR = ...` 的 `$_SERVER` dump。非 JSON 一律当代理噪声；**不要把真 token / 口令送进未验证的免费代理**。
- **三种锁别混**：`IP 已被临时封禁`=IP(+账号) 维度，换出口有效；`账号已被锁定，请联系管理员解锁`=账号永久锁，换出口无效；`该账号登录失败次数过多已被锁定`=自动锁且失败计数跨窗口保留（解锁后一发即回锁）。
- **锁阈值可能就是 10**：单 IP 连打 10 发锁号，多出口各打几发不锁 → 爆中权号时按 IP 分发，单 IP ≤5 发。
- **通用字典硬肝性价比极低**：名字变体 + 中文 top10 万 + rockyou 3 万（约 14 万条/号，多号累计 50 万发）全不中，基本可判定为自定义口令。先算时间预算（吞吐 × 字典大小）再决定扩表，别把整晚烧在一条字典上。
- **bcrypt 吞吐是硬顶**：源站直连约 12–15 次/秒（60 并发），单条透传 CDN 边缘约 30–36 次/秒；两条不同 CDN 厂商的边缘并行可到 ~60 次/秒（再高源站开始排队）。同一边缘上多账号并行只会互相抢。
- **`public-config` 未鉴权是常态**，只拿它做「是否同一后端」的判据，不当漏洞。
- **KYC / 上传接口收任意 URL 字符串**：多数只做格式校验、不服务端抓取；但会在审核队列里变成浏览器侧信标 → 可拿审核人 IP/UA；若面板做服务端缩略图抓取，则直接漏源站 IP。
- **通配 DNS 让子域枚举失效**：`*.domain` 全解析到同一 CDN 时，子域爆破拿不到源站差异，别把「所有子域同 IP」当同源或否证。
- **直连 IP:port 兜底线路可能自带反代**：app 看到的是那台反代的出口段（一批 IP 轮换），被封时整条道废，换你的出口 IP 没用。
- **备份功能拿不到密码哈希**：`POST /api/admin/backups` 会真跑出百 MB 级 dump（记录 status=1、表数正确），但文件秒级被清走/转对象存储——`/storage/backups/<file>` 与 `/api/admin/backups/<id>/download` 都报「文件不存在或已被清理」。离线爆哈希的计划别挂在备份功能上。
- **Host 头探源站会被默认 vhost 骗**：已知服务器 IP + `Host: api.<目标域>` 请求时，默认 vhost 用自己的站点应答，返回的 public-config 可能是同机上另一套部署（app_version 都不同）。200 不等于认对了源站，必须校验 app_version / 站点资源指纹。
- **操作日志导出是选靶和提权验证的情报源**：`POST /api/admin/exports {type:'operation_logs'}` 的 XLSX 里有操作人排行（谁最活跃）、操作者 IP 段、`login-as` 记录——用它挑最有价值的中权号，并确认提权链真被用过。
- **平台规模只认 dashboard**：`GET /api/admin/dashboard` 的 `total_register_count` / `total_verify_count` 才是权威口径；公开 config、口头数字、行 id 都不算，别把未经验证的数字写进汇报。
- **外部渲染面（客服聊天/审核队列）的 XSS 会在数小时内被清洗**：同形 payload 早先原样入库、几小时后 200 但 content 被清成空串，说明运营改了清洗规则——别重发同形，换渲染点；HTTPS 面板只能用 https 信标，http 的 img 会被混合内容直接拦掉。

## 参考

- `references/lockout-semantics.md` — 三类锁文案判据、clone 造号实验、settings 关锁、吞吐数字
- `references/domain-pool-extraction.md` — `.wgt` 解包、公开桶配置读取、SPA API 推导、同后端判定
- `scripts/edge_probe.py` — 边缘方法矩阵 + 登录吞吐测量

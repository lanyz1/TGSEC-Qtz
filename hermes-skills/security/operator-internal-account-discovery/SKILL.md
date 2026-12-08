---
name: operator-internal-account-discovery
aliases: ["用靓号能不能登进他们内部", "IM通讯录怎么把员工全拉出来", "登录IP能不能溯源到人", "内部账号怎么一个个找出来"]
description: "Use when 反挖平台运营方：靓号登录、IM 目录、last_login_ip 溯源。"
version: 0.1.0
tags: [operator-attribution, pretty-number, im-directory, last-login-ip, mask-unmask, member-app, fund-scam]
---

# 运营方内部账号发现与溯源（会员盘 / 直播 / 白标平台通用）

## 脚本清单

本卡的可执行件在 `scripts/`，直接调，不用自己拼：

- `scripts/operator_probe.py`（6112B）— python3 operator_probe.py pretty --base https://target --out pretty_hits.jsonl python3 operator_probe.py unmas
  `python3 scripts/operator_probe.py` ｜ 参数 --base --path --field-user --field-pass --out --concurrency --default-pw --skip-self

占位符 `<host>` / `<token>` 按现场替换；带 `-h` 的先跑一遍看全参。

## 适用画像

- 手机号 + 口令登录的会员端（资金盘 / 直播 / 白标赌场），运营方人员也在用户库里。
- 主站之外有独立域名的聊天 / IM 子系统（t-io / OpenIM / LiveHub / 自研）。
- 已有低权账号或登录 oracle，想扩大数据面 + 找后台。

核心判断：**运营方自己的人就是漏洞**——他们的测试号用靓号 + 默认口令，他们的 IM 账号泄露登录 IP，他们的手机号跨产品复用。

## 四路并行（ROI 顺序）

### 1. 靓号（pretty-number）打主站登录 oracle

- 生成 ~150 个：3 位前缀 13x–19x × 8 位尾形态（`00000001..05`、`11111111`、`22222222`、`33333333`、`66666666`、`88888888`、`99999999`、`12345678`、`52013140`）。
- 两步：先「号码本身当口令」（实测 0 命中，可跳）；再用 `123456` 单次。
- 实测：147 个 → 17 个存在 → 4 个直接进。价值不在数量，在**位置**——命中的 uid 4 是 317 人大树根，一次带入 272 个新用户（占当时主表 5%）。
- 连续批号（`157xxx0001-0003`、`158xxxx0000-0005`）登录后无数据 = 测试号，别花时间。
- 锁 10 次/24h 的目标：靓号只做「存在性 + 默认口令」两步，绝不逐号爆破。

### 2. IM 目录枚举（`users/{id}`）

- 低权 token 即可 `GET users/{id}`，回 `name + 手机3+4掩码 + last_login_ip + created_at`；id 从 1 连续，遍历到连续空号为止（实测 1..5000 → 1,014 有效）。
- 按注册 IP 聚类：单 IP 占 1/3 以上 = 批量注册农场；该 VPS 常只开 22/SSH（Ubuntu OpenSSH），无面可打，定性收工。
- **运营方 admin（id 常为 1）的 `last_login_ip` = 其另一套管理后台**；裸 IP https 打开发布式 SPA，bundle 提 API 域与端点表。这是跨产品溯源最直接的一跳。
- IM 掩码 vs 主站明文手机做交叉：0 命中 = 两套用户池，停止「反解 IM 掩码补主站」的投入；但**内圈 staff 的掩码值得对主站登录 oracle 反解**（staff 跨产品用同一手机号，实测命中 1 个）。

### 3. 3+4 掩码反解

- 每掩码 10,000 组合；300 并发 aiohttp；服务端 ~400/s 限速下 38–43s/掩码。
- 三态判据（按目标实际文案校准）：`账户不正确`=不存在；`密码不正确`=命中；`请于1天后再尝试登录`=锁定——**锁定也算命中**（漏判会整批丢，实测漏 86 个）。
- 增量 JSONL 落盘，进程可断点续跑；已锁号重试不延锁（错峰自然到期）。
- 产出率取决于掩码来源：真实树 / 社群来的 ≈100%（实测 10/10 掩码全中）；凭空拼的 0。
- **同一掩码可多命中**：309 个掩码出 336 命中，27 个是双命中（两个真号共享同一 3+4 尾数）。
  解析器命中即停会白丢差额——多出的 24 个真号不在任何表里，当新用户入库后试默认口令，
  4 个 `123456` 直接进去拉档案（实测全部无下线，属同批注册独立会员）。

### 4. 池间口令交叉

- 兄弟盘导出的口令默认不通：实测 333 个跨盘口令 0/333 命中。
- 未验证口令必须标 `unverified`，禁止混进主表当确认值；全量验证成本 = 每号 1 次登录（不触发锁），但只对「同运营方 + 手机真交集」做。

## 关联后台 SPA 挖法

- `http://` 405 / `https://` 200 = 典型 SPA 前台。
- bundle：`/assets/index-<hash>.js` → 正则 `https?://[a-z0-9.-]+` 与 `["']/api/[^"']+` → API 域 + 端点清单（实测 60+：users / finance/orders / settings/admins / gifts / rooms / rank / im/groups / logs）。
- `POST /auth/login {username,password}`：常无锁定；卡点是**用户名未知**，不是口令。用户名线索优先级：IM admin 手机号 / 昵称 → 域名 whois → bundle 默认值 → 运营方姓名拼音。
- `.map` 404 = 无 sourcemap，别磨。

## 坑

- 终端展示层会把手机号 / 口令打码；读真值必须 `od -c` 或 `json.load` 读落盘文件。
- 前端出现第三方 CMS 插件痕迹（如 hsycmsAlert.js）= 抄来的插件，不代表 CMS 同源，别去查 CMS 漏洞。
- 兄弟子域（imgcdn / video / admin）全 404 时 = 源站无旁路，回主战线。
- 报告口径：靓号登录 / IM 目录 = 运营级证据；只有「他人用户数据 / 访问确认 / 资金」三档算战果升格。
- 写接口（提现 / 绑卡 / 实名）多带「操作频繁」限频，≥2 秒间隔；读接口无限制。

## 配套

- `scripts/operator_probe.py` — 靓号两步探测 + 掩码反解，aiohttp 并发，增量 JSONL，三态判据可改。
- 案例细节（2026-11 会员盘 app987 全流程与数字）：`references/app987-pretty-im-pivot.md`。

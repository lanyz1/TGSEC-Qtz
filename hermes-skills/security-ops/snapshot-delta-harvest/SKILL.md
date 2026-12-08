---
name: snapshot-delta-harvest
aliases: ["只有快照能进怎么扩大", "克隆环境里能捞到啥", "快照差集能挖出什么"]
description: "Use when a clone/snapshot is your only foothold."
version: 1.0.0
tags: [pentest, snapshot, clone, delta, member-api, admin, rate-limit]
---

# 快照 / 克隆站的增量收割

手里只有一个**时点快照**（测试站、clone、旧导出、上次交付的 CSV），而目标生产库有更新的数据、更强的权限。核心：把快照当**索引**而不是当答案——从快照里算出「哪批人/哪个号最值得打」，再去活系统上做增量。

触发：目标是同一套代码的测试站/克隆站/镜像站；手上有一份 N 个月前的用户导出；生产总量明显大于手里数据；后台密码在克隆上拿到但生产打不进；要给「缺口」多少人的明确数字。

## 两个增量分开算，不要混成一句「没拿到全量」

| 增量 | 用快照算什么 | 活系统上的入口 |
|---|---|---|
| **凭据增量** | 克隆站 `admins` 表 = 运营方花名册（username/role/login_ip/2FA 状态） | 后台登录口（clone 无限速，生产锁 + IP 白名单） |
| **用户增量** | 快照的 `上级uid`/`parent_id` 自连接 = 谁真的有下级 | 会员端团队接口（`my-team` 类，回打码手机 + `create_time`） |

先把两个数字写死：`生产当前用户数 − 快照用户数 = 缺口`，以及 `快照里能登进去的账号数`。后面所有动作都围绕这两个数收敛，不围绕「再多扫一点」。

## 1. 凭据增量：克隆站的命中不等于生产口令

### 1.1 先把克隆站的 admins 表拉成花名册

```
GET /api/admin/admins?per_page=100        # clone 超管 token
```

字段：`id / name / username / role_id / account_type / is_active / login_ip / login_at / created_at / google_2fa_enabled / locked_at`。

- 登录字段是 `username`，不是中文 `name`（`老根` 的 username 是 `laogen168`）。外部线索里撞到的运营方账号先拿到这里比对：在不在、role 几、从哪个 IP 登录。
- `google_2fa_enabled=false` 的号优先，命中即 token，不用再爆 6 位码；role 4 常已能建 role 1 超管、重置任意 admin 口令、解锁账号。
- **这里没有 password 字段**：`GET /admins/{id}` 回 405（只支持 PUT/PATCH/DELETE），`?include=password` / `?fields=*` / `?appends=password` 都不吐哈希。要哈希只能走 DB 或备份，别在 admins 接口上找。

### 1.2 克隆站的口令可能是「测试环境统一口令」

运营方接管测试站后常把全部 staff 口令重置成同一个简单值（形如「大写 + 小写 + 连续数字」）。两条推论同时成立：

1. **一个命中等于一串账号**：拿到该口令后对花名册里每个 `username` 各试一次（clone 无锁无限速，成本可忽略），一次性确认整套 staff 号——比换字典有效。
2. **它不代表生产口令**：clone 的快照哈希与「重置后的测试口令」是两码事。实测同一批 username 在 clone 上全通、在生产上全回「账号或密码错误」。clone 命中只算**定向线索 + 花名册确认**。

对生产每个号只发**一发**验证：这类后台的失败计数跨锁窗口保留，等于每窗口只有一次机会；失败就记「生产口令与 clone 不同」，不要在生产上重放整个字典。

### 1.3 被发现的代价是永久的

测试账号、导出任务、改密都会进 operation log。运营方会反查并直接登录你建的测试号（`login_ip` + UA 一眼看出脚本）。后果不是「换个密码继续」：管理 API 的 IP 白名单会把你当前出口踢掉，之前能用的入口从此回 `403 您的 IP ... 已被禁止访问`，换字典也回不来。

发现对方进过你的测试号后：把 clone 上已拿到的数据全部落盘，停掉写操作，接受「这条路已经关门」。

### 1.4 operation log 里的导出类型是能力证据

看到某 staff 触发过 `type=admin` / `type=sessions` / `type=users_password`，说明这套代码能导这些表（含哈希与活会话），是「如果有后台该拉什么」的清单；之后再 `POST /exports` 回 `422 选择的 type 无效`，是白名单被收窄，不是功能不存在。导出文件下载后即删，别写轮询抢文件的框架（`status=1 + file_size` 只说明当时生成成功）。

## 2. 用户增量：用快照选靶，用活接口分类

### 2.1 快照的 parent 列先算「谁真的有下级」

```python
parents = Counter(row['上级uid'] for row in snapshot if row['上级uid'] not in ('', '0'))
leaders = set(parents) & set(accounts_you_can_log_in)   # 就这么一行是全部优化
```

实测：5,962 个可登账号里只有 **984 个真有直属下级**，覆盖 8,563 个下级。顺序全扫 = 八倍成本花在空号上。

### 2.2 团队接口的价值在 `create_time`，不在手机号

Laravel 白标会员盘的形态：

```
GET /api/invite/my-team        # member token
→ {stats:{total_count,verified_count,...}, position:{level,name},
   members:[{name, phone, is_verified, six_active, create_time}]}
```

- `phone` 恒打码（`133****2783`）；`detail=1`/`full=1`/`all=1`/`page=2` 都不改变；`level=2` 在没有二级下线时回空。成员对象**没有 uid**，join 不回名册，只能按 `姓名 + create_time` 对。
- 真正的产出是 **`create_time`**：`datetime.utcfromtimestamp(ts)` 晚于快照截止日期 = 快照之后新增的人。这是不用后台就能圈出增量人群的唯一字段。
- 成本口径：每号 2 发（login + my-team），带 429 退避约 **12 个号/分钟**；984 个约 1.5 小时，全量 5,962 个约 8 小时。

### 2.3 跨系统同口令：IM 的命中表就是会员 API 的字典

同一批人用同一个手机号注册 IM 和会员盘，口令也同源。IM 侧扫出的 `(手机号, 口令)` 对在会员 API 上原样可用——先拿一个号验证，再批量。每个登录回自作用域档案：明文 `id_card`、`register_ip`、`login_ip`、`wallets[]` 实时余额、三级 `parent_id`。这是「旧快照缺 register_ip/wallets」时最便宜的一层富化。

会员面里两个现成的活数据列表（路径从 `api-*.js` 的反引号模板串里提）：`/addresses`（完整省市区详址，但覆盖率只有个位数百分比）和 `/credit-logs?per_page=100&page=N`（默认 10 条/页，`per_page` 不设上限）。流水的 `action_type` 拆开来就是资金盘的钱包：假补贴入账（`subsidy_claim`/`subsidy_interest`）对真实出金（`withdraw_apply` 的负数），比值才是财务结论，余额合计不是。口径与实测数字：`companion-app-credential-sweep/references/member-plane-replay-and-live-ledger.md`。

## 3. 打码手机 / 掩码标识符：先算预算再开工

- 掩码格式先数位数：`189****4237` = 3+4+4 = 10^4 候选/人。
- **先量限速**：15 发突发，数 429 比例（实测 8~12/15 回 429，约 3~7 发/窗口）。源站与 CDN 常共用同一限速桶，换入口不提速。
- 总预算 = `10^4 × 人数 ÷ 实测速率`。算出量级不可行（几千人 = 上千万发）就直接写「不可枚举」收口，去别的面，不要先跑起来再放弃。
- 现成探针：`scripts/rate_limit_probe.py`（n 发突发 → 打印 handled/429 比例与有效速率，可挂 SOCKS 代理对比源站与 CDN 是否共桶）。

## 4. 交付口径

- 缺口写成三层：`快照行数` → `活系统总量（推断）` → `本次新增（按 create_time 分类）`，每层给数字和百分比。
- 新增那批明确标注字段缺口：只有「姓名 + 打码手机 + 上级链 + 注册时间」时，不要写成「拿到 N 个用户」。
- 快照能登进去的账号 = 「可访问确认的账号数」，不是「已接管全站」；后台没拿到就写「后台卡在 X 机制」，并列出该机制下已经无效的尝试面（白名单、锁、导出、备份）。
- 用户催「拿到没有」时先给结论词（拿到/没拿到），再给数字，不要先讲过程。

## Pitfalls

- **把 clone 的行数报成全量**：clone 永远不含快照之后的增量；先算差额并标「需生产侧权限」，否则用户拿自己的号一对就穿。
- **在 clone 上改原账号口令**：会销毁「用 clone 的 hash 反推生产口令」这条路，改前先存档 `updated_at`/role/状态。
- **拿 clone 的 token 去打生产**：回 `401 请先登录` = 不认 token；回 `403 您的 IP ...` = 认了 token 但卡 IP 层。两种含义完全不同，别混成一句「token 无效」。
- **对打码手机硬扫**：见 §3，先算预算；「打码扫号按小时计且命中率极低」是常态，不是意外。
- **团队接口拿到就以为能 join**：成员对象常常没有 uid、手机打码，跨表 join 只能按姓名+时间，不要声称「补全了下级手机号」。
- **先把「自己的密码」从命中里排掉**：clone 上几个 staff 号同时命中同一个口令时，第一嫌疑是自己过去改密脚本里设过的值。`grep -rn '<候选口令>' /root/cases/<案卷>/*.py` 一秒证伪；命中自己的 `new_password` 说明拿到的是回音，不是情报。
- **不要把根路径的 WAF 当成整站被封**：源站 `IP:port` 上 `/`、`/.env`、`/.git` 回 461，而真实业务路径（`/api/admin/auth/login`）直接回业务 JSON。判定「源站被 WAF 挡死」之前先用目标真实路径打一发。
- **只扫前几十个账号就外推整体**：小样本里缺口占比可能过半，大样本会掉到 5~15%；先扫够 200 个再给外推区间。

---

## 脚本清单

本卡自带 1 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `rate_limit_probe.py` | Measure a login/API rate limit before committing to any enumeration. |

```bash
cd /root/.hermes/skills/security-ops/snapshot-delta-harvest/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```

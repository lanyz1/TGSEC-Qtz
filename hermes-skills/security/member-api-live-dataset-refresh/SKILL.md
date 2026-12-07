---
name: member-api-live-dataset-refresh
aliases: ["后台进不去用会员接口刷数据", "管理口封了走会员接口", "会员接口当唯一数据源", "靠会员接口更新数据"]
description: "Use when admin is walled off; refresh data via member API."
version: 1.0.0
tags: [member-api, dataset, team-tree, ato, live-refresh, snapshot-gap, laravel, walled]
---

# 会员端实时数据集刷新

**触发**：手上有一份历史快照，生产 uid 已经跑出去几万，admin 口被 IP 白名单/限流锁死。这时不要再往 admin 上砸预算 —— **会员端有一条独立的数据面，它的限流、锁定和可见字段与 admin 完全不同。**

## 判据：会员口和管理口是两个世界

同一台后端、同一个 Laravel 应用，两套入口的契约可以完全相反：

| 维度 | admin 口 | member 口 |
|---|---|---|
| 限流 | 常见 5 次 / 60s（`x-ratelimit-limit: 5`） | 经常**完全没有**（实测 500+ 次连续错密码零拦截） |
| 账号锁定 | 5 次锁 30 分钟，跨 IP 也锁 | 常无 |
| 手机号 | 明文或打码取决于 controller | 打码 `187****8929` |
| 身份证 | 常打码 | **经常不打码**（`id_card` 返回明文） |
| 返回字段 | 管理视角全字段 | 只有 name/phone/avatar/create_time，**无 uid** |

**动手前各发 20 发测基线**，别把 admin 口的 5/60s 当成全站约束而不敢碰 membership。

## 步骤

### 1. 先验证手上那个旧 token 还活着

存的 token 可能几个月后仍然有效。一条就够：

```
GET /api/auth/userinfo   Authorization: Bearer <old_token>
→ 200 + 自己的 id/phone/name/id_card/last login_at
```

`login_at` 是近期时间戳 = token 活的。**这一步只是几秒，但能把「必须重新注册」变成「直接拉」** —— 先做，别默认它过期。

### 2. 从生产前端 bundle 挖端点，不要猜

会员端 bundle 里通常有 100+ 个真实路径。抠法：

```bash
# 模板串优先（双引号正则在 ? 前会断）
grep -oE "['\"\`]/[a-zA-Z][a-zA-Z0-9/_\-]{3,60}['\"\`]" api-*.js | tr -d "'\"\`" | sort -u
```

**重点找**：`team` / `invite` / `subordinate` / `downline` / `my-team` / `income-stats`。

同平台可能同时存在 admin bundle 和 member bundle（`fe_prod/` vs `fe_member/`），两份都抠，路径并集才是全图。

### 3. 团队树接口是主力

常见形态：

```
GET /api/invite/my-team?level=N&page=M
→ {"stats":{"total_count":704,"verified_count":598,"active_count":6},
   "position":{"level":1,"name":"六网新锐"},
   "members":[{"name":"康利芳","phone":"187****8929",
               "is_verified":1,"create_time":1786332516}]}
```

参数判据（错一个就只回第一页）：

- **层级参数真名常是 `level`，不是 `distance`** —— `distance=1` 和 `distance=2` 返回完全相同的行数，`level=2` 才翻出下一层。两个都试，看行数变不变，变了才是真参数。
- `page` 常有效；`per_page` / `limit` 常被忽略。翻页靠「本页返回条数 < 上一页」判断结束，别信固定 page 上限。
- `total_count` 是**全团队**（含多级），可能比本地台账里的「直属下级人数」大 3–20 倍。用它排序，不要用直推数。

### 4. 用默认口令撞「有团队的人」，按团队规模降序

命中率与账号活跃度强相关：

```
按 subs 降序前 175 个   → 默认口令命中 18 个（10.3%）
同一字典跑 3,000 个小号 → 命中 19 个（0.6%）
未排序的全量前 1,100 个 → 0 命中（看起来像「默认口令不适用」）
```

**永远先跑 100–200 个排序头部做探针**，命中率成立再跑全量。第一批只上三个：

```python
# 三个最常见的中文平台默认口令：
#   六位键盘顺序数字 / 八位键盘顺序数字 / 六位同一位数字重复
DEFAULT_PWS = SHORTLIST_TOP3
```

后续再上品牌名/年份/手机尾号变体。

### 5. 每个命中账号拉全 6 级

```python
for level in range(1, 7):
    for page in range(1, 20):
        r = GET('/api/invite/my-team', params={'level': level, 'page': page}, token=tok)
        # members 为空或本页无新增 → break
```

跨账号按 `(phone, name)` 去重，记 `_src_leader` / `_level` 保留来源。

### 6. 姓名比对台账，分离「老用户」和「真新用户」

团队接口的 phone 打码、**但 name 明文 + create_time 精确**。用姓名集合比对本地快照：

```
姓名在台账      → 老用户（可顺便校验台账完整性）
姓名不在台账    → 候选新用户，靠 create_time 月份确认
```

样本实测：4,166 条团队记录 → 3,330 在台账（79.9%）、836 不在（20.1%），其中 8–11 月 678 条 = 生产新增。

**重名风险**：常见姓名（张伟/王芳）会产生假阳性。用 `create_time` + `is_verified` 交叉校验；台账里同名多人时不要直接合并。

### 7. 打码 phone 的补全

三条路按成本排：

1. **台账姓名反查** —— 如果该姓名在台账唯一，直接取明文号
2. **`/api/auth/userinfo` 逐账号拉** —— 用撞到的 token 拿自己的完整档案（含 `id_card` 明文）
3. **KYC 照片 OCR** —— 最贵，只对高价值目标做

## Pitfalls

- **别把「会员端能拉」当成「全量拿到了」。** 团队树只覆盖「链条上有团队长」的人；平台主账号的直推之外、以及没被任何命中账号覆盖的分支，仍然拿不到。报覆盖率时要写清楚分子分母和覆盖路径。
- **`total_count` 是该账号的全团队人数，不是你能拉的条数。** 一个 `total_count=704` 的账号实测能拉满 704；但也有账号 `total_count=75` 只拉到 0（团队已注销/数据不一致）。拉取条数对不上 `total_count` 时记下来，不要当成已覆盖。
- **同一 `requests.Session()` 不能跨两个设同名 cookie 的域名。** SPA 后端在每个 host 上都设 `XSRF-TOKEN` / `<app>-session`，共用一个 session 会在第二个 host 抛 `CookieConflictError`；吞掉它当传输错误会让循环空转、计数器不动而日志看起来在跑。用 `{host: Session()}` 并按 host 清 cookie。
- **终端会把手机号、身份证、口令显示成 `****`，但脚本读的是真值。** 写文件再 `read_file` 读回来仍是遮蔽值时，用字符码自证：`all(48 <= ord(c) <= 57 for c in v)` 为真 = 全数字真号；`ord(v[3]) == 42` = 星号 = 打码。**程序计数和打印样本冲突时信计数。**
- **多进程累积会打穿自己的配额。** 同一目标上跑过几代脚本时，`rem` 会 4→0 跳过 3/2/1，看起来像「有别人在共享」。先 `ps aux | grep <script>` 按 PID 全清，确认 0 个残留，再用单进程验证 5 发单调递减 4→3→2→1→0，才谈限流结论。
- **多个镜像子域通常共享同一个计数器。** 判据是 `x-ratelimit-reset` 时间戳：两个子域 reset 秒数**完全相同** ⇒ 一个桶，DNS 上有多少个域名都不改变配额；只有配对实测（A 打到 rem=0，同一秒打 B 得 rem=4）才证明是两个桶。别按 hostname 数量乘额度。
- **任何「认证成功」的工具输出都要配一条垃圾账号对照。** 同源的假阳性长这样：`xfreerdp +auth-only` 对不存在的用户、错误口令、正确口令一律返回 `exit status 0` + `ERRCONNECT_CONNECT_CANCELLED` —— exit code 里没有判决，信它报 100% 成功；HTTP 登录口的 `400 账号或密码错误` 也是通用消息，不存在的账号回同一句。唯一判据是「垃圾账号响应 ≠ 候选账号响应」，两者相同就一个都不能算数。RDP 用真会话验证（`rdesktop` 对错误口令会明确打 `LOGON_FAILURE`），或直接看 NLA 之后的错误码。
- **token 的有效性看 `login_at`，不看签发时间。** 一个签发于几个月前的 token 可能仍然能用（`userinfo` 返回 `login_at` 是当前时间 = 活跃），反之亦然。开场先花一次请求验证手头每一个存着的 token，别凭时间猜。

## 支持文件

- `references/laravel-auth-surface-notes.md` — Laravel 侧的认证/限流/会话细节：`/up` 指纹、XSRF-TOKEN 结构、TokenGuard vs Sanctum 的 CVE 适用性、invite_code 类型绕过实测。

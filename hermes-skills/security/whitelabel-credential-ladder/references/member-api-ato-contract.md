# 会员面 ATO 接口契约（Laravel 白标家族）

适用：响应信封 `{"status_code":<int>,"data":<...>,"message":"<中文>"}` 的白标会员站。判定先看 body 的 `status_code`，HTTP 常是 200。

## 登录

```
POST /api/auth/login
{"phone":"<11位手机号>","password":"<口令>"}
```

- 字段名必须是 `phone`：换 `mobile` → 422「手机号 不能为空」；塞 `username` → 429 频控。
- 200：`data.user` 带 `id / phone(打码) / name / invite_code / parent_id / parent2_id / parent3_id ...`，`data.token` 是 Bearer。
- 400「账号或密码错误」：存在与不存在同文案，无 oracle。
- 429「请求过于频繁」：IP 短期窗口，退到 ~1 发/秒可稳定。
- 403「您的 IP: x 已被禁止访问」：该域的 IP 名单，与口令无关，不要在这个域继续试。
- 「该账号登录失败次数过多已被锁定」：账号级计数，跨解锁窗口保留 —— 每窗口只有 1 发。

## 用户详情

```
GET /api/auth/userinfo        (Authorization: Bearer <member token>)
```

35 字段，原始实体：

`id / phone(打码) / name / id_card(明文) / avatar / invite_code / register_invite_code / parent_id / parent2_id / parent3_id / contribution_points / position_level / agent_id / remark / is_verified / withdraw_enabled / is_frozen / verified_at / is_fake / account_type / register_ip / login_ip / login_at / created_at / updated_at / wallets[]`

- `?uid=` `?id=` `?user_id=` 全部被忽略（回自己）⇒ 无 IDOR。
- 活数据：`register_ip` 是真实注册 IP（不是 CDN 出口），`wallets` 是实时余额。这两项在测试站快照里通常没有，是「拿快照 vs 拿实时」的区分点。

## 下级树

```
GET /api/invite/my-team[?level=&page=&per_page=]
GET /api/invite/info
GET /api/invite-tasks/list
```

- `my-team` → `data.stats{total_count,verified_count,active_count,team_recharge,total_reward,...}` + `data.position{level,name,icon}` + `data.members[]`。
- `members[]` 只有 `name / phone(打码) / avatar / is_verified / checked_today / six_active / create_time` —— **不带 uid**，手机打码 ⇒ 不能枚举缺口 uid，也不能直接并表。
- `invite/info` → `data{invite_code, is_verified, inviter{name, phone(打码), avatar}, subordinates[]}`。
- 实测命中率：60 个已控会员里只有 1 个有下级 —— 团队长占比低，别把它当扩量主路径。

## 端点挖掘

会员 API 路径不在菜单里，grep 会员 bundle：

```bash
grep -oE '"/(auth|user|invite|team)[a-zA-Z0-9/_-]*"' api-*.js | sort -u
```

实测挖出 `/auth/login` `/auth/userinfo` `/invite/info` `/invite/my-team` `/invite-tasks/list`。同一 bundle 里还要单独 grep 对象存储上的 `.json` 域名池（见主卡 §4）。

## 频控与吞吐

- 单 IP 稳定约 16 次/分钟；429 出现后退 3 秒再续。
- 5,000+ 号全量是小时级任务：先拉 200–300 条验证字段，再决定是否放量。
- 会员域与管理域共用同一个出口 IP 时计数会互相污染 —— 管理域回 403 后别把会员域也判死，分域判断。
- 会员 token 不能当管理 token 用：管理侧先回 IP 门（403），过了 IP 门才轮到 token 校验；在 IP 门未过之前，「跨守卫越权」这个假设既不能证实也不能证伪。

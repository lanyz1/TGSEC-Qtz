# 多控制台 realm 矩阵与登录/校验 oracle

平台同时挂 admin（总后台）、branch/agent（分后台/只读工作台）、member（客户端）三套会话时，先用本表把 realm 边界钉死，再决定打哪一套。

## 1. 控制台发现

| 线索 | 位置 |
|---|---|
| 静态入口 | `/admin/`、`/admin/branch/`、`/agent/`、`/manager/`、`/h5/` |
| JS 入口名 | `admin.js`（总后台）、`branch.js`（分后台）、`security.js` / `accounts.js`（后台账号与 2FA 设置） |
| 请求前缀 | `api("admin/...")`、`fetch('/api/v1/branch/...')` —— 前缀本身就是 realm 标识 |
| 会话 cookie | `<brand>_admin_session` / `<brand>_branch_session` / `<brand>_shared_session_v2` —— 名字不同即中间件不同 |

每套控制台记四件事：**登录端点、字段名、错误码两态、会话 cookie 名**。四件事齐了才叫「摸清」，只测出 401 不算。

分后台的价值：单条 `users/{id}` 常直接返回下线手机号 + 收款账户（`account` / `holderName` / `bankName`）+ 实名记录 + 提现记录 + 钱包 + 基金订单，且通常不挂 2FA、只挂一个权限位（由总后台 `PATCH admin/users/{id}/branch-access` 开通）。它是比总后台更短的一跳。

## 2. 跨 realm 复用的阴性对照（做一次就够）

把 member 会话值原样塞进另两套 cookie 名，各打一次 `/session`：

```
Cookie: <admin_cookie_name>=<member_session>   -> /api/v1/admin/auth/session
Cookie: <branch_cookie_name>=<member_session>  -> /api/v1/branch/auth/session
```

两发都是 401 且 code 是 `ADMIN_UNAUTHENTICATED` / `BRANCH_UNAUTHENTICATED` ⇒ realm 物理隔离。此后不要再花轮次试 cookie 混淆或 header 伪造：`X-Forwarded-For`、`X-Real-IP`、`X-Forwarded-Host`、`Origin`、`Authorization`、`X-Admin-Token` 各一发回的都是同一个 401。

## 3. 登录口错误码 = 能力表

| 端点返回 | 含义 | 可用性 |
|---|---|---|
| `ADMIN_LOGIN_INVALID` / `LOGIN_FAILED` | 账密错（账号不存在与密码错合并） | 账密 oracle 的下界 |
| `ADMIN_2FA_REQUIRED` | **密码对**、该账号开了 2FA | 账密 oracle 的上界；拿到它即已确认密码 |
| `BRANCH_FORBIDDEN` | **密码对**、未开通该控制台权限 | 无验证码口令 oracle |
| `BRANCH_UNAUTHENTICATED` / `ADMIN_UNAUTHENTICATED` | 无会话 | 门在，别记成不存在 |
| `ADMIN_ORIGIN_INVALID` | 从非白名单 Host/Origin 打后台 | host 锁不是鉴权；换回主边缘域再打 |
| `415 JSON_REQUIRED` | 只收 JSON | 表单编码那条路直接作废 |
| `422 VALIDATION_FAILED` + 业务字段名 | 校验层先于鉴权 | 顺带白拿字段契约 |

`ADMIN_2FA_REQUIRED` 与 `ADMIN_LOGIN_INVALID` 的分界是这类平台最有价值的一对 code：它把「任意账号」的密码验证从「必须过 2FA」里剥了出来。前端 hint 若写「未启用可留空」，说明该账号没开 2FA 时 `code:""` 直接 200。

反向确认：全族 `ADMIN_UNAUTHENTICATED` 时，拿一个**乱码路径**打同一前缀做阴性对照——回同一个 401 就说明整段挂的是一个全局中间件，路由是否存在未知，不能把「401」记成「端点存在」。

## 4. 校验顺序 oracle 的通用配方

1. 找一个**有验证码**的写接口（注册、换手机号、找回密码）。
2. 发一个格式合法但值错误的验证码，固定其他字段。
3. 逐个变「业务字段」（邀请码、手机号、身份证），看报错是否从验证码错误翻成业务错误。
4. 翻过去了 ⇒ 该业务字段的判定排在验证码之前 ⇒ 免验证码 oracle。

常见分界对：

| 接口 | 有效值一侧 | 无效值一侧 |
|---|---|---|
| 注册 | `CAPTCHA_INVALID`（邀请码已过） | `INVITE_CODE_INVALID` |
| 换手机 | `CAPTCHA_INVALID` | `PHONE_INVALID` |
| 找回密码 | `PASSWORD_RECOVERY_REQUIRES_REVIEW` / 200 | `PASSWORD_RECOVERY_NOT_MATCHED` |

**先抽样估密度再决定全量**：随机 N 发命中 M 个 ⇒ 命中率 × 码空间 = 目标规模量级。六位数字码空间 1e6，2.5% 命中 ≈ 2.5 万个有效码。没有密度数字的全量枚举是赌运气。

## 5. 限流维度判别

```
1. 用已知账号 A 连打到首次 429，记下第几发触发。
2. 立刻拿一个不存在的账号 B 打一发。
   B 也 429  => 出口 IP 维度（换出口才有用）
   B 正常    => 账号维度（冷却期内任何出口都被拒，只能等）
```

账号维度是单向时钟：窗口内每发 probe 都会把释放时间往后推，绝不能用重试循环去「探」它，也不要并发探——并发会把锁无限续期。

## 6. 死面记录格式（负结果也要留痕）

每条写「结论 + 判别依据」，不写「没打过」：

- **三值差分**：不带参数 / 目标值 / 随机垃圾值，响应逐字节相同 ⇒ 参数被丢弃，不是「无此功能」。
- **批量赋值**：发 `creditScore:5000`、`isSuperAdmin:true`、`status:approved`，回读值不变 ⇒ 字段白名单，不是「接口坏了」。
- **类型注入**：`{"$ne":null}`、数组、布尔 → `422 VALIDATION_FAILED` / `415 JSON_REQUIRED` ⇒ schema 层拒绝，现代 typed 后端一轮即可收手，不必再堆变体。
- **路径穿越**：nginx 回 400、编码后回 404 业务文案 ⇒ 边缘层归一化，换编码变体没有增量。
- **历史 IP**：老 IP 上跑的是另一套服务（版本号/404 文案都不同）⇒ 已换机，不能拿它当源站继续打。

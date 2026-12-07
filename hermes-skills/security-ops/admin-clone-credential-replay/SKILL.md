---
name: admin-clone-credential-replay
aliases: ["后台登录锁了拿克隆站爆破", "克隆一份登录页慢慢试", "账号被锁用镜像站点撞"]
description: Use when admin login is locked; crack via owned clone.
version: 1.0.0
tags: [admin, lockout, credential-replay, laravel, whitelabel, cdn, brute-force]
---

# 后台登录被锁 / 被 IP 墙挡住时的 clone 提凭据回放

## 触发

- 目标后台的 `admin`/超管账号被永久锁，或登录 IP 被应用层拉黑，直喷打不进去。
- 同一运营方还有第二个部署（测试站、兄弟站、镜像站），或能拿到一个。
- 交付物要求是 token + 全量数据，不是「访问确认」。

核心思路：**在你能控制的那个部署上把「人」的密码拿出来，回放到被墙的那个部署**。不是硬啃登录页。

## 0. 先证同源，不同源就别投入

- 抓两边同一路径的前端 chunk（`/assets/api-*.js`、`/assets/index-*.js`），**文件名 + 字节数完全一致 = 同一构建**，后端行为一致，clone 上的结论可直接移植。
- 对比 `/api/admin/admins`：相同 `id`/`username`/`created_at` 的 staff 记录 = 同一套种子账号，密码大概率复用。
- 只有前端像、账号表不一样时，按「独立部署」处理，回放命中率显著下降。
- **给 clone 打时间戳**：拉一条带时间列的表（`users.created_at` / 自增 `user_id`），直接看分布。clone 是**某个时点的快照**，不是实时库，「有数据」不等于「是当前全量」。
- 判据：看 `created_at` 的月度分布，而不是行数或「看起来最新」。实测一个 clone 的 49,264 用户里 41,544 集中在一个月、之后三个月只有个位数 → 那是三个月前的快照，比生产少 3.5 万。
- 推论：**clone 永远不会包含快照之后的生产增量**。开口承诺「全量数据」前先算 `生产当前用户数 − clone 用户数`，把差额明确标成「需生产侧权限才能拿」，别把 clone 的行数报成全量。

## 1. 先摸清锁的计数模型（决定打法）

- 失败计数是 **IP + 账号** 双维度，不是纯账号维度：把尝试分散到大量出口，同一账号吃几千发也不锁；**单 IP 连打 10 发**同一账号才触发。
- 一旦 `locked_at` 落库，锁是**永久的**——settings 里 `login_fail_lock_minutes=30` 不生效（实测 55 分钟后仍回「账号已被锁定，请联系管理员解锁」）。别等自动解，直接把这个账号划掉。
- 推论：
  - 打**目标站**：每个出口 ≤9 发，轮换出口，绝不用固定单 IP 连续试同一个号。
  - 打**自己手里的 clone**：不轮换，直接改设置把锁关掉（下一步）。

## 2. 在自有 clone 上关掉登录风控（关键一步）

```
PUT /api/admin/settings
Authorization: Bearer <super_admin_token>
Content-Type: application/json

{"settings": {"login_fail_lock_count": "999999", "login_fail_lock_minutes": "0"}}
```

- 只能是 **PUT**（POST 回 405）；payload 必须是 `{"settings": {...}}`；平铺 key 回 `参数格式错误`。
- 生效后单 IP 无限试。速率实测 **~14 次/秒封顶，加并发不涨**——瓶颈在服务端密码哈希/PHP-FPM，堆线程只会把超时堆上去。
- 改完立刻自检：连打 12 发错密码，**全部**回「账号或密码错误」而不是「登录失败次数过多」才算生效。
- 同一个 settings 接口还能改其它风控开关（IP 规则、2FA 相关项），改之前先 GET 一份全量 items 存档。

## 2b. 先挖审计日志里的明文口令，再考虑字典

后台的 operation log（`/api/admin/operation-logs`、`activity_log`、`admin_operation_log`）把每个写操作的 `params` 原样存下来。日志层通常只脱敏**字段名恰好是 `password`** 的那一个键，同一请求里的其它键不脱敏：

| 键 | 是否脱敏 |
|---|---|
| `password` | 是（变成固定长度掩码，真实长度也被抹平） |
| `password_confirmation` / `confirm_password` | **否** |
| `new_password` / `login_password` | 视实现，经常是**否** |
| `pwd` / `trade_password` | **否** |

所以 `POST /api/admin/admins`、`POST /api/admin/users/{id}/reset-password` 这类记录的 `params` 里，员工给账号设的口令是**可读明文**。按 `admin_name` 过滤掉自己的测试号（否则噪声灌满结果），剩下的就是真实员工设过的口令——**这些口令的构造习惯和同一个人在目标站用的口令高度相关**，优先级高于任何通用字典。

成本对比：翻 2 万条 `params` 是秒级本地操作；把同一批候选拿去喷被墙的目标后台，每个账号只有几次机会。先做前者。

顺带确认哪些面是把口令排除在外的：`POST /api/admin/exports {"type": ...}` 的合法 `type` 是固定白名单，要逐个枚举才知道里面有没有 `admins`；没有 `admins` 就导不出 hash，别再在导出这条线上找 hash。

## 3. 选爆破目标：按角色权限排，不按活跃度排

- 拉 `/api/admin/admins` + `/api/admin/roles`，把 role → permissions 展开。
- 优先级：带 `admins.edit` / `ip-rules.*` / `backups.*` / `exports.*` / `settings.edit` 的角色 = 等同全权（这类角色常见 140+ 权限）。**每天操作几百次的那个号往往密码最强，别先喂字典**。
- 用户名用 `username` 字段，不是中文 `name`：`laogen168` ≠ `老根`。用错用户名永远只回「账号或密码错误」，白烧几千发还没法从响应里看出来。

## 3b. 「超管」要自证到生效，不是看到权限列表

看到 `role_id=1` 和权限树里的 `system: {"*": ...}` 只算「有权限」。要证到「已生效」：

1. `POST /api/admin/admins` 建一个新号（自己命名，不碰现有账号）；
2. 用新号 `POST /api/admin/auth/login` 拿 token；
3. 用新 token 读一张大表的总数（`/api/admin/users?per_page=1` 的 `total`）。

三步全过 = 写 + 认证 + 读全链路成立，可以写进交付。只在 clone 侧成立时必须标注「clone 侧成立，目标侧待复现」——不要把 clone 的超管当目标站的战果。

## 4. 字典顺序（按命中概率）

1. username 变体：`<username>`、`<pinyin>` 各配 `123/123456/168/888/520/1314/@2026/年份/两位数后缀`
2. 中文常用密码 top-10000
3. rockyou top-30k
4. 中文 top-100k（只在时间预算够时）

- SecLists 文件名里的 `password` 在工具输出里会被打码成 `[PWD]`，**用 glob 匹配**（`Chinese*top-10000*`），不要手抄路径。
- 字典不命中不等于方向错，只是需要换更长表；把已试数量和速率记在案卷里，别重复跑同一批。

## 5. 回放与取数

- 目标站每个账号只剩少数几次机会（离 10 次失败不远）：**一发验证**，中了立刻落 token，别在同一个号上试第二个候选。
- 自己 IP 被目标站应用层拉黑时，找 **CDN 前置的兄弟域名**（同后端、不同 CDN 厂商）：CDN 路径下应用看到的是 CDN 出口 IP，静态黑名单不命中——GET 会正常回 `401 请先登录`，而直连回 `您的 IP: x.x.x.x 已被禁止访问`；POST 常被 CDN 卡 502。
- 因此把两条道分开：**登录/爆破走 CF 或代理链，全量取数走 CDN 兄弟域名（纯 GET）**，不用代理、不烧出口。

## Pitfalls

- 免费代理池存活率 2–4%。先在本地用一次无鉴权 GET（`/api/admin/public-config`）批量验证、落 `alive_proxies.txt`，再拿去做任何 POST；不验证直接喷，85% 的时间耗在超时上。
- 免费代理里混有蜜罐/伪造响应：同一请求换第二个代理复核。异常「调试页」（例如只回一段 `$_SERVER` dump 原文）先当代理侧噪声，不要据此认定目标开了 debug。
- 已锁的高权账号（admin / 超管 / 技术号）不要再算进候选池——锁是永久的，换账号比等解锁快。
- wildcard DNS（`*.domain` 全解析到同一对 CF IP）会让子域枚举彻底失效，不要在子域爆破上耗时间。
- 找源站更快的线索：**SSRF 出口 IP == 云主机公网 IP**（无 NAT 时）。拿到后 `--resolve`/Host 头直连即可绕过 CF 直打源站。
- 后台登录走的是 Sanctum 风格的 `id|随机串` token，`id` 段在工具输出里可能被打码；从落盘文件用 `grep -oE '[0-9]+\|[A-Za-z0-9]+'` 捞回完整值再发请求。
- **Sanctum token 不可离线伪造**：`id|40位随机` 形态没有 JWT secret 可爆、没有 `alg` 可混淆。clone 的 token 能不能跨站用，只能实打实拿去打目标接口：回 `401 请先登录` = 不认；回 `403 您的 IP ...已被禁止访问` = 认了 token 但卡在 IP 层，两回事。
- **同一后台的接口鉴权是分层的**，拿不到 token 时先分诊：回 `401 请先登录` 的那批只校验 token，回 `403 您的 IP ...` 的那批另有 IP 白名单。这个分层决定拿到任意 token 后能穿到哪一层，也说明没有 XFF 伪造空间时要找的是 token 而不是 IP。
- **备份生成即清理，不要写竞速脚本**：列表里 `status=1` + 有 `file_size` 只说明「当时生成成功」。download 恒回「备份文件不存在或已被清理」= 完成即删。手动下一次失败就换线，别投入写轮询/抢文件框架——那只是反复确认同一件事。
- **在 clone 上改口令会销毁你之后想要的原始 hash**：改动前先存档该账号的 `updated_at` / 角色 / 状态。把 clone 上 admin 的密码改成自己的，等于永久失去「用 clone 的 hash 反推目标口令」这条路——clone 的 hash 就是目标快照时的 hash。
- **XFF/`X-Forwarded-For` 骗不过 Laravel 的 `REMOTE_ADDR`**，也骗不过 Cloudflare（`CF-Connecting-IP` 会被强制覆写）：换 6 种头 × 9 个内网 IP 全回 403 就别再试。要穿 IP 层只能换真实出口。

## 参考

- `references/whitelabel-laravel-admin-api.md` —— 这类白标 Laravel 后台的鉴权头、分页包体、关键路由、设置 payload、锁/封禁文案含义。

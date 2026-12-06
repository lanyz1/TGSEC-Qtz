---
name: staging-clone-operator-intel
aliases: ["测试站是生产克隆吗", "staging后台能不能进", "测试环境有运营数据吗"]
description: "Use when a staging clone of the target's admin exists."
version: 1.0.0
tags: [staging, clone, admin, operation-log, export, credential-replay, whitelabel, rate-limit]
---

# 测试站 / 克隆部署当情报源（与生产口令回放的预算）

## 触发

- 生产后台口令未知或已被锁，但**同一套代码还有一个测试/预发部署**（`*test*`、`test.`、`dev.`、第二个品牌域、明显铺满 QA 数据的用户表）。
- 已经拿到 clone 的超管，想知道「还能从这套环境里榨出什么」。
- 拿 clone 上破出来的口令去打生产之前。

核心认知：**clone 是运营方自己给自己开的洞**——它带着生产的管理员名册、真实登录 IP、以及生产上不会展示的后台能力清单；但它的口令和新鲜度都不等于生产。

## 1. 判据：这是不是生产库的克隆

| 信号 | 含义 |
|---|---|
| 用户表全是 `qa*` / `probe*` / `recon*` / 一次性邮箱域 | 测试环境；**但管理员表通常是真运营方** |
| `admins` 里出现真实中文昵称（老根 / 太一 / 「技术账号不要删」） | 运营方本人在用这个环境 |
| `last_login_ip` 是 Vultr / AWS / 当地住宅 IP 而非 CDN 段 | 真实归属，是跳板线索 |
| `created_at` 覆盖平台上线初期 | 克隆时间点；此刻的管理员 hash 与生产同源 |

同名同 `created_at` 的管理员行 + 前端 chunk 文件名/字节数一致 = 同一构建、同一套种子账号。

## 2. 先量登录面限流，再决定投多少

**连发 10 次错密码**，看有没有 429 /「操作太频繁」：
- 全回「账号或密码错误」= 这个部署压根没限速 → 直接喷，**不要动 settings**（改设置是写库、会留痕，还容易顺手关掉别的开关）。
- 有 429 = 才按限流预算规划（换出口 / 改 clone 设置）。
- **2FA 不是门**：这套代码后台的 2FA 是 6 位数字码，clone 上实测多线程无限制爆破（80 并发不掉线）。口令正确后先拿 `login_token`，再把 2FA 当 10^6 的空间扫；预算里只算口令，别因为「有 2FA」提前放弃。

## 3. 名册先于字典

`GET /api/admin/admins?per_page=100` 拿 `username` / `role_id` / `account_type` / `last_login_ip` / `created_at`：
- `role_id=1` 通常是「技术账号」，跨平台的同一人（同一个 username 在两个系统都出现 = 双平台管理员）。
- `last_login_ip` 直接给出运营方的 VPS（实测 Vultr 东京 / AWS 东京 / 马来西亚住宅段）；测绘前先看响应头，CDN 边缘 IP 打上去只会得到同一条 Edge。
- 列表**不吐 hash**，别在参数上耗（见 Pitfalls）。
- **一部分员工用户名就是中文名本身**（`德华` / `芭乐` / `初一` / `八万` / `山鸡` / `阿乐` / `阿发` / `阿豪`），另一半是 `拼音+168`（`laogen168` / `taiyi168`）。别拿中文 `name` 去推拼音，直接用列表里的 `username` 逐个打；中文用户名在 JSON body 里按 UTF-8 原样发。
- **拿到任一员工 token 先试 `POST /api/admin/admins/{id}/login-as`**（operation log 里显示为「以管理员身份登录」）：这条**不需要密码**，任意 role 4/5/7 的 token 调一次就变成 admin(id=1) 的超管会话。所以「拿员工号」的目标不是员工权限本身，而是跳板——破到一个就直接升超管；做预算时把这条算成「任一员工 token = 全权」，别为超管单独排一轮字典。

## 4. operation log 是隐藏功能的目录

`GET /api/admin/operation-logs?per_page=100`，逐条读 `module` / `action` / `操作内容`。这类日志会把 **UI 上没有的导出类型、批量操作**原样记下来，例如：

```
发起导出 | 类型:users_password
发起导出 | 类型:admin
发起导出 | 类型:sessions
发起导出 | 类型:ip_rules / roles / menus / permissions
```

发现后立刻用同一个 `POST /exports {"type": ...}` 复现。**复现回 `422 选择的 type 无效` = 该类型已下架**——把「这套代码具备导出管理员表（含 hash）/ 用户密码 / 活会话的能力」写进报告，别去猜文件名硬下已被清理的文件。

## 4b. 域名池文件与源站直连：WAF 常常只盖非 API 路径

- 客户端产物里常硬编码对象存储上的域名白名单（`https://<bucket>.s3.<region>.amazonaws.com/<brand>-domain.json`、阿里云 OSS 同款）。这类文件**匿名可读**，直接回一串生产 API：多品牌域 + 裸 `IP:port`（实测 `http://<ip>:45678`）。
- 拿到裸 IP 后逐个 API 路径直连：实测 `/`、`/.env`、`/.git` 回 WAF **461 自定义页**，而 `POST /api/admin/auth/login` 被源站 nginx 直接路由进应用（回业务 JSON）。**WAF 规则常只盖静态/敏感路径、不盖 API**，直连源站打登录口能绕掉整个边缘层。
- 直连源站仍受应用层 IP 封禁（回 `您的 IP: x.x.x.x 已被禁止访问`），所以它解决的是边缘 WAF/限流，不是应用层白名单；两者分开报。
- 同一 IP 上除了真实端口（22 / 443 / 应用端口）外，nmap 报一堆高位「open」而 curl 全 `000` = 防火墙 SYN 回包伪造，不是服务，别去逐个探。

## 5. 定向字典 > 通用字典

通用 top-10k 对运营方账号命中率接近 0。**但 clone 无限速时跑完 top-10k 只要十几分钟（10~15 发/秒）——这个基线的用途是排除通用弱口令，不是找密码**，命中要靠下面这些定向词根：
- 账号名词根 + 幸运数字后缀（`168` / `1688` / `888`）
- 品牌词 / IM 名 / 代币名的大小写变体
- 一个「标准强度」口令模板（`Aa` + 8 位数字这类）跨账号复用

**同一批账号拿到一个密码，立刻横试其它账号**——运营方在测试环境习惯统一口令（实测三个账号同一个）。

## 6. clone 命中 ≠ 生产命中：回放预算

- 生产一般 **5 次/30 分/账号，每次失败重新计时**。用多个账号分摊试探（每个 1–2 发），别把单个号一次打锁。
- **变体预算 4 个为限**（原口令 + 数字增删 + 一个符号后缀）。全灭就停手换线——要 hash、要库、要换人，不在目标站做词表级爆破。
- clone 命中依然要写进案卷：证明 username 在目标站存在、证明口令构造习惯、证明技术号存在。但**不要写成「目标站已取证」**——它只是 clone 侧成立。
- 实测：clone 上 3 个运营方账号同一口令命中，生产 4 个账号 × 8 个变体全灭，还把生产 `admin` 打进了 5 次锁。
- **到这一步就收线，不要再上更大的字典**：后续对 8 个员工号累计 ~50 万发（名字变体 + 中文 1 万 + rockyou 3 万 + 中文 4 万）**全部未中** ⇒ 生产员工口令是定制值，词表路径已经终结。判据：同一批号在 clone 上立刻命中、在生产上连 8 个合理变体都不中，就不是字典不够大，而是口令构造不同。报告里把这条写成「字典路径终结」，别用「继续深挖」拖着。

## Pitfalls

- **JSON 的 `\uXXXX` 会把「绕过成功」判成假阳性**：未登录响应体是 `{"message":"\u8bf7\u5148\u767b\u5f55"}`，`'请先登录' in r.text` 永远匹配不到 → 脚本把 401 报成「绕过成立」。判定一律 `json.loads` 后读 `status_code` / `message`。
- **`/api/admin/admins` 的列表与详情都不吐 hash**：`?include=password` / `?fields=*` / `?appends=password` / `?with=password` 全无效，`PUT /api/admin/admins/{id}` 空体回显也不带 `password`。穷尽这些后再谈从库拿。
- **备份下载和导出下载是两套路由**：备份常由队列 worker 写到自己的盘，API 服务器 `Storage::disk()` 找不到 → 记录里 `status=1`、`file_size`、`file_path` 都在，下载恒回「文件不存在或已被清理」，重建也一样。同一后台的 `/exports/{id}/download` 反而正常。别在备份上写轮询/竞速脚本。
- **clone 的 `users` 表可能是纯 QA 数据**，把行数当平台规模报出去会错一个数量级；真正的资产是管理员名册 + operation log。
- **在 clone 上改 admin 口令会销毁原始 hash**：clone 的 hash 就是目标快照时的 hash，改掉就永久失去「拿 clone 的 hash 回推目标口令」这条路。改之前先存档 `updated_at` / 角色 / 状态。
- 同一个后端挂多个前端域名时，**限流计数器不随域名重置**，换镜像不等于换配额。

## 关联

- 出口轮换与按 IP 封禁预算：`references/socks-auth-circuit-isolation.md`（一个 SOCKS 端口，用户名即电路）。
- 域名轮换表：同代码多品牌站常暴露 `GET /api/entry/domains`（无需鉴权）直接回 `domain` / `backups[]` / `entry`，一次拿全镜像列表。
- 会员前端 bundle 里常有 `product` / `test` / `localhost` 三支 baseURL 分支，`product` 那支就是真 API 域——比在页面上猜接口快。
- Telegram Mini App 的 `tma-sim.js` 会明写「伪造 initData 无法通过后端 HMAC 校验」，看到这句就直接放弃伪造，省一轮。

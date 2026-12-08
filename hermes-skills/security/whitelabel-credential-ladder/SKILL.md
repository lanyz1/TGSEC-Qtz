---
name: whitelabel-credential-ladder
aliases: ["后台只让白名单IP进", "IP限制怎么绕登录", "管理口进不去换身份", "一步步提权进后台"]
description: "Use when a CN white-label admin gate is IP-allowlisted."
version: 1.0.0
license: MIT
author: hermes-curator
metadata:
  hermes:
    tags: [pentest, white-label, laravel, admin-gate, credential-reuse, member-api]
---

# 白标平台凭据阶梯（admin 门锁死后的替代路径）

适用于响应信封 `{"status_code":<int>,"data":<...>,"message":"<中文>"}` 的 CN 白标站（会员 H5 + 管理 SPA + 多个镜像域）。当管理 API 被 IP 白名单或强口令挡住时，按本卡的顺序换面，而不是继续加字典。

## 参考文件

本卡内容在 `references/`，共 1 件：

- `references/member-api-ato-contract.md`（3.2K）— 会员面 ATO 接口契约（Laravel 白标家族）

## 0. 先判门：四条文案对应四种门

HTTP 多数时候是 200，真正的状态在 **body 的 `status_code`** 里，中文被转义成 `\uXXXX`。判定前先 `json.loads`，别拿字符串 grep（`\u8bf7\u5148\u767b\u5f55` 会让「请先登录」的检查静默失效，把 401 误判成 200 绕过）。

| body 文案 | 含义 | 处置 |
|---|---|---|
| `账号或密码错误` | 口令错，不区分号存在与否 | 无 oracle，别在用户名枚举上耗 |
| `您的 IP: x 已被禁止访问` | 该域的 IP 名单（白名单或拉黑） | 与口令无关；换出口或换部署，别改 payload |
| `该账号登录失败次数过多已被锁定` | 账号级计数，跨解锁窗口保留 | 每窗口只有 1 发，别把额度烧在同一假设上 |
| `请求过于频繁` | 速率窗口 | 退到 ~1 发/秒 |

**判白名单是全局还是只挂登录口**：拿会员 token 分别打 `/api/admin/auth/me`、`/api/admin/users`。回 403 IP 文案而不是 401 未登录 ⇒ IP 过滤在 token 校验**之前**且是全局 filter，换 token 形态毫无意义，唯一变量是出口 IP。

## 1. 员工票 = 超管票（login-as）

这套代码有 `POST /api/admin/admins/{id}/login-as`「以管理员身份登录」—— 任一员工 token 可直接换 `admin(id=1)` 超管会话，不需要超管密码。

⇒ 「拿任意一个后台 token」的目标降级为「拿任意一个员工/代理 token」，资源不要全压在超管口令上。role 4（管理）常可建 role 1、重置超管密码、解锁账号；role 5/7 带 `verify_logs.view` + `user_addresses.view`，同样等于全量 KYC 的入口。

## 2. 测试站/克隆站：员工名册 + 口令神谕

同一套代码的白标常有 `*test*` / `*-staging` 部署，admin 库是生产库的克隆，**没有生产那套 IP 白名单和限速**（实测 20 线程十分钟打一万条无 429）。

1. 克隆站超管读 `/api/admin/admins` → **员工名册**：`id/name/username/role_id/login_ip/login_at`（不带哈希）。名册直接给出谁是超管、财务、代理，以及每个号最后登录的 IP/时间。
2. 用「姓名拼音 + 168 类后缀 + 品牌词 + 常见弱口令」的小字典打克隆站登录口，命中率远高于生产。
3. **克隆站命中 ≠ 生产命中**：命中的是测试环境统一口令。拿一两个对在生产只试一发，回「账号或密码错误」即证明生产口令已轮换 —— 停手，不要拿同一口令铺全名册（烧白名单配额和锁定窗口）。
4. 克隆站操作日志是**功能清单**：`grep 类型:` 看运营自己用过的导出类型。实测能挖出 `users_password` / `admin` / `sessions` / `login_logs` / `ip_rules` 这些默认白名单里没有的导出项。即使当前 API 回 422「选择的 type 无效」、导出记录已删，日志已证明这套代码有「导出管理员表（含哈希）」和「导出用户密码」的能力 —— 换一个部署很可能还开着。

## 3. 同源辅助系统是会员口令源

管理口锁死时，同一份用户库的会员 API 往往完全开放（无 IP 白名单、30+ 次/秒）。会员面拿不到全量，但拿得到「任意已知手机号+口令」的全部字段。

- IM / 客服 / 签到 / 小程序常与主站共用用户表和**同一口令**。辅助系统只要有一个三态登录口（`该手机号未注册` / `用户名或密码错误` / `IP封禁`），扫出的手机号+口令就是主站会员 API 的凭据 —— 实测 IM 侧 `123456` 命中的号，主站 `/api/auth/login` 直接 200。
- 先拿一组已知对验一发，再决定要不要扫全量。
- 接口契约、字段表与频控见 `references/member-api-ato-contract.md`。

## 4. 裸源站与被 WAF 挡下的入口

- **裸源站的 WAF 常只覆盖静态/根路径**：`http://<源站IP>:<port>/`、`/.env`、`/.git` 回 461/403 + 一大块自定义错误页，不代表 API 也挡 —— 同一源站的 `/api/admin/auth/login` 直接回 JSON `{"status_code":400,...}`。要写「整站 WAF」之前，至少打一条已知 POST 业务路径。
- **客户端 bundle 里 grep 对象存储上的 `.json` 配置**：`grep -oE 'https?://[^"]+\.json' bundle.js` 常吐出 `https://<bucket>.s3.<region>.amazonaws.com/<name>-domain.json` 与阿里云 OSS 同名对象。ListBucket 403 不影响单对象公开读；这类域名池 JSON 是完整 API 列表，**常把裸源站 IP + 端口一起写出来**，是拿源站入口最快的一发。

## 5. 汇报纪律

- **写清是哪个部署**：克隆站命中、测试站超管、会员 ATO 都不是「生产后台打穿」，混写会被当成假战果。
- 汇报时给：本轮新拿到什么（带文件/行数）、本轮新排掉什么（带判据）、下一刀是什么。
- 不写「只剩这一条路」，也不把「缺一把 key」当收尾句 —— 同段必须带本轮新排掉的面和正在并行的动作。

## Pitfalls

- **HTTP 200 ≠ 成功**：信封站的成功判据是 body 的 `status_code`，不是 HTTP 码。会员登录 `status_code=200` 且 `data.token` 存在才算命中。
- **中文关键词检查先还义**：`\uXXXX` 未解码时，「请先登录 / 已被锁定 / 过于频繁」全部匹配不到，会把三种门当成同一种。
- **下级树接口不能用来扩量**：`/api/invite/my-team` 的 members 不带 uid、手机号打码，`create_time` 只能看新旧 —— 想靠它枚举缺口 uid 不可行。
- **会员详情是 self-scoped**：`userinfo?uid=` / `?id=` / `?user_id=` 全被忽略（回自己）⇒ 无 IDOR，全量只能靠更多账号，不是换 id。
- **管理域回 403 不代表会员域也死**：两个域共用一个出口 IP 时计数会互相污染，别用管理域的拒绝去判会员域的结论。

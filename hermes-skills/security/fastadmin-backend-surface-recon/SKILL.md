---
name: fastadmin-backend-surface-recon
aliases: ["fa后台接口怎么摸", "tp5后台路由全列一下", "后台功能点扫不出来", "后台有哪些菜单接口"]
description: "Use when hitting a FastAdmin/TP5 admin backend."
version: 1.0.0
tags: [fastadmin, thinkphp, admin-panel, recon, debug-page, google-auth, account-lock, xff]
---

# FastAdmin / ThinkPHP 后台攻面测绘

适用：FastAdmin v1.x + ThinkPHP 5.0.x 站点，`/master.php` 登录门，目标数据在自定义会员表里。
目标不是“试密码”，而是先把后台控制器、表结构、调试面、锁与 GA 机制全部摸清，再决定唯一的几次密码机会怎么花。

## 0. 先定位“真数据”在哪

- 默认 `user/user`（`fa_user`）往往不是会员表。会员常在自定义控制器/表，例如 `yl/member` → `fa_yl_member`。
- 后台前端 JS 是公开的：`/assets/js/backend/<dir>/<ctrl>.js`。逐个读 `index_url`、`columns`、`escape`、自定义 `url:'...'` 动作。
- 用目录名做小字典枚举（`yl/*`、`member/*`、`api/*`），200 的就是存在的控制器；这就是“标准 FastAdmin 控制器清单之外”的漏网面。
- 拿到任意一条 INSERT 报错就能读到真实表名和全部字段（见 §2）。

## 1. 登录门的三层

1. nginx/real_ip ACL：`X-Forwarded-For: <白名单IP>` 常可绕（`set_real_ip_from` 信任 XFF）。
2. 应用层 host/allow-domain：按 `SERVER_NAME` 判定，换 vhost/端口比换 Host 头有效（Host 常被 nginx 固定重写）。
3. 登录控制器：`username / password / code / captcha / __token__`。

## 2. 兄弟部署与调试页（最高性价比）

- 全端口扫。同一台机器不同端口/目录可能是**不同部署**（如 `/www/wwwroot/adminphp/` 与生产目录），`app_debug` 往往只在测试站打开。
- 调试页直接吐：错误文件源码片段、完整 env（DB 主机/库/用户/密码、Redis 密码）、最近 SQL。一页顶半天黑盒。
- 想看某表完整 INSERT：给一个 varchar 字段塞超长值（如 30k 字符）触发 `SQLSTATE[22001] Data too long`，调试页会打印整条 INSERT（表名+字段+值）。
- 测试库常是生产库的副本（比对 `authinfo` 等接口返回的同一条记录即可确认）；**测试库密码是生产后台密码的高价值候选**，因为同一批人用同一套凭据习惯。

## 3. 锁与 GA 的真实机制（决定尝试预算）

- 锁：`fa_admin.loginfailure >= 5 && time()-updatetime < 86400`，按账号。锁过期后**只有一次**密码机会，错一次立刻再锁 24h。不要按“5 次机会”规划。
- GA：密钥按管理员存在 `fa_admin.google`；当前用户名没有则回落到 `id=2` 的 google；`username === 'root'` 精确豁免（`Root`/`ROOT` 不豁免）。
- 执行顺序：GA 校验 → 表单验证（密码长度）→ `Auth::login`（锁判定 → 密码校验）。
- 所以 GA 六位码可当**纯 oracle** 爆：`username=admin&password=x&code=NNNNNN`，返回“谷歌口令错误”= 码错，返回“密码长度不符合要求”= 码对。这一步不消耗密码次数、不受锁影响；实测 250+ rps 稳定。
- 命中后 30 秒窗口内可连续试多个用户名+密码（每个账号每天最多 5 次），这是唯一能在锁外打到“未锁定管理员”的口子。
- `index/code` 之类“生成 secret”的接口每次返回**新的随机值**，不是当前生效密钥，别当泄露。

## 4. 不要相信未验证的 XSS 假设

- TP5 `Request::ip()` 会校验 IP：畸形 XFF 不会写进 `login_ip`。用 8k 字符 XFF 仍能正常登录，就说明该列不可控——基于 `loginip` 的零点击存储 XSS 不成立。
- 验证方法：触发一次 DB 报错，看调试页里的 UPDATE/INSERT 是否带上了你的 payload；带不上就别铺载荷。
- 同理，`escape:false` 只说明渲染不转义，不等于字段可控；先证明写入，再谈利用。

## 5. 前台与 cookie

- FastAdmin 前台登录字段是 `account`（不是 `username`），且要 `__token__`：先 POST 一次拿 `data.token`，再用它提交。用错字段只会回“账户不能为空”。
- 改 `uid` cookie 不会切用户：session/token 才是权威。页面大小不变就是没 IDOR，别反复试。

## 6. 汇报纪律

- 用户要的是**目标站的核心数据**（会员表），不是旁路数据（IM、第三方 SaaS）。旁路数据只能当过程证据，不能当交付。
- 不要把“已排定时任务 / 等锁到期”当结果汇报。要么给产物（文件/CSV/条数），要么给正在跑的实时计数（尝试数、rps、命中状态）。
- 多个射击窗口并行挂着，同时继续找非爆破入口；一个门锁住不等于今天没活干。

## 支持文件

- `references/fastadmin-probes.md` — 具体 curl/python 探针：后台 JS 枚举、登录 token 链、GA oracle 爆破、调试页 SQL 触发、前台 IDOR 自检。
- `scripts/ga_oracle_brute.py` — 参数化 GA 六位码 oracle 爆破 + 命中后多用户名/密码试探。

---

## 脚本清单

本卡自带 1 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `ga_oracle_brute.py` | FastAdmin GA 六位码 oracle 爆破 + 命中后多用户名/密码试探。 |

```bash
cd /root/.hermes/skills/security/fastadmin-backend-surface-recon/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```

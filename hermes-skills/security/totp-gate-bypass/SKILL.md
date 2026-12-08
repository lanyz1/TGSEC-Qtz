---
name: totp-gate-bypass
aliases: ["动态码能绕过去吗", "2FA把后台锁死了", "验证码接口能不能爆破", "跳过谷歌验证进后台", "totp2fa"]
description: Use when a TOTP/2FA gate blocks an admin login.
version: 1.0.0
tags: [security, auth, totp, 2fa, fastadmin, thinkphp]
---

# TOTP / Google Authenticator 门绕过（totp-gate-bypass）

**一句话**：先判「2FA 检查在流程的哪一层、是否全局、有没有免 2FA 账号」；只有确认
检查在 captcha 之前且失败不计数时，6 位窗口爆破才成立。**2FA 通过不等于登录**——
后面还有密码。

## 何时用

- 后台登录要求 6 位「谷歌口令 / 动态验证码 / 2FA」，没有密钥、没有设备
- 已知或怀疑存在开发后门账号（免 2FA）
- 想判断 2FA 是全局校验还是按账号校验

不适用：短信/邮箱验证码（走 `captcha-*`、`temp-email-verification-codes`）、
纯图形验证码（走 `captcha-ocr`）。

## 判据先行（四问，未答完不动手）

1. **校验顺序**：2FA 在 captcha / 密码 / 用户名查询的哪一步之前？
2. **是否全局**：不存在的用户名是否也返回同一句 2FA 错误？
3. **有没有免 2FA 账号**：哪个用户名会让错误文案跳过 2FA？
4. **失败计不计数**：先发 1 次，确认返回是「错误」还是「锁定/1 天后再试」。

## 步骤

### 1. 定位校验顺序

按错误文案分层，不要只看状态码：

```text
「谷歌口令错误 / 2FA code invalid」  -> 2FA 层
「验证码不能为空 / captcha required」 -> captcha 层
「密码长度不符合要求 3,30」          -> 密码校验器（在 captcha 之前）
「用户名不正确 / 用户不存在」        -> 用户名查询
「密码不正确」                        -> 密码比对
```

- **TP5/ThinkPHP**：给 `username`/`password`/`code` 传数组（`username[]=x`）触发
  `Request::typeCast` 异常；debug 页的 Call Stack 会打印控制器文件名与行号
  （例如 `Index.php line 79 / 80 / 100`），据此还原登录流程。
- 同一份 debug 页的环境变量区常带 DB/Redis 明文口令，顺手收。

### 2. 枚举免 2FA 账号（不消耗密码次数）

对每个候选用户名发 **无 captcha + 随机 code** 的登录请求：

```text
返回「2FA 错误」                    -> 该账号启用 2FA（或不存在）
返回「验证码不能为空」              -> 2FA 被跳过，账号存在且免 2FA
返回「密码长度不符合要求 3,30」      -> 2FA 被跳过（密码太短先被拦）
```

这是**安全枚举**：请求停在 captcha/密码长度层，不会增加 `loginfailure`。
FastAdmin 常见硬编码 `if ($username !== 'root') { check GA }`，精确匹配、大小写敏感
（`Root`/`ROOT` 会回到 2FA 错误）。

### 3. 判全局还是单账号

- 不存在的用户名也返回同一句 2FA 错误 → 检查在用户名查询**之前**，**全局**；
  一个有效码对任何用户名都有效。
- 只有某些用户名弹 2FA、其他直接进 captcha → 按账号校验，先找免 2FA 号。

### 4. 6 位 TOTP 窗口爆破（三个前提全满足才做）

| 前提 | 验证方法 |
|------|----------|
| 2FA 在 captcha 之前 | 无 captcha 请求能返回密码长度/2FA 错误 |
| 失败不计数/不锁 | 连发 1000 次仍返回 2FA 错误，无「1 天后再试」 |
| CSRF token 可复用 | 同一 session 连发多次，不全返回令牌错误 |

**Nest/会员根号变体：不要开 1e6 滑动窗口爆。** LoginDto 常只收 `phone`+`password`（`captchaCode` 可能存在但不校验）。`totpEnabled` 时 **`password` 字段就是 6 位动态码**——空串/5位/7位/任意6位同一句「动态密码不正确…谷歌验证器」，无格式差分、无前缀 oracle；静态口令在 TOTP 账号上根本不被检查。往 body 塞 `googleCode`/`totp`/`otp`/`code`/… 会被 ValidationPipe 白名单静默剔除、零报错——别当成「字段名猜错再试」。触 429 立刻 kill。

**先用 `userIm/info`（或等价 profile）读 `totpEnabled` 再决定打法：**
- `totpEnabled=true` → 只记门与 phone，不把静态弱口喷写进 cracked 主表；
- 登录回「动态密码不正确…谷歌验证器」而不是「密码错误」→ 静态口令阶段已过/被跳过，继续换弱口无意义；
- 改偷 `totpSecret`、真写入关开关（读回验证）、同运营客服/管理面、或托管面板；**禁止**对 Nest 动态码代密账号开百万窗口。

实现要点（仅当上表三前提成立且不是 Nest 动态码代密场景）：

- **每线程独立 session**：PHP 会话按 session 文件加锁，共享一个 `PHPSESSID` 会把并发
  串行化。每线程 GET 一次登录页取 `__token__`，之后复用。
- 先跑 100 线程 × 10 次测速与封禁；实测 200–420 req/s 是常见上限，服务端会随负载
  从 420 降到 150 左右，这是**降速不是封禁**——单独 GET 登录页确认 200 即可继续。
- 6 位空间 1e6；200 req/s 期望约 80 分钟命中，150 req/s 约 110 分钟；实际可能
  十几分钟就中（随机）。
- **命中检测**：正确码会跳过 2FA，落到下一层校验。FastAdmin 的顺序是
  `2FA → 密码长度 → captcha → 用户名 → 密码`，所以**发送 1 位密码 + 正确码**会返回
  **「密码长度不符合要求 3,30」**——无需 captcha 就能判定命中。

### 5. 命中后的窗口（约 30–90 秒）

1. **枚举用户名**：有效码 + 长度合法密码（如 `123456`）+ 解出的 captcha。
   - 「用户名不正确」→ 该用户名不存在
   - 「密码不正确 / 密码错误」→ **用户名有效**
2. **跑密码字典**：只对有效用户名，按「站点专属 → DB/Redis 口令 → 中文 top 2000」
   排序；20 线程、每线程独立 session，窗口内通常能试 1500–3000 个。
3. 登录成功（`code:1`）才建会话；**2FA 命中不等于接管**，密码仍是必需项。

### 6. 仍失败时的退路

- 拿到有效用户名后，估算锁定策略再决定是否在线继续（见下节）。
- 转去拿 `fa_admin` 密码哈希/备份/`.env`/LFI，离线跑字典。
- 转 `admin-credential-hunt` 的其它分支（未授权管理 API、JWT、reset token）。

## 锁定数学（FastAdmin 实测）

- 锁存在 `fa_admin.loginfailure` + `logintime`，**检查在密码比对之前**：锁定期间
  即使密码正确也会被拒。
- 解锁后第一次密码错误会刷新 `logintime`，而 `loginfailure` 仍 >= 阈值 → **立刻
  再锁 24 小时**。所以是**一天一次密码尝试**，不是一天五次。
- 换 IP / 换 `X-Forwarded-For` 无效：锁是**账号级**，不是 IP 级。
- 因此：先在别处拿到哈希离线跑，再把唯一一次机会留给最可能的密码。

## Pitfalls

- **昵称不是用户名**：`authinfo`/操作日志里的 `adminname`（如「来财来财」）是昵称，
  登录用户名另有一列，通常是 `admin`；必须用「用户名不正确 vs 密码不正确」枚举确认。
- **别在锁定期连撞**：锁定检查在密码前，重试只会刷新 `logintime`，把解锁时间推后。
- **别把命中码当接管**：码只过 2FA；没有密码/会话仍然进不去。
- **验证码顺序因框架而异**：有的框架先 captcha 再 2FA，此时无 captcha 探测不成立；
  先用错误文案确认顺序再投入爆破。
- **token 失效要重建 session**：连续请求中出现令牌/会话错误时，重新 GET 登录页换
  `__token__`，不要把这类响应当成 2FA 命中。
- **服务端降速不是封禁**：先单独 GET 登录页看 200/长度，再决定是否继续。

## 支持文件

| 文件 | 内容 |
|------|------|
| `scripts/totp_brute.py` | 可配置的 TOTP 窗口爆破：每线程 session、命中检测、用户名枚举、密码阶段、自动导出 |
| `references/fastadmin-ga-login.md` | FastAdmin/TP5 登录流程行号、错误文案顺序、`fa_admin` 锁定字段与免 2FA 后门细节 |

---

## 脚本清单

本卡自带 1 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `totp_brute.py` | TOTP/GA gate brute force with hit detection, username enumeration and password phase. |

```bash
cd /root/.hermes/skills/security/totp-gate-bypass/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```

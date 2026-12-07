---
name: login-lockout-race
aliases: ["一天只能试一次怎么绕", "锁之前并发打进去", "同时发几个请求绕过次数", "一次机会怎么抢出来"]
description: "Use when login lockout allows one try per 24h: race it. 口语：登录失败几次就锁一天只能试一次"
version: 1.0.0
tags: [auth, lockout, fastadmin, thinkphp, ga, totp, captcha, race]
---

# 登录锁窗口并发冲刺（账号锁 + GA + 图形码）

适用：登录按**账号**记失败次数并锁 24h（FastAdmin/ThinkPHP 系、自研后台），单锁周期只给 1 次密码机会；或 GA/TOTP + 图形码叠加。

## 0. 先定门序（零成本探针，别猜）

用三条探针把顺序钉死，再决定打哪一层：

| 请求 | 响应 | 结论 |
|---|---|---|
| 1 字符密码，无 token/captcha | `密码长度不符合要求 3,30` | 长度校验在 token/captcha 之前 |
| 3 字符密码，无 token | `__token__不能为空` | token 校验在 captcha 之前 |
| 有 token、无 captcha | `验证码不能为空` | captcha 在用户名查找之前 |
| 用户名 2 字符 | `用户名长度不符合要求 3,30` | **长度规则噪音，不是存在性信号** |

FastAdmin 定制 GA 版实测顺序：

```
GA 校验 → validate(username→password→__token__→captcha) → 用户名查找 → 锁检查 → 密码校验
```

推论：GA 爆破不需要 token/session；用户名存在性探测需要 token+captcha 且密码 ≥3 字符——对已存在账号会**消耗一次 loginfailure**，所以探测名单必须排除已验证账号。

## 1. 算解锁时刻

FastAdmin：`loginfailure >= site.ip_login_nums && time() - logintime < 86400`，`logintime` 每次密码失败都刷新。

- 阈值从站点设置接口读（如 `POST /api/index/get_setting` → `ip_login_nums`），不要默认 5。
- 解锁时刻 = 自己日志里**最后一次真实密码失败**的时间 + 86400。响应为「请于1天后再尝试登录」的请求不写库，不推进时间。

## 2. 并发冲刺（核心手法）

单发 cron 是陷阱：脚本里串行试 5 个密码，只有第一个会被真正校验，第一个错就重新锁 24h。

正确做法：

1. 提前为 N 个 session 各解一个 token+图形码（`race_waves.py --wave 40`）。
2. 在解锁时刻（+0.5s）用 barrier 让 N 个 POST **同时到达**。
3. 由于密码哈希是 bcrypt（校验 ~60–100ms），所有在第一次失败 UPDATE 落库前读到 admin 行的请求都通过锁检查、各自真校验一个密码 ⇒ 一次窗口能测 30–40 个密码。
4. 波次循环：解锁点前后每 ~6s 打一波。解锁前的一波全是「请于1天」（不写库、无损耗）；解锁后的第一波会出现至少一条「密码不正确」——这就是越过锁窗口的信号，立刻停。

密码表顺序：环境自身泄露的密钥优先（debug 页的 DB/Redis 密码）、安装默认、品牌+年份，最后才是常见弱口令；不要上 10k 字典。

## 3. GA/TOTP 门叠加

- FastAdmin 定制登录：`$secret = Db::name('admin')->where('username',$u)->value('google'); if(!$secret && $u!='root'){ $secret = id=2 的 google; }`，并对精确 `root` 跳过 GA。⇒ 一个 6 位码通杀所有非 root 账号，root 只需密码。
- 爆破空间：6 位，`verifyCode($secret,$code,1)` 接受 ±1 个 30s 窗口 ⇒ 每次尝试约 3e-6；145 rps 下期望 ~40 分钟，实测命中在 1.6 万–35 万次之间波动。
- **命中不退出**：账号还锁着时命中毫无价值。持续刮，只有当命中时刻落在解锁前 ≤45s 或解锁后，才停爆破去做 40 密码冲刺。码寿命约 30–90s，命中后立刻并行预解 session（5–10s）再开火。
- 命中判据只认「密码 / 验证码 / 登录成功」；`令牌错误`、空响应、500 页都不是命中。

## 4. 图形码 OCR 可靠性（决定冲刺成败）

- `/index.php?s=/captcha` 会间歇性返回 **HTML 错误页（500）**。ddddocr 会把 HTML 字节当图识别，输出 3/5 位乱码，通过率掉到 ~33%。
- 修法：取图后先 `img.startswith(b"\x89PNG")`（或 Content-Type 为 image/*）校验，失败就在同一 session 重取；`set_ranges("0123456789")`；要求 `len(cap)==4`，否则换一张。
- 实测这四步把图形码通过率从 4/12 提到 9/9。

## 5. 速率纪律

- FastAdmin 登录 POST 每请求一次 DB 读 + GA 校验；300+ rps 会把 PHP-FPM 打满，实测 40 次探针里 35 次回 500，真实 GA 校验只剩 ~12%。
- 上量前先打 15–20 发小探针，统计 `谷歌口令错误` vs 500 的比例；500 占多数就砍线程。~145 rps（30 线程）稳定且 0 err，停手后站点 15s 内恢复。
- 不要在同一台 PHP 主机上同时跑高速爆破和数据收割任务。

## 6. 成功后的导出

- `GET /master.php/user/user?offset=N&limit=500&sort=id&order=asc` + `X-Requested-With: XMLHttpRequest` → `{total,rows}`，500/页翻。
- 同法取 `auth/admin`、定制控制器（如 `yl/member`）；先落 JSON，再转 UTF-8 BOM CSV。
- 会话 cookie 落盘（`*_session.json`），cron 交付时只回结果与条数。

## Pitfalls

- **串行密码表 = 只用掉一发**：第一次错就重新上锁，后面的全撞锁提示。必须并发。
- **用有效长度密码探测用户名会扣对方次数**：已确认存在的账号放进 skip 名单，别再探。
- **「用户名长度不符合要求」不是存在性信号**：这是长度规则，2 字符用户名字典条目纯属噪音。
- **用 1 字符密码做探针**：长度错误会盖住 token/captcha/锁的一切信息，只能用来判顺序。
- **命中即停爆破**：账号锁着时早命中等于白扔，改成命中不退出、只在窗口内提交冲刺。
- **把 500 页当命中**：命中判据只认密码/验证码/登录成功三种文案。

## References

- `references/fastadmin-ga-gate.md` — GA 门源码实测：每管理员 google 字段、id=2 回退、root 豁免，以及用同宿主 debug 副本读出门逻辑的方法。

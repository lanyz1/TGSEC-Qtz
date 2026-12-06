---
name: ga-gated-admin-login
aliases: ["登录要动态码怎么办", "totp六位数怎么搞", "管理员后台卡在两步验证"]
description: "Use when an admin login requires a GA/TOTP code."
version: 1.0.0
tags: [ga, totp, 2fa, admin-panel, fastadmin, lockout, auth-surface]
---

# GA/TOTP 门后台登录

适用：后台/管理端登录要求 6 位 Google Authenticator（谷歌口令/动态码），常与图形验证码、账号密码串联；FastAdmin、自研 PHP、Java 管理端都常见。

**先判顺序，再决定打哪一层。** 顺序错一步，后面所有爆破都打在错误的目标上。

## 0. 指纹与入口

- 入口常见 `/master.php`、`/admin.php`、`/sh.php`、`/manage.php`；登录页字段 `username password code captcha __token__`。
- 图形验证码常在同域 `/index.php?s=/captcha`（4 位，ddddocr 可解）。
- `code` 是 GA，`captcha` 是图形码，两者不要混。
- 记录：登录页字节数、`__token__` 是否每次刷新、`wait`/锁定提示文案、`Set-Cookie` 名。

## 1. 用「无验证码探针」判顺序 + 枚举豁免账号

对每个候选用户名发一次：

```
POST <login>
username=X&password=wrong&code=000000
# 不带 captcha
```

| 响应 | 含义 | 动作 |
|---|---|---|
| 谷歌口令错误 / GA code error | GA 在验证码之前，且错误统一（用户不存在也回这句） | 该用户名无法用此探针枚举；先找豁免账号 |
| 验证码不能为空 / captcha required | **X 存在且被豁免 GA** | 记录为免 GA 账号；此探针不触密码计数，可安全枚举 |
| 密码不正确 / 密码错误 | 已过 GA，密码错 | 该账号无 GA 或码被跳过 |

- **豁免常是精确匹配**：小写 `root` 跳过、`Root`/`ROOT` 回 GA 错 → `=== 'root'`，不要再用大小写变体。
- 用一批候选用户名（admin/root/system/test/kefu/service/客服/运营/品牌名/老板/财务…）跑这个探针；命中「验证码不能为空」的就是免 GA 账号，**不消耗密码计数**。
- 不要用「错密码」探针做枚举——会吃 `loginfailure`，把账号锁死。

## 2. 锁的数学（决定能不能爆）

FastAdmin 系：`fa_admin.loginfailure` + `logintime`；条件为 `loginfailure >= N && time()-logintime < 86400`。

- 锁到期后，**第一次错密码就刷新 `logintime` 并重新锁 24h** → 实际是**每 24h 只有一次密码尝试**。
- 因此：串行连喷没有意义。要么用 §2.1 的到期并发冲刺把多个口令压进同一瞬间，要么只赌最可能的 1 个（用户名=密码、`123456`、数据库/Redis 密码、品牌+年份）；拿到 `fa_admin.password` 哈希就转离线跑。
- 锁状态探测：带正确图形验证码、任意密码提交；回「请于1天后再尝试登录」即仍在锁。不要反复探——若实现把 `logintime` 在检查前刷新，会把锁无限延长。

### 2.1 到期瞬间并发冲刺（把「一发」变成「一波」）

密码校验是 bcrypt（约 60–100ms），`loginfailure` 的 UPDATE 在密码校验失败之后才落库 ⇒ 到期那一刻同时到达的 N 个请求都会在第一次自增提交前读到旧计数、全部通过锁检查。

- 预解 N 个独立会话的 `__token__` + 图形码，`threading.Barrier` 同时放行；一波 30–40 个不同口令。
- 到期前每一波都回「请于1天后再尝试登录」（不写库、不消耗）；第一波越过到期点后会**同时**出现「密码不正确」与「请于1天」——看到「密码不正确」即说明冲刺已生效，立刻停。
- 到期时间 = 最后一次真实失败密码的 `logintime` + 24h。不知道精确秒就提前 3–5 分钟开始，每 6–8 秒一波，靠「密码不正确」判断越点；不要只赌单发。
- 波内口令按可能性排序：并发会被 PHP-FPM 工作进程数截断，真正被校验的可能只有前 20–40 个。
- 该账号在冲刺后必然重新锁 24h，所以这是每个锁周期唯一的一波，口令表要一次到位（DB/Redis 密码、平台默认口令、品牌+年份）。

## 3. GA 能不能爆：能，但先问值不值

前提：GA 校验在图形验证码之前（第 1 步的「谷歌口令错误」分支）。

- 每次尝试不需要 captcha，`__token__` 可复用同一会话连发。
- 6 位空间 1e6；`verifyCode($secret,$code,1)` 吃 ±1 个 30s 窗口 ⇒ 每次猜测 ≈3e-6，期望 3e5 次一发（145 rps 约 35 分钟）；实测命中点散布在 3k/17k/92k/129k/~450k 次，波动很大，别按期望值提前收工。
- **速率上限由目标的 PHP-FPM 决定，不是线程数**：326 rps（80 线程）会把站点打进 500（实测 40 发里 35 发 500，真正过 GA 校验的只剩 ~12%，命中率反而下降且拖垮站点）；145 rps（30 线程）稳定零错误，站点停手后 ~15s 自愈。开跑前先用 20 发随机 code 采样响应构成（`谷歌口令错误` vs 5xx），5xx 占比 >10% 就降线程。
- **图形码接口会间歇性返回 HTML 500 页而不是 PNG**；ddddocr 会把 HTML 当图片识别，通过率掉到 ~33%。取图后先验 `img[:4]==b'\x89PNG'`，再 `set_ranges("0123456789")` 且只接受 4 位结果，不满足就同会话换一张重解——实测通过率 33% → 9/9。
- **命中只值一个窗口**：码有效期 ~30–90s，准备 N 个带 token+captcha 的会话要 5–10s。命中前就要想好这一发打哪个账号、哪几个口令；命中后先做密码冲刺，再谈枚举，否则窗口被枚举吃光。
- 自定义 GA 的取码逻辑常是 `$secret = Db::name('admin')->where('username',$username)->value('google')`，取不到就回落到 `id=2` 的 secret ⇒ **所有非 root 账号共用同一个码，只有精确 `root` 豁免**；secret 存在数据库里，不在源码里，拿不到 DB 就无法离线生成。
- **但码对了只进入「验证码/密码」阶段，没有密码仍进不去。** 只有在以下情况才值得爆：
  - 密码是弱口令/已知（命中窗口内并行试字典）；
  - GA 通过会给会话打可复用标记（先验证：一次正确码后，后续请求是否不再要码）；
  - 有其它方式拿到密码（哈希、复用口令）。
- 命中过滤：非 GA 响应里只认 `验证码`/`密码`/`登录成功`；`令牌`/会话错误要重建 session，不能当命中。
- 命中后的密码阶段：新会话 + 解图形码 + 同一 GA 码，20 线程并行试 50–100 个口令；码过期（回「谷歌口令错误」）立刻停。

## 4. 调试页情报（PHP/TP5 系）

- 给登录参数传数组（`username[]=x`、`password[]=x`、`code[]=x`）→ TP5 `InvalidArgumentException`；`app_debug=1` 时页面给出**出错文件/行号 + 调用栈 + Environment**。
- 调用栈直接告诉你控制器结构（如 `Index.php` line 79 读 username、80 读 password、100 读 code）。
- Environment 常泄露：`PHP_DATABASE_HOSTNAME/DATABASE/USERNAME/PASSWORD/PREFIX`、`PHP_REDIS_HOSTNAME/PORT/PASSWORD/SELECT`、`PHP_ADMIN_ALLOW_DOMAIN`。
- 这些值用于：DB/Redis 直连（若内网可达）、后台 IP 白名单伪造、判断代码路径。
- 数组参数只用于**读结构**；不要用数组去试密码/GA。

## 5. 后台 IP 白名单

- `PHP_ADMIN_ALLOW_DOMAIN` / `allow` 列表里的值就是可伪造的 `X-Forwarded-For` 候选；精确值优先，再试同 /24 邻居（实测 `.1` 过、`.3` 不过的 ACL 常见）。
- 域名形式的值（`ako.example.cc`）不一定过；先试 IP。
- `Host` 保持源站 IP:端口，别改成域名——ACL 与 vhost 可能同时校验。

## 6. 登录后的导出（FastAdmin）

- 会员列表：`GET /master.php/user/user/index?offset=0&limit=500&sort=id&order=asc`，带 `X-Requested-With: XMLHttpRequest` → JSON `{total, rows}`；循环 offset 翻页。
- KYC/实名审核列表常是 `user/auth`、`user/realname`；同样 JSON 翻页。
- 导出：`/master.php/user/user/export?filter={}&op={}`；列表接口拿不到的自定义字段，优先找导出/详情接口。
- 先落盘再解析；大表按 500/页、断点续写。

## Pitfalls

- **把「GA 码爆出来」当接管**：码通过后还有图形验证码 + 密码；没有密码时 GA 爆破只是给服务器加负载。
- **用错密码探针枚举免 GA 账号**：会累加 `loginfailure`，把唯一的免 GA 账号锁死；枚举只用无 captcha + 任意 code。
- **在需要 captcha 的目标上，用户名枚举不是免费的**：探测口令必须满足长度校验（如 `zzz`），对**存在**的账号这就是一次真实失败，每个已确认账号只探一次并加入黑名单，否则几次命中就把该账号锁死。
- **2 字符用户名回「用户名长度不符合要求 3,30」是长度校验噪音**，不代表账号存在；候选名一律 ≥3 字符，命中判据只认「密码不正确」/「请于1天」。
- **锁定期连试多个口令**：第一次错就重新锁 24h；一天一个，选最可能的。
- **把非 GA 响应都当命中**：`令牌错误`/`请先登录`/session 过期要重建会话，不是 GA 命中。
- **在已修补的 FastAdmin 上耗时间**：`index/ajax/lang` 任意文件读被 `Loader::parseName`+点转斜杠修掉；`index/user/_empty` LFI 已修；分片上传需 `chunking=true`；`s=captcha` 的 POST 在部分站直接 404（只收 GET）；图片上传被 GD 重编码且文件名按 md5，扩展名绕过（`%00`、`::$DATA`、双扩展）全部落成 `.jpg`。
- **把「登录页 200」当没锁**：登录页始终 200，锁只在 POST 的密码阶段返回。

## 参考

- `references/fastadmin-custom-ga.md` — FastAdmin 自定义 GA 登录的实测细节：数组参数泄行号/env、XFF 白名单、`user/user` JSON 翻页、上传/TP5 RCE 的实际堵点。

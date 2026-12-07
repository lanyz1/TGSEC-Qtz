# FastAdmin / ThinkPHP 5 谷歌口令登录面（实测笔记）

## 登录流程（控制器行号）

FastAdmin 原版 `application/admin/controller/Index.php::login()` **没有** 2FA；
带「谷歌口令」的站是二次开发，GA 校验插在读取 `code` 之后。TP5 debug 页可用数组参数
逼出精确行号：

```
POST /master.php/index/login
username[]=admin          -> Request::typeCast(['admin'],'s') in Request.php:1167
                             ... Index.php line 79  (username)
password[]=123456         -> ... Index.php line 80  (password)
code[]=123456             -> ... Index.php line 100 (code / GA)
```

同一次异常页的 Environment 区常直接给出：

```
PHP_DATABASE_HOSTNAME 192.168.x.x
PHP_DATABASE_DATABASE / USERNAME / PASSWORD
PHP_REDIS_HOSTNAME / PORT / PASSWORD
PHP_ADMIN_ALLOW_DOMAIN <ip>,<ip>,<domain>
```

`PHP_ADMIN_ALLOW_DOMAIN` 里的 IP 就是 nginx/后台 IP 白名单；把 `X-Forwarded-For`
设成它可过面板 ACL（同段 /24 有时也放行，如 `.1` 与 `.2`）。

## 错误文案顺序（用于定位与命中判定）

按 FastAdmin 校验器顺序：

```text
1. 2FA        「谷歌口令错误」
2. 密码长度    「密码长度不符合要求 3,30」   <- 在 captcha 之前
3. captcha    「验证码不能为空」/「验证码错误」
4. 用户名      「用户名不正确」
5. 密码        「密码不正确」
```

推论：

- 无 captcha + 随机 code + 1 位密码 → 若返回「密码长度」，说明 **2FA 已通过**；
  这是免 captcha 的命中 oracle。
- 有效码 + 长度合法密码 + 解出的 captcha → 进入用户名查询；
  「用户名不正确」= 用户名不存在，「密码不正确」= 用户名有效。
- 若所有用户名（含不存在的）都返回「谷歌口令错误」，2FA 校验在用户查询之前，是
  **全局** 的；一个码对任何用户名有效。

## 免 2FA 后门

二次开发常见：

```php
if ($username !== 'root') {          // 精确匹配、大小写敏感
    if (!Google::check($code, $secret)) { $this->error('谷歌口令错误'); }
}
```

枚举方法：对每个候选用户名发「无 captcha + 随机 code」。

- 「谷歌口令错误」→ 有 2FA 或账号不存在
- 「验证码不能为空」/「密码长度不符合要求」→ 账号存在且 **跳过 2FA**

`Root` / `ROOT` / `root ` 都会回到 2FA 错误（`root ` 被 trim 成 root，会进锁定层）。

## `fa_admin` 锁定字段与数学

- 字段：`loginfailure`（失败计数）、`logintime`（最近一次失败/登录时间）。
- 锁定判定在密码比对 **之前**：`loginfailure >= 阈值 && time() - logintime < 86400`
  → 「请于1天后再尝试登录」，正确密码也会被拒。
- 解锁后第一次密码错误：`loginfailure` 继续 +1，`logintime` 刷新为当前时间 → **立即
  再锁 24h**。所以实际是 **一天一次密码尝试**。
- 换 IP / 换 XFF 不改变结果：锁是 **账号级**（按 admin 行），不是 IP 级。
- 想提高命中率：先拿 `fa_admin.password` 哈希离线跑，再把每天一次的机会留给最可能的
  口令；不要在线连撞。

## 管理员标识

- `fa_admin.username` 是登录名；`fa_admin.nickname` 是后台显示名。
- 会员侧 `authinfo` / 审核记录里的 `adminname`（例如「来财来财」）通常是 **昵称**，
  不是登录名；FastAdmin 默认登录名常是 `admin`。
- 判断方法：有效 2FA 码 + 长度合法密码 + captcha，看「用户名不正确」还是「密码不正确」。

## 相邻攻击面实测（FastAdmin 定制站）

这些在本类站上常被补/被配置关掉，先快速判阴性再换刀，别反复投入：

- `index/ajax/lang?controllername=../../../extra/site`：新版本把点号转斜杠、参数
  basename 化，LFI 失效；其它 `getlang/loadlang` 等别名只回「温馨提示」。
- `/index/user/_empty?name=...`：已修，返回提示页。
- `api/common/upload`：图片经 GD 重编码（`_800.jpg`），JPEG+PHP 混合马被洗掉；
  扩展名绕过（`%00`、双扩展、`::$DATA`、尾点）全部落成 `md5.jpg`；分片参数被忽略
  （`chunking=false`）。
- `index.php?s=captcha`：**GET 才返回验证码 PNG；POST（含无害 body）直接 404**，
  经典 `_method=__construct` RCE 不成立。
- `29906` / `9905`：分别是 host 反代与高防反代，不转发 `CONNECT`/绝对 URI，不能当
  隧道用。

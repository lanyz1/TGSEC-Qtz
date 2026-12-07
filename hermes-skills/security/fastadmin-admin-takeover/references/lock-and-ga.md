# FastAdmin 登录锁与 GA 门

## 源码事实（官方 1.3.4，目标常只改阈值）

```php
$admin = Admin::get(['username' => $username]);
if (!$admin) { $this->setError('Username is incorrect'); return false; }
if ($admin['status'] == 'hidden') { $this->setError('Admin is forbidden'); return false; }

if (Config::get('fastadmin.login_failure_retry')
    && $admin->loginfailure >= 10                     // 目标常改成 config('site.ip_login_nums')
    && time() - $admin->updatetime < 86400) {
    $this->setError('Please try again after 1 day'); return false;   // 不写库
}

if ($admin->password != md5(md5($password) . $admin->salt)) {
    $admin->loginfailure++; $admin->save();            // 唯一写库点，updatetime 同时刷新
    $this->setError('Password is incorrect'); return false;
}
$admin->loginfailure = 0; $admin->logintime = time(); $admin->loginip = request()->ip();
$admin->token = Random::uuid(); $admin->save();
```

## 由此推出的操作规则

- 锁定期内尝试**不写库、不延长**，可放心探测锁状态（但别把探测当密码试）。
- 锁定到期后 `loginfailure` 仍是阈值，**错一次就 +1 并刷新计时 ⇒ 再锁 24h**。一个锁周期只有一次真正的密码机会。
- 密码表只需第一位有意义：放**唯一已知的真实强密钥**（debug 泄露的 DB/Redis 密码），不要放 123456、品牌+年份这类大概率已被试过或已被运营者更换的。
- 计数在 `fa_admin.loginfailure` 行上：换 IP、换代理、换 XFF 全部无效；`logout` 不清计数。
- 不同管理员账号独立计数；被锁的账号到期前不要再发密码请求（没有收益）。

## 用户名 / GA oracle

密码位传 1 个字符，触发长度校验而不写库、不锁号：

| 响应 | 含义 |
|---|---|
| `密码长度不符合要求 3,30` | 用户名存在且**免 GA** |
| `谷歌口令错误` / GA 分支的「验证码不能为空」 | 用户名存在但被 GA 门挡 |
| `用户名不正确` | 不存在 |

- 豁免判据通常是精确字符串比较（`=== 'root'`）；`Root`/`ROOT`/尾随空格/`\0` 全部回到 GA 门。
- GA 是定制的：密钥常在 `application/admin/controller/Index.php`（比官方大 1-2KB），依赖 `vendor/google/GoogleAuthenticator.php`。
- 控制器里若有未授权的 `code` 之类测试动作，它返回的是**每次随机的新 secret**（绑定/演示用），不是登录密钥 —— 不要拿它算 TOTP。

## GA 刮奖

- 随机 6 位 TOTP 打登录 oracle：命中率 ~1/1e6；~200 rps 约 1-1.5h 一次。
- 只有「命中后能立刻换到东西」（试密码/建会话）才值得挂；否则是纯算力消耗。
- 命中后**用户名必须写对**（用户名 ≠ 昵称），否则密码全打空、还白白消耗账号的尝试次数。

## keeplogin

`Auth::autologin()` 校验 `fa_admin.token`（UUID）+ `config('token.key')`；salt 不参与，无法离线伪造。死路。

## 会员侧 token

`fa_user.token` 每次登录轮换，**旧 token 立即失效**。脚本里反复 login 后再用旧 token 会得到「请登录」，被误判成未授权/接口不可用 —— 始终使用最后一次 login 返回的 token。

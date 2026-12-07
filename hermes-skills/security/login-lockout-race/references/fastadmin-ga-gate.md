# FastAdmin 定制 GA 门 — 源码实测

## 登录控制器逻辑（从 debug 页实读）

```php
$username = $this->request->post('username','');
$secret = Db::name('admin')->where('username', $username)->value('google');
if (!$secret && $username != 'root') {
    $secret = Db::name('admin')->where('id', 2)->value('google');
}
if ($secret && $username != 'root') {
    include_once APP_PATH . '/../vendor/google/GoogleAuthenticator.php';
    $ga = new \PHPGangsta_GoogleAuthenticator();
    $code = $this->request->post('code');
    $checkResult = $ga->verifyCode($secret, $code, 1);
}
$rule['captcha'] = 'require|captcha';
```

要点：

- GA 密钥是**每个管理员**的 `fa_admin.google` 字段；该用户没绑定时回退到 **admin id=2** 的密钥 ⇒ 一个有效码对所有非 root 账号通用。
- 精确字符串 `root` 永远跳过 GA（`!=` 严格比较意义上的精确匹配）。`Root`、`root `、`ROOT` 都会走 GA。
- `verifyCode(..., 1)` 的第三个参数是 ±1 个 30s 窗口，所以一个码的有效期最长约 90s，爆破命中率约 3e-6/次。

## 用同宿主 debug 副本读出门逻辑

生产站 `app_debug=OFF` 时，找同一台机器上同应用的测试/副本 vhost（不同端口、`/www/wwwroot/<另一目录>`）：

- 副本通常 `app_debug=ON`，任何未捕获异常都会吐 ThinkPHP 调试页，含出错文件的**源码片段**与调用栈行号。
- 若副本缺 `vendor/google/GoogleAuthenticator.php`，任意非 root 用户名登录会直接 `include_once` 失败 → 500 调试页把上面整段登录代码打出来。
- 同一调试页的 Environment Variables 段还会泄露 `PHP_DATABASE_*`、`PHP_REDIS_*`、`DOCUMENT_ROOT`、`APP_PATH`——这些是冲刺密码表和后续横向的原料。
- 异常页只显示抛错行附近约 10 行；想看别的行，就构造能在那几行抛错的输入（数组参数、缺失字段）。

## 门序探针速查

| 输入 | 期望 |
|---|---|
| `username=任意&password=x&code=000000`（无 token） | ① GA 错 → `谷歌口令错误`；② GA 对 → `密码长度不符合要求` |
| `username=root&password=xx`（无 token/captcha） | `密码长度不符合要求`（root 免 GA） |
| 有 token、3 字符密码、无 captcha | `验证码不能为空` |
| 有 token+captcha、3 字符密码、对 GA | 用户名不存在 → `用户名不正确`；存在 → `密码不正确`/锁提示/成功 |

只用最后一行做用户名存在性判定；前几行都是校验层噪音。

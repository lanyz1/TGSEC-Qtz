# FPM worker 毒化 —— 实测记录

来源: 107.149.107.125（RakSmart HK / CentOS 7 / 宝塔 / PHP 5.6.40 / `/tmp/php-cgi-56.sock` 0666）

## 1. 现场症状

| 文件 | `open_basedir` | `auto_prepend_file` | 结果 |
|---|---|---|---|
| `/data/auto.php` | `/www/wwwroot/xxx/:/tmp/` | `data://text/plain;base64,...` | 毒：返回 prepend 内容或 open_basedir 报错 |
| `/data/fpm.php` | 同上 | 同上 | 毒 |
| `/data/fpm2.php` | 同上 | 同上 | 毒（nginx 单独挂 fastcgi_param） |
| `/data/cmd.php` | `/www/wwwroot/xxx/:/tmp/` | 空 | 受 open_basedir 限制 |
| `/data/t.php` | `/` | 空 | **干净，可读任意文件** |

`data/` 下的 `.user.ini` 写 `open_basedir=/` 后，只有**部分** worker 生效 → 同一 URL 交替命中和不命中。

## 2. 毒化链

1. 早期用 FastCGI 注入 `PHP_ADMIN_VALUE: auto_prepend_file=data://text/plain;base64,<php>`
2. 被 prepend 的脚本有致命错误（PHP 5.6 上写了 `??`，编译期 parse error）
3. FPM 请求异常结束，ini 还原跳过
4. 该 worker 永久带 `auto_prepend_file`，直到 `pm.max_requests` 让它退休

**每一次失败的注入 = 永久损失一个 worker。**

## 3. 双马并存现象（关键观察）

同一目录下 `auto.php` 毒、`t.php` 干净，证明毒不在 `.user.ini`，而在
nginx 对特定文件名的 `fastcgi_param PHP_VALUE` 下发。

```
nginx 配置形态（宝塔常见恶搞/加固）:
  location = /xxx/data/auto.php { fastcgi_param PHP_VALUE "auto_prepend_file=..."; }
  location ~ \.php$            { fastcgi_pass unix:/tmp/php-cgi-56.sock; ... }
```

结论：**马的文件名决定它继承哪套 ini。** 换名即换命。

## 4. 大文件分块读（实测 864 KB 成功）

见 SKILL.md 「大文件分块读」节。要点：
- 首包用前 20 字节做长度前缀
- 命中脏 worker 的响应是 200 + 毒化内容，必须按 body 特征过滤
- 重试 40 次足够撞到干净 worker（池子通常 5-20 个）

## 5. 还测过但没用的

- `/www/wwwroot/x/.user.ini` 写入失败 —— 疑 `chattr +i`
- `php.ini` 不可写
- 直接调 `fpm.php` 修复池子 —— 只会再毒一个 worker
- `disable_functions` 清不掉（符号表级移除，见 `fpm-openbasedir-bypass`）

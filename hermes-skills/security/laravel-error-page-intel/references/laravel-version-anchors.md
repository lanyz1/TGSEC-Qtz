# Laravel 版本锚点表（错误页 file:line → 精确版本）

## 方法

1. 先制造一个确定异常，拿到堆栈里的 `文件 + 行号`：
   - CSRF 失败（不带 `X-XSRF-TOKEN` 打任一 POST）→ 419，堆栈给 `Foundation/Exceptions/Handler.php:<line>`
   - 未认证访问受保护路由 → 500 `Route [login] not defined`，堆栈给 `Routing/UrlGenerator.php:<line>`
   - 类型错误（数组传进标量字段）→ 500 QueryException，堆栈给 `Database/Connection.php:<line>`
2. 拉候选 tag 的同名文件，比对那一行：

```bash
for v in v10.48.0 v11.0.0 v11.31.0 v12.0.0; do
  echo "=== $v ==="
  curl -s "https://raw.githubusercontent.com/laravel/framework/$v/src/Illuminate/Foundation/Exceptions/Handler.php" \
    | sed -n '488,496p'
done
```

3. 命中的那一段就是版本。一个锚点不够就再对 `Router.php` / `Kernel.php` / `Authenticate.php`。

## 已核对的锚点

| 锚点 | 版本 | 行号 | 该行内容 |
|---|---|---|---|
| `Foundation/Exceptions/Handler.php` | 10.48.0 | 492 | `$e instanceof TokenMismatchException => new HttpException(419, $e->getMessage(), $e)` |
| `Foundation/Exceptions/Handler.php` | 11.0.0 | 492 | `buildExceptionContext()` 区域（不是 419 分支）→ 用来排除 11 |
| `Routing/UrlGenerator.php` | 5.5.50 | 305 | `Route [login] not defined` throw |
| `Routing/UrlGenerator.php` | 5.6.40 | 372 | 同上 |
| `Routing/UrlGenerator.php` | 5.8.38 | 388 | 同上 |
| `Routing/UrlGenerator.php` | 6.20.44 | 437 | 同上 |
| `Routing/UrlGenerator.php` | 7.30.6 | 420 | 同上 |
| `Routing/UrlGenerator.php` | 8.83.27 | 444 | 同上 |
| `Routing/UrlGenerator.php` | 9.52.0 | 467 | 同上 |

## 其它可用的堆栈锚点

- `Routing/Router.php` — `runRouteWithinStack` / `runRoute`（10.x 在 806/807 附近）
- `Foundation/Http/Kernel.php` — `dispatchToRoute`（200 附近）
- `Auth/Middleware/Authenticate.php` — `authenticate` / `unauthenticated`（55/76/81/96）
- `Database/Connection.php` — `runQueryCallback` 抛 QueryException（10.x 在 783/829 附近）

## 注意

- 行号只在**同一 minor 内**稳定；跨 minor 会漂 1–10 行，必须整段比对而不是只看数字相等。
- Composer 的 `vendor/` 不在 web 根下，`/composer.json`、`/vendor/composer/installed.json` 在标准 nginx 配置下 404 —— 行号是最稳的远程指纹。
- 若页面是 Symfony ErrorHandler（`/_ignition/*` 全 404），堆栈里**没有** env 面板，不要把时间花在找 APP_KEY 上。

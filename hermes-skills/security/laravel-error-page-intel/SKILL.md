---
name: laravel-error-page-intel
aliases: ["报错页面把路径全爆了", "开了debug的laravel站", "whoops错误页能读到啥", "错误页里翻数据库密码"]
description: "Use when a Laravel app runs APP_DEBUG: mine its error page."
version: 1.0.0
created_by: agent
---

# Laravel 错误页情报（debug 模式）

打开 debug 的 Laravel 站，500 页本身就是一份侦察报告：精确版本、库名、表结构、绝对路径、会话模型。先把它读干，再决定打哪条链。

## 触发
- `XSRF-TOKEN` + `*_session` cookie；`Route [login] not defined` 500；`/api/user` 401/500；任意异常返回大堆 HTML/JSON 堆栈

## 1. 先判渲染器 —— 决定能不能拿 .env

| 渲染器 | 识别 | 产出 |
|---|---|---|
| Ignition / Whoops | `/_ignition/health-check` 不是 404；页面底部有 Environment Variables 表 | APP_KEY(base64:...)、DB_*、MAIL_* 实际值 |
| Symfony ErrorHandler（L9+ `composer install --no-dev` 的默认） | `/_ignition/*` 全 404；HTML 含 `profiler.css`、`trace-as-text`、`exception-message` | 只有堆栈、文件行号、异常消息里的 SQL/表结构、绝对路径；**没有 env 面板** |

Symfony 渲染器下别继续翻 env 面板，`.env` 直读仍会被 nginx deny；改走 §2/§3。

## 2. 版本指纹：用框架文件:行号对上游 tag

1. 打一个 CSRF 失败请求（不带 `X-XSRF-TOKEN`）→ 419 堆栈给出 `Foundation/Exceptions/Handler.php:<line>`
2. `curl -s https://raw.githubusercontent.com/laravel/framework/<tag>/src/Illuminate/Foundation/Exceptions/Handler.php | sed -n '<line-4>,<line+4>p'`
3. 命中 `TokenMismatchException => new HttpException(419, ...)` 的那一行号即精确版本

- 实测锚点：**L10.48.0 = 492 行**；L11.0.0 同位置是 `buildExceptionContext`（不是 419 分支）→ 10 与 11 一眼分开
- 辅助锚点（三处交叉，别只看一个）：`Routing/Router.php` runRoute（10.x 806/807）、`Foundation/Http/Kernel.php` dispatch（200）、`Auth/Middleware/Authenticate.php`（55/76/81/96）
- 老版本用 `Routing/UrlGenerator.php` 里 `Route [login] not defined` 的抛出行号（5.x–9.x 单调递增，小版本 ±1）

## 3. 用 QueryException 逼出 SQL / 表结构 / 库名

- 写接口把某个标量字段改成数组：`{"count":["1"]}` → `Array to string conversion` / `Data truncated for column 'x'`，异常消息里直接是**完整 insert/select + 列名 + 表名 + `(Connection: mysql)`**
- 绑定值被格式化成字面量 ≠ 可注入；注入判据只看「字段加引号是否变成 SQL 语法错」
- 打一个 `auth:sanctum` 但没跑迁移的路由 → `Table 'dbname.personal_access_tokens' doesn't exist` → 库名到手
- 堆栈里的应用绝对路径（如 `/var/www/site/app/Http/Controllers/X.php:51`）直接用于后续 `SCRIPT_FILENAME`、备份路径、LFI 目标

## 4. 会话模型：先看 cookie 长度再谈 APP_KEY

- `*_session` 只有 ~300–400B = 服务端 session ID（file/db/redis driver）→ APP_KEY 只能解密，**伪造不出登录态**（没有写服务端 session 的口子）
- >1KB、内含序列化数据 = `SESSION_DRIVER=cookie` → APP_KEY 加密一个 `login_web_<hash>=<user_id>` payload 才能直接进后台
- `EncryptCookies` 默认 `$serialize=false`，光有 APP_KEY 不构成反序列化 gadget 的触发点

## 5. 登录口：用框架语言错误串做 oracle

- `Логин не найден` / `Пароль не верный`（或英文对应）→ 先枚举用户名，再只对存在的那一个定向爆破；枚举请求不触发 bcrypt，吞吐高一个数量级
- `login` 传 JSON 数组仍回「密码错」而不是「用户不存在」= Eloquent 的 `where('login', [...])` 退化成 `whereIn` 命中了真实用户 —— 这是查询形状的旁证，不是绕过
- bcrypt 吞吐上限在服务端（8 个 PHP-FPM worker ≈ 15–25 次/秒），加线程/换出口 IP 都不涨；先打 200 次估 ETA 再选字典

## 6. 版本决定 RCE 矩阵

- L10 及以下没有预认证 RCE；`CVE-2024-13918/13919`（debug 页反射 XSS）只打 11.9.0–11.35.1，且要求 Ignition 的 `{!! requestBody() !!}` 渲染
- `/_ignition/*` 全 404 = Ignition 没装，CVE-2021-3129 直接排除
- PHP-FPM 未读 body 走私（CVE-2026 系列）见 `php-fpm-unread-body-smuggling`；**验证必须唯一 marker + DNS canary**，套件自带 `cmd.split()[0] in 响应` 会把 HTML 里的 `id="app"` 判成命中

## Pitfalls

- 把「debug 开着」当成「.env 能拿」是最常见的误判 —— 渲染器说了算
- 行号随 minor 漂移，至少两个锚点交叉再定版本
- `X-Powered-By` 常被框架剥掉；`--mode check` 类指纹工具回 `UNKNOWN` 是「没指纹」，不是「版本安全」
- 419/500 的 JSON 响应里的 `file`/`line` 比 HTML 好解析，优先带 `Accept: application/json` 复现
- 绝对路径、库名、表结构都是「一次拿到、后面一直用」，先把它们存进案卷再继续

## references

- `references/laravel-version-anchors.md` — 锚点表 + 拉上游源码比对的具体命令

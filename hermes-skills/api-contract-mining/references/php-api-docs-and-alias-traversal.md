# PHP API 文档面与 alias 穿越（PhalApi / nginx + PHP-FPM）

## 1. 框架指纹

请求形如 `?s=Controller.method&plat=1...`，错误回：

```json
{"ret":404,"data":{},"msg":"非法请求：接口服务App.<Controller>.<method>不存在"}
```

→ **PhalApi**。默认动作是 `Index`，所以 `?s=Foo` 的报错会写成 `App.Foo.Index不存在`。

- **这条报错不能判断控制器是否存在**：存在与不存在的控制器都带 `.Index不存在`，只有「方法名正确并返回非 404」才证明方法存在。不要按报错文案枚举控制器名。
- 同样，`?s=index/\think\app/invokefunction` 这类 ThinkPHP RCE 会被拼成「控制器名」直接判不存在——不是 RCE 被拦，是根本没进 ThinkPHP 路由。
- 其他中文框架：FastAdmin/ThinkPHP 的后台入口是独立 `admin.php`；若 `/admin.php`、`/admin/` 都被 rewrite 回业务 JSON，说明该 vhost 不挂后台，别继续堆路径词。

## 2. `/docs.php`：比客户端更全的服务表

PhalApi 自带在线文档 `/docs.php`（也可能被静态目录 alias 藏住，见 §3）。

- `GET /docs.php`，或经穿越 `GET /static/..%2fdocs.php`；页面里有「接口服务列表 (N)」和 `?service=App.X.Y` 链接。
- **N 常大于 APK/Web 实际调用的接口数**。逐条对比 bundle 里的 `?s=` 数组，差集就是隐藏服务。
- 实测差集包含：`Sms.GetCode`（短信验证码）、`Game.Login`（第二套登录）、`Pay.Notify` / `Pay.Custom_notify`（支付回调）、`Test.Csation`（测试口）、`Live.Create`、`Token.Info`。
- 隐藏 ≠ 未授权：用真实 uid+token 打一遍，缺参报错会逐层吐必填参数（`缺少必要参数sign/game/year/date`），据此判断是不是服务端专用。
- **uid 与 token 强绑定**：拿 A 的 token 配 B 的 uid 直接回 `700 登录过期`。文档里出现的服务不会因此漏鉴权。
- 需要 `sign` 但客户端 bundle 里没有对应调用的（如 `Sms.GetCode`），标「服务端专用，需另找签名端」，不要在签名算法上硬猜。

## 3. 静态目录 alias 穿越（nginx + PHP-FPM）

判据是同一主机上三种响应并存：

| 请求 | 响应 | 含义 |
|---|---|---|
| `/static/` | 403 nginx | 目录存在、autoindex 关闭 |
| `/static/index.php` | 404 + 16 字节 `File not found.` | 该目录有独立 PHP location，脚本不存在 |
| `/`、`/admin.php` | 业务 JSON（dispatcher 404） | 其余路径被 rewrite 到前端控制器 |

满足后：

```bash
curl --path-as-is 'http://host/static/..%2findex.php'   # 200，执行 public/index.php
curl --path-as-is 'http://host/static/..%2f<name>.php'  # 枚举 public/ 下的入口文件
```

- `%2f` 编码斜杠能穿过 nginx 归一化；明文 `../` 会被 302 归一化。
- 只允许一级：`..%2f..%2f` 被 nginx 400（越出 `public/` 即拒），所以 `.env` / `.git`（在 `public/` 上一级）拿不到。
- 枚举按响应区分：`404 + File not found.` = 文件不存在；`200/302 + 真实 body` = 执行成功。实测在 `/admin.php` 不存在的情况下靠这一步挖出 `/public/docs.php`。
- 非 PHP 文件（`.env`、`composer.json`）即使一级可达也常被 PHP location 拦，不要把它当穿越失败。

## 4. 文档页的 WAF 节奏

- `/docs.php` 首次 200，之后带任何 query（`?service=`、`?search=&keyword=`）都可能被通用 WAF 回 403（`<title>403</title>403 Forbidden`）。这是**动态封禁，不是文件消失**。
- 恢复：等一会；或换同一后端上的备用域名 / H5 主机（主域、`bak.*`、`gx*.lang*.my`、`t*.lang*.one` 等）重取——常是同一套代码、不同 vhost，WAF 规则不共享。
- 第二次 403 不能写成「文档不存在」。

## 5. 拿到文档后的动作顺序

1. 服务差集 → 隐藏服务清单；
2. 逐个用真实 uid+token 打，读缺参报错补参数；
3. 需 sign 且客户端无调用的，标记「服务端专用」；
4. 回调类（`Pay.Notify`）只读探测，不做写操作。

# ThinkPHP / FastAdmin：500 错误页是活站证据，不是死站证据

## 1. 根路径 500 ≠ 站死

ThinkPHP 5 / FastAdmin 的异常页是一张带样式的 HTML（`<!DOCTYPE html>` + 内联 CSS + 中文“页面错误！请稍后再试”）。
看到它要当 **框架指纹** 用，而不是当“挂了”关掉这条线。

立刻补三个指纹请求，再决定去留：

```
GET /install.php            → “当前已经安装成功，请手动移除 install.lock” = PHP CMS 已部署
GET /assets/js/backend.js   → FastAdmin 后台静态资源（存在但不等于 admin 已部署）
GET /api/common/init        → {"code":0,"msg":"未知参数","time":"<unix>","data":null}
```

真死站的特征是：根路径 404 + 所有框架指纹 404 + 无 `Server`/`X-Powered-By` 差异。

> **绝对不要跑 `/install.php` 的安装流程**：会重写配置、可能 drop 表。只做只读 GET 看提示语。

## 2. FastAdmin JSON 契约 = 路由枚举器

响应体固定形态：

```json
{"code":0,"msg":"...","time":"1792317441","data":null}
```

路由是 `/api/<controller>/<action>`，控制器常见 `common` / `index` / `user` / `sms` / `ems` / `pay` / `order`。
批量枚举时只判「4xx 之外的语义」，把 401（存在且要登录）与 404（不存在）分开记。

错误文本就是状态机，逐字读：

| msg | 含义 | 下一步 |
|---|---|---|
| `未知参数` | `switch($action)` 落到 default 分支 | 停止猜参数，去前端 bundle 找真实取值 |
| `User center already closed` | 控制器整体关停（登录/注册/重置三连同一句） | **不是鉴权缺陷，没有绕过面** |
| `请登录后操作` / `code:401` | 端点存在、需会话 | 上 token 载体矩阵（含查询串） |
| `手机号不正确` / `邮箱格式错误` | 未鉴权的格式校验口 | 只做语义探测，禁止给真号发码 |

## 3. nginx 层 WAF 404 vs 框架 404（关键判别）

同一入口做**两条对照**，不要只打 payload：

```
GET /index.php?s=/index/index                    → 500 或 200   # 路由被消费，入口有效
GET /index.php?s=/index/\think\app/invokefunction → 404          # ？
```

若第一条通、第二条 404，且 404 正文是 nginx 默认页（`<center><h1>404 Not Found</h1></center>`，行尾 `\r\n`），
则 **是 `$args` 规则在拦特征串**，不是命名空间逃逸被修补。

- nginx 先解码再匹配 ⇒ `%5C`、`%5c`、大小写变形、路径改写全部无效，别烧编码矩阵
- 框架自己的 404 是 ThinkPHP 错误页（HTML 模板 + 中文文案），跟 nginx 纯文本 404 完全不同
- 正确转向：换 vhost / 换入口前缀（`/api?s=index` 这类反代前缀），找没挂同一套 WAF 规则的实例

## 4. 收尾判定

- `admin.php` + 18 种常见改名全 404 ⇒ admin 模块未部署，只有 API，别再撞后台登录
- `/api/user/list`、`/api/user/export` 恒 401 ⇒ 会话不可得（登录被关停时无解），记录后收手
- 会员中心类目标的价值在 **导出接口是否存在**，不在“能不能登录”——先摸清端点表，再谈凭据

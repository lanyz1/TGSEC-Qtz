# 单入口多应用后台（ThinkPHP）的存在性 oracle

> 2026-11 管理后台实战。适用于任何 `app\<app>\controller\*` 结构的 TP 后台（MIP / ThinkAdmin / 自研 admin）。

## 两个探测形，判据不一样（关键）

| 探测形 | 存在 | 不存在 |
|---|---|---|
| `GET /<Controller>/<method>`（PATH_INFO 直连） | 渲染页面（login=2814B）或 302 跳登录 | `{"code":500,"msg":"method not exists:app\\admin\\controller\\<C>Controller-><m>()"}` |
| `GET /index.php?s=/<Controller>/<method>` | 302 跳登录 | **同样 302** |

`?s=` 形态下**中间件在路由解析前跑**，任何名字都 302 —— 拿它枚举方法得到的是全假阳性。实战里用 `?s=` 扫 488 个 action 全部 302，差点误判「后台一个放行动作都没有」。

## 控制器级

```
GET /<Controller>/index
  → 存在：302 跳 /Common/login
  → 不存在：ThinkPHP 异常页 controller not exists:app\admin\controller\<C>Controller
```

一旦报错回显开着，`controller not exists` / `method not exists` 这两句直接给出命名空间与类名，比 302/403 盲猜精确一个量级。

## 前置响应的语义

- `{"code":10001,"msg":"..."}` 不等于 IP 白名单。继续 POST 到真实登录入口，往往能拿到人类可读的功能开关文案。
- 实例：「**网页登录已关闭，请使用后台安全客户端登录**」= 功能全关，不是 IP 白名单、不是密码错。此时网页面到此为止，剩的路只有后台客户端二进制 —— 没拿到客户端就别在网页面继续磨。
- 错误回显也会吐尝试计数（「还剩3次尝试机会」），可当管理员是否存在 / 锁定状态的 oracle。

## 实战量出来的表（xx 系 MIP 后台）

- 控制器 9 个：`Auth / Banner / Card / Home / Notice / Order / Project / Setting / User`
- `Common` 只有 3 个方法：`login / logout / secondaryvalidation`
- Auth + Common 共 133 个动作全 302（隐藏鉴权基类在每个 action 前拦）

## 常见误判

- 拿 `?s=` 的 302 当「存在但需登录」→ 全站所有名字都「存在」，后续枚举全作废。
- 拿 `{"code":10001}` 当 WAF/白名单 → 换 IP、伪造 XFF 全部无效；它是应用层开关。
- 用字符串匹配 `"code": 404`（带空格）判不存在 → 全部漏报（踩过，误报 226 个方法）。JSON 一律 `json.loads` 后判字段。

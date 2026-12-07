# 网关后置应用鉴权层的分层判据(2026-11 实测)

场景:目标把 RuoYi-Vue-Plus 挂在 Spring Cloud Gateway `/apid/**` 后，手里只有一个会员 JWT，
目标是后台数据/数据库。核心结论:**错误串能精确告诉你卡在哪一层**。

## 1. 分层链路

```
client → CF → SCG(/apid/**) → 应用全局过滤器 → 控制器 → 业务服务
```

| 层 | 判据 | 可否绕过 |
|---|---|---|
| CF | 106/403 HTML 包 | 换出口或找源站 |
| SCG | 401 空 body / `请求访问` | 只能换活 token |
| 加密过滤器 | `param is invalid` | 补 RSA+AES 包 |
| 应用身份过滤器 | `Exception in obtaining user account` | 需 `LoginUser` 或 SSRF |
| 控制器权限注解 | 业务错误码/空数据 | 越权参数、单段路径 |

网关只验签名:payload 常只有 `{"login_user_key":"<uuid>"}`(无 exp/无角色)，Redis 里存的是
Member 不是 `LoginUser` → 强转失败 → 那句 `Exception in obtaining user account`。
**所以这句话不是「路径不对」，是「已穿透网关」**。

## 2. 实测错误串对照

| 请求 | 返回 | 解读 |
|---|---|---|
| 默认/空/随机密钥 JWT | 网关 401 | 签名真校验 |
| `GET /system/user/list` 带会员 token | `Exception in obtaining user account` | Member≠LoginUser |
| `POST /system/config` 明文 | `Exception in obtaining user account` | 该路径无加密过滤器 |
| `POST /snail-job/workflow/check-node-expression` 明文 | `param is invalid` | 该前缀有加密过滤器 |
| 同上 + AES/RSA 加密包 | `Exception in obtaining user account` | 加密过了，鉴权拦 |
| `GET /system/config/export` | `NumberFormatException` | 绕过过滤器，打到 `getInfo(Long)` |
| `GET /system/config/list` | 200 `total=0` | 白名单+空表 |

## 3. 白名单测绘四步

1. 带活 token 批量打框架常见路径，**按错误串分类**，别只看状态码(拦截面常返 404+JSON)
2. 对每个放行路径再测**单段 vs 两段**:`/x/list` 200 而 `/x/front/y` 401 → `prefix+单段通配`
3. 用方法名当 `{id}` 撞(`export`、`refreshCache`、`importTemplate`)→ 类型绑定异常 = 控制器在过滤器外
4. 增删改各试一次:配置控制器常只读(`POST/PUT/DELETE` → 405)，别把「能读」当「能改」

## 4. Druid StatViewServlet

```
GET /apid/druid/index.html        200(UI 可达)
GET /apid/druid/datasource.json   200? → body 实为 "Sorry, you are not permitted to view this page"
```

- 拒绝页也是 200，**判定必须读 body**
- allow 用 `request.getRemoteAddr()`(TCP 对端)，转发头全无效;实测无效:
  `X-Forwarded-For`、`X-Real-IP`、`Forwarded: for=`、`X-Originating-IP`、`CF-Connecting-IP`
- allow 里通常写运维/运营出口 IP 而不是 127.0.0.1(写 127 的话同机网关早就通了)
- 两条正路:应用自身 SSRF 打 `127.0.0.1:<port>/druid/...`;或找 allow 内 IP 的出口跳板
- 打通后优先级:`datasource.json`(JDBC URL+账密) > `sql.json`(含手机号等业务参数) > `websession.json`

## 5. snail-job 组件面

- 存在性:明文回 `param is invalid` + 加密回身份过滤器错误 = 组件真实存在(不是 SPA 兜底)
- DTO `CheckDecisionVO`:`{"expressionType":3,"nodeExpression":"...","checkContent":""}`
  (1=SpEL / 2=Aviator / 3=QLExpress;QL 才是有 `java.io.File` 的那条)
- 控制器 `WorkflowController.checkNodeExpression` 带 `@LoginRequired(role=USER)`
- 认证:`SNAIL-JOB-AUTH`(JWT，HMAC256，**密钥=该用户密码哈希**)+ `SNAIL-JOB-NAMESPACE-ID`
- 登录口 `POST /snail-job/auth/login`(无类级 `@RequestMapping`，路径就是 `/auth/login`)，
  默认账号 `admin`，初始化 SQL 里存 SHA256
- 死结:应用全局过滤器在路由前覆盖整个 `/snail-job/**`，连登录口都要求宿主系统 `LoginUser`;
  伪造上述两个头同样 401 → **前置是会话，不是 payload**

## 6. 别再重复的动作

- JWT 伪造:默认密钥、空密钥、随机密钥、改 payload 重签 → 全 401
- 路径穿越与头覆写:网关归一化/忽略
- `orderByColumn` 注入:空格被 `param is invalid`，逗号括号能过但 `orders:[]` 未下发
- `{id}` 路径全量 fuzz:通常只剩公开内容接口
- 无 token 全接口扫:通常只剩字典/国家列表一类

# 免登录文档/统计页泄 token

SPA 后台常把「给外部商户看的接口文档」「实时统计看板」做成**不挂鉴权**的独立路由。这类页面的正文里
直接印着调用示例和 API token —— 是整个免鉴权面上性价比最高的一类，因为它给的不是一个接口，而是**另一个后端的入口**。

## 1. 找页

从主 bundle 抠路由并去重：

```
path:"(/[A-Za-z0-9_\-/:]{2,40})"
```

可疑命名：`apiInterfaceShare` / `apiInterfaceCodeShare` / `portStatistics` / `apiDoc` / `doc` / `openapi` /
`swagger` / `statistics` / `dashboard` / `help`。前端路由名和 API 名不同域，**不要用接口清单反查这些页面**——
它们不调用本域接口，页面内容全是静态渲染。

## 2. 取正文，别取状态码

必须用能过 WAF 的浏览器 context 访问（裸 curl 常被 403 / challenge 挡掉，得到的是盾的响应不是页面的）。
每个路径：

```python
page.goto(base + path, wait_until='networkidle')
text = page.inner_text('body')
open(f'/root/loot_{tag}/{path.strip("/").replace("/","_")}.txt','w').write(text)
```

同时 `page.on('request')` 记录该页自发打出的接口 —— 这些接口通常**也不带 token**，是第二组免鉴权面。

## 3. 抠 token

```
(test_|live_|sk_|pk_)[A-Za-z0-9\-]{8,}
[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}
[A-Fa-f0-9]{32}|[A-Fa-f0-9]{40}|[A-Fa-f0-9]{64}
```

页面里的**样例密文**也要整段收下（多段逗号分隔的 base64）—— 它给出服务端的字段数和编码形状，
导入类接口的报错会因此从「格式错误」推进到「鉴权/业务错误」，是判断 token 权限的唯一手段。

## 4. 判 token 的活与权（两个独立问题）

1. **活**：调一个**最小副作用**的查询接口，看返回是业务码还是 `Token is invalid`。
2. **权**：token 常按 namespace 授权（`merchant/*` 一组、`leadingin` 另一组）。**不要用「A 接口通」推出「B 接口通」**，
   逐个 namespace 试，每次只发一发。

**最大的假阳性陷阱：校验顺序。** 先发一个格式非法的 body，再发一个格式合法的 body：

| 非法 body | 合法 body | 结论 |
|---|---|---|
| 格式错误 | `Token is invalid` | 格式校验在前 ⇒ 前一次「没报 token 无效」**毫无意义** |
| 格式错误 | 业务码 | token 真的过了鉴权 |
| 同一业务码 | 同一业务码 | 没摸到 token 层，接口可能不存在 |

只做过第一发就写「token 在生产有效」是本类漏洞最常见的误报。

## 5. 从 token 摸到第二个后端

拿到 token 后先定位它属于哪个应用：

- 用同一 token 打**不同前缀**（`/ex-api/biz/...`、`/api/biz/...`、裸 `/biz/...`），按响应格式分桶：
  框架 404（空 body / 无业务码） vs 业务 JSON（`{code,msg,...}`）。业务格式那个前缀就是该后端的真实挂载点。
- `/swagger-ui/index.html` 回 200 **不代表有文档**：静态资源常被打包进去而 `/v3/api-docs` 是 404 / 空壳。
  试 `/v3/api-docs`、`/v3/api-docs/`、`/swagger-resources`、`/swagger-resources/configuration/ui`：
  401 说明该后端有自己的过滤器（与主站同款 `请求访问：` 文案 ⇒ 同厂商代码），404 说明端点没挂。
- 该后端的路由前缀往往与主站不同（`/biz/` 而非 `/prod-api/`），把主站端点表**换前缀重放**才有意义。

## 6. 定级口径

- 「免登录页泄 token」本身是可报告的**凭据泄露**，写清楚：页面路径、token 类型、实测可调的接口、实测被拒的接口。
- 只有当 token 能触发**有受害者后果**的动作（给任意手机号发验证码、导入账号、改配置）时，才升级为高危；
  这类动作**只对测试数据做验证**（明显的假号/假号段），拿到 `code:4 请申请验证码` 这类业务回执即停，
  不碰真实号码、不导入任何真实账号。

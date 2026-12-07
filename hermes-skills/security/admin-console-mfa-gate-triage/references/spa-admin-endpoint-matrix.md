# 先建端点矩阵，再碰登录闸

> 打 `admin` 闸之前得先知道闸后面有多少个端点。这份是先手：从 SPA bundle 把
> admin/app 两侧的完整端点矩阵挖出来，带着 **method + path + fn + args** 四要素，
> 后面每一个测试都靠它驱动。2026-10 实战验证。

## 为什么必须现在做

只靠“已知路径打一遍”会系统性漏面。实测同一套 Vue3 + webpack bundle：

| 提取方式 | admin 端点数 |
|---|---|
| 只匹配静态串 `"/admin/xxx"` | 52 |
| **加上包装函数 + 模板串** | **190** |

差的三倍全在 `${id}` / `${e}` 这种**带路径参数**的写里。而带参数的端点正是
`GET/PUT/DELETE /admin/xxx/{id}` —— 越权、IDOR、批量改状态的主战场。
**漏了它们 = 漏掉了全部对象级越权面。**

## 三种调用形态，一个都不能少

Vue3 + axios 的后端封装通常长这样：

```js
function kte(e){return ye.get("/admin/admins",{params:e})}                 // 静态，无参
function Tte(e,t){return ye.put(`/admin/admins/${e}`,t)}                  // 模板串，带 id
function Mte(e,t="s3"){return ye.post(`/admin/app/upload-apk?target=${t}`,e)}  // 查询参数也带变量
```

对应三条正则：

```python
import re

# 1) 包装函数：method / path / fn / args 一起抽
re.finditer(r'function\s+(\w+)\s*\(([^)]*)\)\s*\{\s*return\s+\w+\.(\w+)\(`?"?([^"`,)]+)', s)

# 2) 裸调用（箭头函数 / 内联）
re.finditer(r'(\w+)\.(get|post|put|delete)\(`?"?([^"`,)]+)', s)

# 3) 兜底：所有 /xxx/ 开头的串（含模板串里的）
re.finditer(r'["\'`](/[a-z][a-zA-Z0-9_/\-]+)', s)
```

坑：

- 正则要过滤掉误命中 —— `REPLACE /[A-Z` 这类 JS 原生 String 方法参数会混进来。
  判据：路径必须以 `/` 开头，且 method ∈ {get,post,put,delete}。
- `${e}` 原样保留，落盘时替换成 `{id}` 占位符。
- `app` 侧常不叫 `post()` 而叫 `e(path, {needAuth:!0})` —— 这种抽象层拿不到 method，
  退化用路径清单，照样要。

## 输出：五列矩阵，不是路径清单

```csv
scope,method,path,fn,args
admin,GET,/admin/admins,kte,e
admin,PUT,/admin/admins/{id},Tte,"e,t"
admin,POST,/admin/app/upload-apk?target={target},Mte,"e,t=s3"
app,GET,/app/profile/detail,,, 
```

- `args` 形参名（`e` / `dto` / `page`）→ 反推请求体字段名
- `path` 里的 `{id}` → 待测 IDOR 位点清单
- 按 scope 分开统计，admin 面先全量判鉴权，app 面先全量判无 token 可达

## 拿到矩阵后的三步

1. **全量鉴权判** — 每行都打一次，只记状态码分类：`401`（要票）/ `404`（路由不在）/
   `405`（nginx 拦动了，只放 GET/POST）/ `200`（未授权，金矿）/ `403`（IP 封禁层，先换出口）。
   这一步不消耗任何账号锁定额度，可以一次跑完。
2. **带 `{id}` 的做多身份参数注入** — `uid` / `userId` / `user_id` / `id` / `memberId` /
   `phone` / `accountNo` / `certNo` / `bizNo` 逐个塞，比对响应体长度和内容差分。
   服务端只认 JWT 内 uid 的平台，这一步会干净地全零 —— 那也是结论（证明对象鉴权在服务端）。
3. **导出类端点单独标** — 矩阵里出现 `export` / `download` / `dump` / `batch-audit` /
   `one-click-*` 的，`POST` 一大片权限，优先验证是否漏鉴权。这类接口一旦开口就是整表。

## 和前序步骤的关系

矩阵是 `admin-console-mfa-gate-triage` 的输入：先知道有 190 个端点、其中 40 个带 `{id}`，
再去啃登录闸。反过来先啃闸，会让“闸后面有什么”变成黑箱，即使进了也不知道该拿什么。

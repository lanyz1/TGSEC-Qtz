# uWebSockets 贴牌客服 SaaS 实测（2026-11 yetu 系）

## 指纹
- `Server: uWebSockets`；根路径与所有子域都回纯文本 `File not found`（14 字节），**没有任何前端页面**，纯 API + WS。
- `*.vendor` 全泛解析到同一对 IP；先验泛解析：`getent hosts zzzqqq123.<vendor>` 也解析 ⇒ 子域枚举 0 信息量。
- CNAME 链：`yetu.<vendor> → 8zmdid.asiagoogleantiddoscdn.com → 194.147.100.34 / .47`（AsiaCdnGo 类小厂抗D，不是 CF）。

## 包络
`{"_enc":1,"v":1,"ts":1794150007802,"data":"U2FsdGVkX1..."}`
口令：`KEFU_API_2024_ENC_KEY_!@#$%`（从访客端 WS 监控脚本取得，同一口令解全部错误响应）。

## 路由面（全部解密确认）
| 路由 | 读数 | 说明 |
|---|---|---|
| `GET /api/stats` | 200 | 未授权；带中文自描述 `_说明` 块 |
| `GET /api/health` | 200 | 明文 `{"status":"ok"}` |
| `GET|POST /api/v1/admin/login` | 200 密文 | 空 body 也到业务层 |
| `GET /api/admin/sites` | 401 密文 | `{"code":401,"message":"缺少认证信息"}` |
| `GET /api/admin/visitors` | 401 密文 | `{"code":401,"message":"认证失败"}`（不同中间件） |
| `wss://<host>/ws?token=` | — | 访客 WS：`customer-join` / `conversation-joined` / `new-message` |

⚠ **登录在 `/api/v1/admin/*`，管理面在 `/api/admin/*`** —— 两个前缀，只扫一个必漏。

## stats 明文（判「这后台值不值得打」的先行指标）
```
在线用户 1 / 在线客服 0 / 等待中会话 5 / 进行中会话 1100 / 排队 0 / 总消息 6952
会话房间数 767 / 客服连接数 0 / 用户连接数 3 / 进程 2102 / 内存 50MB/55MB
```

## 认证方案四发（解密后读）
| 发送 | 解密后 message | 结论 |
|---|---|---|
| 无 header | `缺少认证信息` | 该路由要求认证头 |
| `Authorization: Bearer bogus` | `获取失败: jwt malformed` | 头名 = Authorization: Bearer |
| 自签 HS256 任意密钥 | `获取失败: invalid signature` | jsonwebtoken 验签 |
| `alg:none` | `获取失败: jwt signature is required` | 强制签名，none 不可用 |

43 个常见 JWT 密钥候选全 `invalid signature`（随机级）。

## 登录口：固定串，无 oracle
空 JSON / `{"username":{"$ne":null},"password":{"$ne":null}}` / `$gt` / `$regex` / SQLi /
数组 / null / `admin:admin` —— **全部** `{"code":403,"msg":"登录失败，账号密码错误"}`，一字不差。
⇒ 不是 Mongo 注入面，也没有用户名枚举。记一行换面。

## 本案踩的坑
1. 判 JWT 候选密钥时在原始密文 body 里搜 `invalid signature`，43 个候选全被误判成「有差异」——必须先解密再与 baseline 比。
2. `/api/v1/admin/login` 在案卷 STATUS 里被记成 404，重扫是 200。旧 404 不可信。
3. 泛解析导致子域枚举全假阳性。

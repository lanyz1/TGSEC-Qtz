# 会员站证件桶 STS 面实测（国经盘 / aubrzn 系，2026-11-11）

本文件记录「观众号撞开会员站之后，最后一个能碰的数据面」：实名证件上传用的对象存储 STS。结论是**拿到凭证但策略锁死**，属负面结果，但元信息可复用。

## 1. 接口与响应

```
POST https://gmjj.aubrzn.com/appai/oss/sts
Content-Type: application/json
{"token": "<普通会员 token，48 位；注意成功码是 code:1>"}
```

200 响应：

```json
{"code":1,"msg":"ok","data":{
  "region":"oss-accelerate",
  "bucket":"idpicc-oss",
  "dir":"gmjj-card/<自己userid>/",
  "publicHost":"https://speedoss.jsttgl.com",
  "accessKeyId":"STS.NYecWDajHYoGyZcc7gGKaEcG9",
  "accessKeySecret":"...",
  "stsToken":"CAISlgN1q6Ft5B2yfSjIr5..."
}}
```

带 token 才发凭证；频率限制约 1 秒 1 次，超了回 `{"code":429,"msg":"请求频繁，请1秒后重试"}`。

## 2. oss2 直连结果

```python
import oss2
auth = oss2.StsAuth(ak, sk, sts_token)
b = oss2.Bucket(auth, "https://oss-accelerate.aliyuncs.com", "idpicc-oss")
b.list_objects(prefix="gmjj-card/", max_keys=5)
```

| 端点 | 结果 |
|---|---|
| `oss-accelerate.aliyuncs.com` | `403 AccessDenied — Access denied by authorizer's policy.` |
| `oss-cn-hongkong.aliyuncs.com` | 403 — `must be addressed using the specified endpoint` |
| `oss-cn-shenzhen.aliyuncs.com` | 403 — 同上 |

`oss-accelerate` 是正确端点（全球加速），另两个是端点不匹配，不是权限问题 —— 别把端点错误的 403 当成"策略更严"的证据。

## 3. 参数注入矩阵（全部无效）

目标是让服务端把 `dir` 算成别人的目录或整个前缀。九个变体全部被忽略，响应里的 `dir` 恒为 `gmjj-card/<自己userid>/`：

| 注入 | 服务端回的 dir |
|---|---|
| `{"dir":"gmjj-card/"}` | 自己目录 |
| `{"dir":"gmjj-card"}` | 自己目录 |
| `{"dir":""}` | 自己目录 |
| `{"dir":"/"}` | 自己目录 |
| `{"type":"gmjj-card"}` | 自己目录 |
| `{"uid":"1"}` / `{"uid":1}` | 自己目录 |
| `{"userid":"1"}` | 自己目录（且触发 429） |
| `{"folder":"gmjj-card/1/"}` | 自己目录 |
| `{"path":"gmjj-card/1/"}` | 自己目录 |
| `{"prefix":"gmjj-card/1/"}` | 连接被断（疑似 WAF 关键词） |

`{"dir":"gmjj-card/../../"}` 触发非 JSON 响应（宝塔 WAF 拦截）。

**判据**：`dir` 恒等于 token 用户的路径 ⇒ Resource 是服务端按登录用户算的，参数面不存在，别在参数名上继续耗。

## 4. 对象命名 + 为什么不能按 userid 枚举

已知证件 URL 形态：

```
https://speedoss.jsttgl.com/gmjj-card/<userid>/<13位毫秒时间戳>-<8位小写字母数字>.jpg
例：https://speedoss.jsttgl.com/gmjj-card/188xxxx3535/1787665867101-r2jhyg36.jpg
```

- userid 可枚举（目标站 `userid` 最大 39959）
- 文件名后缀 36^8 ≈ 2.8 万亿，不可枚举
- 无 List 权限 ⇒ 无法按目录列出

**唯一可行路径**：逐账号登录取 `getUserInfo` 里的 `front_pic_idCard` / `back_pic_idCard` 字段拿完整 URL。本盘 107 个账号 → 236 张（含正反面）。

## 5. 匿名直读面（另一条，但与 STS 无关）

`https://speedoss.jsttgl.com/<完整 key>` **不需要任何凭证就能 GET** —— 桶是 public-read Get，只是不允许 List。所以：

| 动作 | 结果 |
|---|---|
| `GET /gmjj-card/<完整路径>.jpg` | 200 图片 |
| `GET /?prefix=gmjj-card/&max-keys=50` | 403 `The bucket you access does not belong to you` |
| `GET /gmjj-card/` | 404 `NoSuchKey`（说明前缀存在但无同名对象） |

这条决定了「拿到任何一条完整 URL 就能看图」，也是为什么 API 里会直接拼 `publicHost + 路径` 给前端。

## 6. 同族其他负面结果（同 session）

- **`mz.zmengzhu.com/admin/*`**：`/admin/index/index`、`/admin/user/index`、`/admin/channel/index` 等全部 302 跳登录；`/admin/report/index`、`/admin/member/index`、`/admin/finance/index` 等回 500（控制器存在但无鉴权不可达）。登录 = username + password + 图形验证码（`/admin/login/cap`，ddddocr 可解）。**没有未授权面。**
- **`/wap/market/list`（w.zmengzhu.com）**：需要 `MZSID` cookie（无 cookie 回 `code:406 请登录!`），有 cookie 回 `{"list":[...],"total":8}` —— 全平台招募市场只有 8 条，无价值。`page`/`limit` 参数不生效（`p`/`offset` 也不生效，恒回同一批）。
- **`/wap/agentsale/order`、`/wap/channel/shoppingMall`**：404。`/wap/info/userShare`、`/wap/info/buy`：`400 不支持的请求方式`（需要 POST 或不同 body）。`/wap/partner/watchright`：`406 appid不能为空`。
- **`.t.zmengzhu.com` / `.dev.zmengzhu.com` 测试环境**：独立空库（用生产账号登 `u.t.zmengzhu.com` 回"手机号不存在"），SPA fallback 吞掉所有路径，无共享数据。
- **Flutter APK（发展圈 fazq）域名提取**：`libapp.so` 里只有 `uoc6j.cn`（已无解析）+ `zegocloud.com`/`myqcloud.com` 等框架域名，无 IM 后端硬编码。

## 7. 定级

| 项 | 级别 | 理由 |
|---|---|---|
| STS 可拿但 List 拒绝 + 路径不可控 + 跨前缀 Get 403 | **低** | 仅自家 prefix，短时效，Resource 精确到 userid |
| 证件桶匿名 Get（已知 key） | 中（信息级） | 完整 URL 一旦泄露即可直读，但无法枚举 |

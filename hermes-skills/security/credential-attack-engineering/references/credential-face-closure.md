# 凭据面封堵验证（密码 / 密保 / 口令哈希）

验收标准是「所有用户的账号密码或密保」时，本文件是**证伪流程**：用可复现的数字证明「接口层根本不吐凭据」，指明唯一剩余路径，而不是无限换接口。

## 1. 先分清三种「没拿到」

| 形态 | 证据 | 结论 |
|---|---|---|
| 不存在 | 递归 mapping + `_count` 双证，字段就没出现过 | 数据不在这个库 |
| 存在但读不到 | 字段存在、路由自作用域、投影被忽略 | 读路径被封，非无数据 |
| 读到了但不是凭据 | 日志有验证码/token/第三方 ID | 只能当情报，不能当口令 |

三者混报会被当成「没认真挖」。每条结论都要挂一个可复现命令。

## 2. 字段扫描：短键与递归

```
password|passwd|pwd|pw|pass|pin|salt|hash|secret|cred|auth|密保|密码|安全问题|answer
```

- 只看顶层 `properties` 会漏嵌套（`context.*`、`metadata.*`）；写递归展开。
- `mapping` 里有字段 ≠ 有数据：命中字段后必须 `_count?q=<field>:*` 复核。
- 空索引也保留 mapping（`payoutorder` 类），别拿 mapping 当有数据。

## 3. 索引名像凭据 ≠ 凭据

先拉 5 条完整 `_source`、逐 key 肉眼读，再下结论。常见名实不符：

- `passport` → 牌桌通行证/入场流水，不是账号表
- `safebox` / `meta_safbox_logs` → 金币保险箱流水（count/gold/source），**不是保险箱 PIN**
- `adminservice` / `admin-log` → 只有 `action` 名，**无请求参数**；后台若没有改密动作，这里就是终点证据
- `userschema` → 游戏档案（uid/昵称/头像/IP/生日/设备/金币）
- `session` → pomelo 会话 ObjectId，不是 JWT

判定永远用文档内容，不用索引名。

## 4. 只读路由全扫 + 三分法定性

把全部只读路由对 2–3 个真实 uid 调一遍，收集返回 key 集合，命中敏感字段后必须三选一：

1. **自作用域**：传他人 uid，返回仍是自己 → 无 IDOR
2. **参数被忽略**：与不传参逐字节一致 → 无投影、无 IDOR
3. **真 IDOR**：返回随参 uid 变化 → 才能写进结论

全扫的产出是那句最有说服力的数：「N 条路由、M 条只读、0 个凭据字段」。

参数投影探测要打的键：`fields / select / projection / _source / include / columns / attrs / expand / detail / full / with / ext`。

## 5. 登录与发码口的分层信封

同一主机上不同端点的信封要求可能不同，**别用一个端点的 400 推断兄弟端点**：

- 明文可打：`mobilelogin` 类收 `{userinfo:{country,telephone,password,partner,telcontry}}`
- 要 AES `enParam` 的：`/authorize/mobile|mobilerest|account` 系列
- `grant` 是**语义字符串**（`bindtelephone` / `authorize`），不是签名；值不对时统一回 `invalid grant`（网关层）→ **不要爆破 grant 值矩阵**，先补信封。
- 发码口回 `{"code":200}` ≠ 回显验证码；假号照发是常态，别据此认为「能读 OTP」。
- 存在性预言机与配额：`409 未注册` / `401 密码错` / `left` 递减 / `407` 连错锁 —— 真号只做 1 次存在性判定，单号累计 ≤5 次（见 SKILL §2e）。
- NoSQL 操作符（`$ne/$gt/$regex/$where`）在「密码由 JS 层字符串比对」的实现上全 401 ⇒ 判死后停手。

## 6. 社交登录不等于凭据（高频假突破）

- 头像 URL `graph.facebook.com/<数字ID>` 里的数字 = FB id / unionid，**不是 accessToken**。
- `/authorize/facebook` 等服务端校验真 token，回 `403 accesstoken error`；unionid 伪造无效 ── 不要把它写成接管路径。
- `GuestLogin` / `wechat` 类入口通常只铸游客号，不做账号查找。

## 7. 签发型接口的强制自检

任何「按 uid / unionid / deviceid 签发 token」的响应：

1. base64 解 JWT payload
2. 比对 `claims.uid` 与输入的 uid
3. 恒为固定游客 uid（如 139400）= 参数被忽略 → **立即撤回「任意账号接管」**

没这一步就宣布接管 = 虚报。同一条也适用于「换 deviceid / 换 unionid」的变体验证。

## 8. 日志里的 token：先离线算 `exp`，再单条重放

- `GET /<idx>/_count?q=token` 先量化池子，再按 `sort=time:desc` 翻页，`_source_includes=<field paths>` 压小单页。
- 解 `exp` 做分布：视界可能长达 2 年，早期 token 可能仍活。
- **状态码区分原因**：网关 `400` = 旧构建签名/格式被拒（不是「不校验过期」）；WS `410 invalid token` = 失效/换密钥；`401` = 鉴权层。
- 每种 cohort 只测 1 枚，别整批重放。
- 跳板/回显链路会截断响应，JSON 解不开时**统计 bad pages**；采样量远低于预期（如 7/3000）是截断假阴性，不是「没有」。

## 9. 收口三条件

同时满足才判「凭据唯一载体是 API 进程内 DB，需主机 RCE」：

1. 全端口无 27017 / 6379 / 3306 / 9200 外口
2. 后台动作枚举里没有改密 / 查密动作
3. 前端 bundle、APK、配置/源码泄露扫描、对象存储列举全空（无连接串）

报告给「N 路由 / M 索引 / X 端口 / Y token」的数字闭环 + 唯一剩余路径，不要写「没找到」。

## 10. 交付口径

- 捞到的第三方 ID / token / 验证码是**情报**，不得称为密码或密保。
- 真实可用的账号材料 = 仍有效的 token + uid↔手机映射；没验证过的一律标置信度。
- 手机号在多数平台的语义就是「密保」（重置凭据）—— 若要按密保交付，需明确标注它是重置通道而非答案。

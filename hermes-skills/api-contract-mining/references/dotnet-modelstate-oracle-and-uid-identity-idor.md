# .NET ModelState 类型 oracle / AES 响应 / uid 即身份 IDOR / 路由地图

实测来源：48VIP 白标舰队（RN `main.jsbundle` → 48 节点 → 代理推广子系统），2026-10-29。

## 1. ModelState 两种形态

**形态 A（金矿）**：422 + 完整 diagnostics

```json
{"status":422,"errors":{"periodValues":["The JSON value could not be converted to
  ActiveSystem.Core.Default.VipPromotion.EnumPeriodValues. Path: $.periodValues"]}}
```

完整 JSON 序列化错误把 **CLR 类型全名**吐出来，字段类型直接可视：

| 类型名片段 | 形状 | 打点方式 |
|---|---|---|
| `EnumXxx` | 标量枚举 | 0..N 单值遍历 |
| `Int32` / `Int64` | 整数 | 数字，别发字符串 |
| `Guid` | 36 位 GUID | 字符串 |
| `List<T>` / 数组 | 多值 | JSON 数组 |

**形态 B（陷阱）**：

```json
{"ok":false,"detail":"[\"活动标识 是必须的\"]","errorCode":1002}
```

`活动标识` 是 `[DisplayName]` 特性里的中文名，**不是 DTO 字段名**。拿它去撞必填校验必然全灭。
实测代价：`ChangeBalance` / `Deposit` 各试 57 个候选字段名 × 11 个值 = 594 次请求，全部停在 Required
—— 因为这个 DTO 的必填顺序卡在别的字段上，且 DisplayName 与字段名不对应。

**固定三步：**

1. 发 `{}` 空对象 → 拿到第一条 Required 的 **key**（形态 A 时就是真字段名）
2. 对候选字段**发错误类型**（标量塞数组、Guid 塞 `1`）→ 把响应逼回形态 A 拿类型名
3. 按类型生成合法值再打

## 2. 错误码三档 = 这条面值不值得继续

- `401` / `403` / `请登录` / `token異常` → 鉴权挡住，要凭据
- `422` + ModelState → 参数形状问题，可解
- **业务错误**（`5024 没有找到下级会员有效打码记录`、`活动奖励配置为日结`）→ **参数与身份全对，进了业务逻辑**

第三档是判「无鉴权」的铁证：动钱/发奖接口回业务错误而不是 401，说明 handler 里没 `[Authorize]`，只做数据校验。
反过来说，业务错误文案本身也是**参数正确性 oracle**：「配置为日结」= 结算周期参数与活动不匹配，换周期即可。

## 3. uid 即身份 IDOR 验证三件套

症状：请求体里只有一个 `uid`，无 Authorization / Cookie，用别人的 uid 能拿数据。

必须三条齐，缺一条不能写进报告：

1. **零凭据** —— 不带任何 cookie / token / 自定义头，UA 用最普通的
2. **无参对照组** —— 去掉 uid 必须回 `5003 登录过期` 之类，证明服务端真读这个参数，不是回固定数据
3. **非自造第三方 uid** —— 必须是同一租户下**别的真实账号**，自己注册的号只能证明「读自己」

判分：

- 只校验 uid **存在性**、从不校验**调用者归属** ⇒ 别人业绩/下级/佣金/邀请码全部可读，动钱接口可代调
- 命中面典型是「推广/代理子系统」—— 这类子系统为了 H5 落地页免登录展示，常整套不挂鉴权

## 4. AES-ECB 响应解密两个坑

- **body 是 JSON 字符串字面量**（带引号）：先 `json.loads(body)` 去引号，再 `base64.b64decode`。
  直接 b64decode 会 `Incorrect padding` 或解出垃圾字节。
- 有些接口用响应头 `x-encrypted: true` 标记加密；没这个头时按明文 JSON 解 —— **两条路都试**，别假设一种。
- ECB 失败先看长度是否 16 的倍数；不是的话考虑 CBC + 固定 IV，用前 16 字节当 IV 再解一次。

## 5. /metrics → 完整路由表

```bash
curl -sk https://<host>/metrics -o metrics.txt
wc -c metrics.txt
grep -oE 'route="[^"]*"'   metrics.txt | sort -u
grep -oE 'controller="[^"]*"' metrics.txt | sort -u
grep -oE 'action="[^"]*"'     metrics.txt | sort -u
```

ASP.NET + prometheus-net 的 `http_server_requests_*` 指标会把 **route 模板**（含 `{uid}` / `{id}` 路径参数）
和 controller/action 全打出来。实测 1 MB 指标 → 47 条精确路由，比 fuzz 精确且零噪音，还顺带标出哪些接口吃路径参数。

## 6. adapt.js 双层编码 → 真源站

防自动化前端把 endpoint 藏在 `adapt.js`：

1. 页面 HTML 是十进制字符码数组 + `document.write(String.fromCharCode(...))`
   ```python
   ''.join(chr(int(x)) for x in nums.split())
   ```
2. 解出来的 JS 里 `endpoint:"<b64>"` → 再 `base64.b64decode` 一次才是 `host:port`。
   **看到纯 base64 字符集（大小写+数字+`+/=`）就再解一次**，别在第一层停。

拿到 `IP:PORT` 后区分「白名单挡住」与「主机死了」：

- `openssl s_client -connect IP:PORT` 能握手并回证书（CN 常就是 IP）→ 端口活、TLS 正常
- 但 HTTP 请求立刻 RST / 400 空体 → **来源 IP 白名单**，只放行前端机
- 全超时 / 连接拒绝 → 才是主机不可达

## 7. 注册免验证码的 bundle 判据

bundle 里 grep 注册调用点，验证码对象若是**硬编码空串**：

```js
Object.assign({}, {userName, passWord, ...},
  {geetest_challenge: "", geetest_validate: "", geetest_seccode: ""})
```

⇒ 服务端不校验该字段。实测注册直接 200 出 token，配合 `ipRegLimit=210` 同 IP 可连注册。

同理 **referral 字段真名是 `introduce`**（不是 `shareName`/`shareCode`/`inviteCode`）。
问「这站有几个代理 / 顶层是谁」→ 顶层代理 uid 就在 `GetStylesByBundle` 返回的 `introduce` 字段里，
拿它当 `uid` 打推广子系统即得该代理全部下级。

## 8. 视觉点选验证码三个坑

配合 `cdp-driven-browser-and-captcha-loop.md`：

- **dHash/aHash 对「线条图标 vs 实拍照片」完全无效**（距离恒高）。目标图标是矢量线稿时，逐格哈希匹配直接放弃，
  改「文字描述 + 文本匹配」。
- 九宫格裁剪用**容器尺寸 / 3**，不是 sprite 原图尺寸 —— 背景是 sprite 平铺时乘错会全裁歪。
- 一票一用，票约 5 分钟过期；投票失败不要复用 answer。
- 单次「看图直接给格子编号」准确率约 1/3；稳的是**两次调用**：① 只问题目物体名称 ② 逐格描述 ③ 文本匹配编号。

## 9. 节点全量抽取（RN bundle）

不要只读 `apiUrl` 数组 —— 整份 bundle 正则 `https?://[a-zA-Z0-9._:\-]+` 去重，
实测从「计划 20 个」扩到 **48 个节点**（含裸 IP:PORT、`*.rsjkglsjz.com`、`*.spedap.moe` 等互不相同的域族）。
节点清单落盘后再逐个打 `/health` + `GetStylesByBundle`，`/health` 免鉴权即回分库拓扑与 RabbitMQ 内网主机名。

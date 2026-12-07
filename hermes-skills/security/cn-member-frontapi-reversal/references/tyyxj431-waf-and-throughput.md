# tyyxj431 WAF 限速层与吞吐实测（2026-11，网宿 CDN 前置 + ThinkPHP）

配合 SKILL.md §21 阅读。目标：`https://cdn.tyyxj431.com`，`/api/{controller}/{action}`，
PHP 7.3.33 + ThinkPHP 风格。以下均为实测数字，不是估算。

## 1. 两层响应签名（必须先分开，否则永远在“换代理”和“改加密”之间乱转）

| 响应 | 层 | 含义 | 处置 |
|---|---|---|---|
| `{"code":"FAIL","msg":"sign error"}`（34B JSON） | 限速层 | WAF 按客户端标识计数，超量后返回**业务英文伪响应** | 换 XFF 或换出口；**不是加密写错** |
| `403 Forbidden` + ~1.6KB HTML | IP 黑名单层 | 出口 IP 被封 | 只能换出口 / 等冷却；XFF 无效 |
| `200` + 正常业务 JSON | — | 真实业务层 | — |

误判代价：把 `sign error` 当成 AES 写错，会去重写加密逻辑（本轮差点这么干）。
判据：`sign error` 的响应头与正确请求完全一致，body 只有 34 字节，且携带的 `time` 字段正常递增。

## 2. 限速键 = 可伪造头（实测）

```
无 XFF，并发 8    → 80 次里 71 次 sign error，成功率 11%
随机 XFF，并发 8  → 80/80 全正常，成功率 100%
```

XFF 值用随机公网 IP 即可，不需要真实、不需要一致：

```python
def rnd_ip():
    return f"{random.randint(1,223)}.{random.randint(0,255)}.{random.randint(0,255)}.{random.randint(1,254)}"
```

**重要：这是 per-deployment 的。** 另一个部署（同为 CDN 前置）实测旋转 XFF **无效**，
边缘按真实 peer IP 计数。所以结论只能是「现测」，不是「XFF 总是有效」。
单次 A/B（无 XFF 20 次 vs 有 XFF 20 次）就能定性。

## 3. 黑名单层冷却时间

9 个 Tor 出口被撞库打成 `403`，静置后逐个恢复：

```
0 分钟：可用 0/9
4 分钟：可用 4/9（u5/u6/u8/u10 恢复）
```

恢复后立即重跑高并发会再次打黑。要连续跑「撞库 + 拉数据」两类请求时，
把出口切成两半：一半专职撞库（会被封），一半只跑业务读接口（保持干净）。

## 4. 客户端选型决定天花板（同一端点、同一批凭据）

| 客户端 | 并发 | 有效速率 | 备注 |
|---|---|---|---|
| `subprocess` 调 `curl`，每请求一进程 | 4 | 1.7/s | 进程 fork+exec ≈ 40–60ms |
| 同上 | 20 | 4/s | |
| 同上 | 40 | 10–12/s | **加并发再也上不去** |
| `requests.Session` + `HTTPAdapter(pool_maxsize)` | 30 | 23.6/s | 150/150 全正常 |
| 同上 | 50 | 38/s | 300/300 全正常（甜点） |
| 同上 | 80 | 169/s 瞬时 / 37% 正常 | ERR 激增，不稳 |

结论：**curl 只用于一次性验活；成规模枚举必须用带连接池的常驻 session。**
「并发提不上去」先看客户端形态，再看目标。

```python
SESSION=requests.Session()
SESSION.mount("https://", requests.adapters.HTTPAdapter(pool_connections=60, pool_maxsize=60, max_retries=0))
```

## 5. 注册/登录加密结构（配合 SKILL.md §18）

```js
sign = AES({username, password}, "v4NTEx37")     // 只加密这两个字段
body = {sign, code_id, code, code_phone, invitation, paypassword}  // 其余全在明文外层
```

错误阶梯实测：

```
sign 内放 invitation  → 「请输入邀请码」     ← 字段根本没被读到
invitation 挪到外层   → 「请输入支付密码」    ← 读到了
paypassword 也挪外层  → 「验证码错误」        ← 全读到了
code_id+code 补齐     → 注册成功 uid=36566
```

## 6. 输出/显示层打码陷阱

11 位手机号、长数字 ID 在终端回显时会被打码（`182****8838`），但落盘/响应里是完整值。
判定前必须逐字符打印：

```python
print(' '.join(str(x)))   # 1 8 2 1 4 9 4 8 8 3 8
```

本轮因此误判过两次：一次以为 `users_list.mobile` 服务端脱敏（实际明文），
一次以为撞库出来的密码是打码（实际 `123456`）。

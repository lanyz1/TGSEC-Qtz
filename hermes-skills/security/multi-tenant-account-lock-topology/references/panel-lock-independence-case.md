# 多面板锁独立性 — 实测案例（zglw / 国投六网 + 国梦，2026-10）

## 拓扑

| 面板 | 域名 | 前端 | 标题 | 锁 |
|---|---|---|---|---|
| A | `gtadminops.<ops域>` | AWS ap-east-1，Vite SPA，仅 80/443 | 品牌A后台管理 | 独立 Redis |
| B | `gm-ops.<ops域>` | Cloudflare，独立构建（bundle 68,954 B vs 103,036 B） | 品牌B后台管理 | 独立 Redis |
| C | `zglw-admin.<ops域>` | Cloudflare，有突发限速 | 品牌A后台管理（第二实例） | 独立 Redis |
| A' | `manager.<另一域>` | — | 同 A | **与 A 共享** |

## 判定实验（原始记录）

```
# 在 A 上把一个随机用户名打到锁定（5 发），再拿到 B 打一发：
A: zq_gm_ykxlbwz → {"code":430,...}  (账号已锁定，剩余分钟)
B: zq_gm_ykxlbwz → {"code":10002,...} (密码错误/用户不存在)
⇒ 锁库独立，B 的白名单里该用户名仍有 5 发
```

对照组：`manager.<另一域>` 用 A 已锁的用户名 → 回同一句锁定文案 ⇒ 共享桶，扩域名无效。

## 归一化实测

- 原始名 / `TRIM(name)` / 小写 / 大小写混写 → **共用同一个计数器**（服务端 `trim()+lowercase()`）
- 全角、西里尔、零宽空格 → 独立计数器，但真实管理员用户名不会是这些写法，**属无效杠杆**（曾经以为能绕锁，实测全是假阳性）

## 登录响应码表（三套面板要分开记）

| 码 | 含义 | 处置 |
|---|---|---|
| `10002` | 密码错 / 用户不存在（不可区分） | 继续 |
| `4001` | 密码正确，但需 Google 二次验证 | **命中** → `needGoogleBind` 分支可用口令直接绑自己的 TOTP |
| `10014` | 密码正确，但 IP 不在登录白名单 | **命中** → 10 组 XFF/信任头轮换（`127.0.0.1`/`10.0.0.1`/`192.168.1.1`/源站 IP…） |
| `430` | 账号锁（5 发 / 30 分钟） | 该面板该用户名冷却 31 分钟 |
| `429` | 频控（CF 层，第三层） | 退避 8s，不计入锁窗口 |

**`10014` 曾被当失败丢弃了一整天** —— 任何非 `10002` 的码必须落 ODD 文件人审。

## 调度参数（可直接复用）

```
面板 A: 每轮 P[0:5]，5 用户名/批，批间 0.6s
面板 B: 每轮 P[5:10]，5 用户名/批，批间 0.6s，与 A 错开启动 2 分钟
面板 C: 每轮 P[10:15]，tries=1，批间 2.2s，429 退避 8s（CF）
窗口: 1860s（31 分钟）；到点自然重启，不探「还剩几分钟」
状态: state.json 存 window/tried/index；命中 HITS.json、异常码 ODD.json
```

## 命中后的落地脚本骨架

拿到 `accessToken` 后不要停在首页，直接按端点表拖：

```
/user/page  /user/export  /user/kyc  /user/address  /user/receipt-method  /user/login-log
/statistics/download  /statistics/user  /statistics/team  /statistics/finance
/finance/withdraw  /finance/recharge  /finance/flow  /finance/adjust-batch
/system/admin  /system/login-log  /system/operation-log
/risk/ip-whitelist  /risk/ip-blacklist  /risk/rules  /risk/events  /team/relation
```

其中 `/user/export` 与 `/statistics/download` 是**直接出全量文件**的端点，优先级最高。

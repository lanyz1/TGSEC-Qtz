---
name: encrypted-api-gate-ladder
aliases: ["加密接口怎么一层层往下拆", "API加密拦住怎么往下走", "接口全是密文从哪破", "加密网关怎么一步步过"]
description: Use when an encrypted API refuses — triage the gate. 口语：怎么一层层往下拆
---

# 加密 API 的闸门阶梯（先判层，再改代码）

对着一个「请求体加密 + 地区锁 + 防重放」的 API 反复失败时，绝大多数时间浪费在
**用错误的假设去改正确的东西**。本卡给一条固定的判层阶梯：每层都有独立的指纹和独立的廉价修法，
逐层下探，绝不跨层猜。

配套：`webapp-api-crypto-reverse`（怎么破加密算法本身）、`spa-request-contract-extraction`
（怎么从 bundle 抠契约）。本卡负责的是**破完加密之后为什么还是不通**。

---

## 一、五层阶梯（自上而下，命中即停）

- **L0 出口地区**：`403` + `Content-Type: 444` + 正文 `Restricted Area: Do Not Enter`；
  或 `400 The current <ip> is not within the requested range.` / `403 … outside the supported regions.`
  → 换 CN/HK 住宅或机房出口，且**只对受限的那一面换**。
- **L1 防重放**：`409 Replay request rejected`；`400 Invalid request timestamp`；
  `601 Request timestamp expired` → **一个 Session 绑死一条出口 IP**，整轮认证走同一条；
  `timestamp` 用**数字毫秒**。
- **L2 信封**：`400 请求解密失败` / `Invalid encrypted request` / 框架默认错误页
  → 换 RSA 常量（bundle 里可能有第二把）、校 padding 与 body 形态。
- **L3 票**：明文 `401 认证失败，无法访问系统资源` / `请登录后操作`
  → 补 `Authorization-Front: Bearer <jwt>` 或框架自己的头名。
- **L4 业务参数**：`500 参数错误` / `验证码` / `设备号不能为空` / `邀请码错误`
  → 逐字段加参（**错误文案就是字段名清单**）。

**铁律：HTTP 状态码不承载分层信息。** 200 里既能装 L3 的 401、也能装成功；判读永远以
**解密后的业务码 + msg 文案**为准。

---

## 二、必须先做的两个判别（省掉一半工时）

### 2.1 地区锁可能只锁 HTML，不锁 API
同一域名实测：
- `/` → `403 Restricted Area: Do Not Enter`（`Content-Type: 444`、`Ws-Action: com`、
  `x-req-id: …_PS-SEA-…` —— 网宿/自建 CDN 拦截页）
- `/front-api/system/config/appVersion` → **200 正常 JSON**

**开局必须分别探根路径和一个已知 API 路径**，否则会把「站点已死」当结论。
反向同样成立：换海外出口打 API 一样 444 ⇒ 出口 IP 仍是前提，不能因为「API 通了」就以为不需要代理。

正确探针 = 一个**未授权的、返回极小的已知端点**（版本号/配置类），它同时验证
「出口可用 + API 存活 + 信封未改」三件事。每轮换出口后先打它，别拿 login 当探针。

### 2.2 409 全站爆发 = 你自己的出口在抖
`Replay request rejected` 是**按源 IP（+会话）**去重。把「每请求随机换代理」当最佳实践，
会让 login / register 全部 409，症状看起来像站点整体风控或封号，于是白跑几小时换号换站。

正确姿势：
```python
px = pick_working_proxy()          # 先用小端点验证过
s  = requests.Session()
s.proxies = {"http": px, "https": px}   # 整轮不变
# getCode → OCR → login → 业务，全程同一个 s
```
换出口只在**整轮之间**换。同一轮里换 = 自杀。
`timestamp` 传字符串→`Invalid request timestamp`；传未来值超窗口→`Request timestamp expired`
—— 这两个文案可反过来**测窗口大小**，别当参数错。

---

## 三、加密 bundle 的入口动作：先解字符串表

Vite + `javascript-obfuscator` 的目标，`grep '/api/'` 只能捞到主路径，**拿不到参数名和密钥**。
先用 `scripts/deob_vite_obfuscator.py` 把 `_0x32a9(0xNNN)` 还原成明文，再谈协议。

三个必坑：
1. **IIFE 必须一起搬**：`function a9_0x49d0(){…}` 后面紧跟
   `(function(a,b){…}(a9_0x49d0,0x2efec));` 会 `push(shift())` 轮转数组；只 copy 数组函数
   ⇒ 索引整体错位，dump 全是垃圾。提取 IIFE 要用 `rfind('(function(', 0, 匹配点)` 往前找开括号，
   不能只截 `}(arr,0x…));`。
2. **同一 bundle 里可能有多套字符串表**（`a9_*` / `a38_*` / `a52_*`），每个 chunk 自带一套，
   要对**每个 chunk 单独**跑。
3. **别名是一层**：`const _0x58c5e9=a9_0x32a9`，真实调用长成 `_0x58c5e9(0x21c)`。
   只替换 `a9_0x32a9(0x…)` 一个都换不掉 —— 必须先把所有 `= a9_0x32a9` 的别名收集齐。

---

## 四、信封的两种形态（RSA 用在哪）

- **单向**：只有请求要 RSA 包 key。
- **双向**：响应头出现同名 `encrypt-key`，且带 `Access-Control-Expose-Headers: encrypt-key`
  ⇒ 响应体是密文，**RSA 那一半用的是 bundle 里硬编码的私钥**（不是公钥）。流程：
  `响应头 encrypt-key → RSA 私钥解密 → base64 → 32B AES key → AES-ECB 解 body`。

**bundle 里第一个 RSA 常量未必是现役公钥**：一个包里同时存在 1024-bit 私钥
(`MIICdwIBADANBgkqhkiG9w0BAQEFAASCAmEwggJd…`) 和另一把 `MIGf…` SPKI 公钥，只有
`setPublicKey()` 实参那把能用。拿它加密后若仍是 L2（`请求解密失败`），**换另一把**，
不要回头怀疑 AES 模式/填充。

### 4b. 第三种：X-XL 握手信封（Expo / 国梦资产类，2026-11）

指纹：请求头带 `X-XL-*` 一族（握手 ticket / 时间戳 / 签名），body 是 AES 密文而非裸 JSON。

典型流水：
1. 从前端 entry/chunk 抠 **RSA 公钥 + AES 模式 + HMAC 密钥材料**（常散在多个 chunk，不要只扫主 entry）
2. 客户端先 RSA 包一层会话 key → 服务端回 ticket
3. 业务请求 = AES-CBC（或同类）包 body + HMAC 签名头；时间窗紧，时钟漂移直接 L1
4. 验收：health/home 类未授权小端点 200 明文业务码，再上 register

与 §4 双向 `encrypt-key` 的差别：这里握手是**显式多步**，不是「每个响应头自带 encrypt-key」。
实现时把握手+加解密收成一个 `Client` 类（session 级 ticket），禁止每请求重握手除非服务端踢票。

案例与字段级笔记：`references/guomeng-xxl-handshake.md`。

---

## 五、协议正确的唯一验收：注册 → 登录 → 读回自己那条库记录

「拿到 200」不算通。验收标准是闭环：
1. `register` 用目标自己的业务字段把号建出来（字段名从 L4 报错文案里一个个补齐，
   常见顺序：手机号 → 图形码+uuid → 邀请码 → 登录密码 → 支付密码 → deviceNo）；
2. `login` 拿到 JWT；
3. `memberInfo` 类接口返回**数据库原始行**（自增/雪花 id、registerIp、inviteCode、状态枚举）。

这三步跑通 = 协议、信封、票、参数面全部对齐，之后所有越权/注入测试才有意义。
**这也是交差时唯一硬的"账号确实在库里"证据**，比任何截图都强。

---

## 六、常见误判清单

- 把 409 当封号 / 当参数错 → 先看是不是自己每请求换出口（§2.2）。
- 只探根路径就判「站已死」→ 去探一个已知 API（§2.1）。
- 加密通了仍 400 → 先换 RSA 常量，再怀疑算法（§4）。
- 明文 401 就以为 token 格式错 → 先确认 token 是否已过期（同类站点常 2h），重登一次再判。
- 把「上传失败 / 配置缺失」当上传洞不存在 → 这类站点 OSS 常未配，失败文案是后端异常而非鉴权拒绝。

---

## 支持文件
- `scripts/deob_vite_obfuscator.py` — obfuscator.io/Vite 字符串表 dumper + 就地替换（实战验证）
- `references/2026-11-dzzznr-cn-subsidy-scam.md` — 完整案例：五层闸门逐层踩坑、
  AES-ECB + `encrypt-key` 双向信封、注册字段清单、同库多白标、FastAdmin `?s=` 绕过、
  CDN 报错 `HostId` 泄真桶名
- `references/guomeng-xxl-handshake.md` — Expo/国梦 X-XL RSA 握手 + AES 信封 + HMAC 签名、
  注册直吐 JWT、登录 500 时的 token 路径

---

## 脚本清单

本卡自带 1 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `deob_vite_obfuscator.py` | obfuscator.io (javascript-obfuscator) + Vite bundle deobfuscator. |

```bash
cd /root/.hermes/skills/security/encrypted-api-gate-ladder/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```

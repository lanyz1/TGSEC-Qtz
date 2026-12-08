---
name: app-layer-ip-gate-bypass
aliases: ["提示地区不支持怎么绕", "XFF改一下能不能过", "返回业务码说ip不对", "只有国内ip能用怎么绕"]
description: "Use when a CN API rejects with a business geo-code."
version: 1.0.0
tags: [xff, geo-block, ip-gate, signed-session, cn-platform, business-code]
---

# 应用层 IP 门：门型判别 + XFF 直通 + 会话绑 IP

同一个「当前 IP 不可用」可能来自两层完全不同的东西：

- **中间件/网关层静态白名单**：nginx/CF 页、空回、连接重置；判的是 socket IP，任何头都无效 → 只能换出口。
- **应用层地理/区域门**：返回自家业务 code + 人话（`{"code":20021,"message":"当前网络暂不可访问"}`）；应用自己取客户端 IP，**经常直接信 `X-Forwarded-For`** → 一个头就打穿。

判错层 = 白烧代理池；判对层 = 一行 header。

## 何时用

- 拒绝体是业务 JSON（带自家 `code`/`message`），不是 nginx/CF/WAF 页
- 带「暂不可访问 / 当前网络 / 地区限制 / 请联系客服」字样
- 同一后端在别的域名/边缘上行为不同
- 站点配了「握手 + AES 信封 + 签名」的 secure session（该系几乎必然绑 IP）

不适用：真正的静态白名单（`10014 当前 IP（x）不在后台访问白名单内` 这类回显 socket IP 的）——那种换出口，见 `admin-ip-allowlist-triage` / `trusted-ip-header`。

## 第 1 步：一头一测，看哪个头能翻

```bash
curl -s -X POST https://api.example/api/client/app/health -d '{}'                  # 基线：业务拒绝
curl -s -X POST https://api.example/api/client/app/health -d '{}' \
     -H 'X-Forwarded-For: 223.5.5.5'                                                # 200
```

逐个试 `X-Forwarded-For` / `X-Real-IP` / `CF-IPCountry` / `X-Client-IP` / `True-Client-IP` / `Client-IP`，只换一个。判定：只有某个头把业务 code 翻成 200 ⇒ 应用只读那一个头（实测多为 XFF，取**第一个值**，`1.1.1.1, 223.5.5.5` 也放行；任意 CN 段都行）。

## 第 2 步（坑）：会话绑 XFF

打穿地理门后立刻会遇到：

```
{"code":20015,"message":"安全请求头缺少会话、时间戳、随机数、请求标识或签名"}
```

在「握手 + AES 信封 + 签名」的 secure API 上，**session 绑定握手时的 XFF**。握手一个 IP、后续换另一个 → 全量 20015，长得像签名算法写错，实际是 IP 变了。

正确姿势：

- 每 worker **固定一个 XFF**，同一值贯穿 handshake 与整个会话；
- 批量扫描按 worker 分 IP（N worker = N 个固定 XFF），**绝不每请求随机**；
- 会话过期只用同一 XFF 重新 handshake，不顺手换 IP。

吞吐实测：固定 XFF 后 55–70 req/s（12–16 线程）；每请求随机 XFF 会 100% 空转到 20015，一轮 77k 次全废，靠 code 分布才发现。

## 第 3 步：验证与取证

- 同一路径「无头 / 有头」成对请求，保存两份原始响应（code + message + 时间戳）。
- 换 3 个不同 CN 段重复一次，排除单 IP 巧合。
- 若目标另有静态白名单路径，记录其回显 IP：回显是你的真出口 ⇒ 那层不吃头，别混为一谈。

## Pitfalls

- 把业务 code 当 WAF 拦截页 → 直接换代理池，白烧一轮。
- 每请求随机 XFF：签名会话全 20015，误判成「签名算法逆错了」回头重写加密层。
- 用 `Authorization: Bearer` 打只认 `token` 头的自研网关 → `header must have token`，误判路由不存在。
- 伪造头 + 源站直连：源站可能另有一层静态白名单，回显 socket IP 时不要再试头。

## 支持文件

- `scripts/xff_gate_probe.py` — 一头一测的探针骨架（基线 vs 逐头差分，输出 code/message 变化）。

---

## 脚本清单

本卡自带 1 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `xff_gate_probe.py` | XFF 门型探针：先打基线，再逐头试，打印 code/message 差分。 |

```bash
cd /root/.hermes/skills/security/app-layer-ip-gate-bypass/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```

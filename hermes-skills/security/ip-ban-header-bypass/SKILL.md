---
name: ip-ban-header-bypass
aliases: ["同一个站只有我502", "XFF伪造能不能过", "加个真实IP头试试", "别人能访问我502"]
description: Use when a target 502s only you; try IP-forgery headers. 口语：同一个站只有我这边返回502
version: 1.0.0
tags: [pentest, egress, waf, cdn, ban, headers, triage]
---

# IP 封禁用转发头绕过（免费、无限速、无需代理）

适用：目标对你的出口回 `502` / `000` / 连接重置 / 统一 403，而你无法判断是「站点挂了」还是「只封了你」。

**核心事实：不同部署把 IP 判定交给不同的转发头，而且互相不通。** 同一族两个盘实测结论完全相反——
所以**必须八个头全打**，不能凭上一个目标的经验跳过一个。

这个动作排在任何代理/Tor/住宅池轮换**之前**：8 个请求 vs 几小时的筛代理。

## 一、五分钟决策树

```
请求回 502/000/reset
  │
  ├─ 用第三方节点看同一 URL（check-host.net/check-http?host=<url>）
  │    ├─ 全球节点也 502  → 目标真挂，等恢复，别浪费时间
  │    └─ 全球 200 只有你不行 → 是封你，往下
  │
  └─ 八个头各打一次（每头带同一个公网 IP 值，如 1.1.1.1）
       ├─ 某个头 → 200   ⇒ 命中，用它，每发换随机四段 IP
       └─ 全 502         ⇒ 不是头的问题，转 egress-rotation-and-ban-hygiene
```

## 二、八个头（逐个打，不要一次全塞）

```
X-Forwarded-For
X-Real-IP
Client-IP
True-Client-IP
CF-Connecting-IP
X-Client-IP
X-Originating-IP
Forwarded
```

判据只有一个：**`502` / 连接重置 → `200` 的那一个就是本地有效头**。
一次只带一个头；同时带八个会被多数实现取最左或直接拒绝，读不出结论。

脚本：`scripts/probe_ip_headers.py <url> [期望特征串]` —— 一次打完八个头并打印对照表。

## 三、两次实测结论相反（可复用的硬数据）

| 目标族 | 生效的头 | 其余 |
|---|---|---|
| 2026-11 习大公会族 | **`X-Forwarded-For`** | 全 `locked:true` |
| 2026-11 gm.474521 / 国民经济族 | **`True-Client-IP`** | `X-Forwarded-For` / `X-Real-IP` / `Client-IP` 全 502 |

**结论不可跨目标复用。** 不要写「这个头的顺序」当定论，只写「八个都要打」。

## 四、命中之后

1. 每发换一个随机四段 IP（`%d.%d.%d.%d`，每段 1-254），服务端看到的是新客户端。
2. **注册/登录的 30 秒 IP 限速一并消失** —— 因为这个限速键的是它以为的客户端 IP，不是你真实出口。
3. **token 可以跨伪造 IP 重用**（服务端认 token 不认 IP）。这点和真隧道出口相反：真隧道下 token 常绑 IP，换节点就 `登录已失效`。
4. 速率从「代理 8s/请求」回到「直连 0.1s/请求」，全量枚举/字典才有意义。

## 五、它不解决什么（别把命中当万能）

- **不解 WAF 内容规则**：`.env`、`think\app`、SQL 关键字的 403 照旧。头只影响 IP 维度。
- **不解账号桶限速**：`Too many login attempts`、按账号锁 5 次那种，换 IP 无效。
- **不解地域墙**：按国家/ASN 拦的，伪造头通常无效（服务端用的是真实 geo 库）。
- **不能拿来做内网提权**：`127.0.0.1` / `10.*` / `192.168.*` 做值不涨权限，部分实现里还会被直接 403。只用公网段（`1.1.1.1`、`8.8.8.8`、`114.114.114.114`）。

## 六、坑

- **只有 `200` 算命中，别把 `403` / `404` 算进去**：某些头会让 WAF 换一个错误页，看起来「有变化」，但会话并没拿到。判据是拿到预期业务体（JSON / 已知长度）。
- **先拿一个已知能通的 URL 做对照**：如果连纯静态首页都 502，可能真的断网/CDN 挂了，不是封禁。
- **不要把命中记成「目标无防护」**：这是绕过了一层 IP 判定，业务层 authz 一点没动。
- **伪造头只在目标信任它时才有效**：正规大厂 CDN 会覆盖/清洗这些头；命中往往出现在小厂高防（自研 CDN、ESA 前置的自建站）。

## 七、与其他卡的关系

- 头全失败 → `egress-rotation-and-ban-hygiene`（隧道/Tor/住宅池、出口预算、token 绑 IP）
- 拿到会话后要判管理面 → `admin-plane-access-matrix`（只交 true/false 表）
- 首分钟后要跑全量分诊 → `site-triage-fast`

---

## 脚本清单

本卡自带 1 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `probe_ip_headers.py` | 逐个探测 IP 伪造头，找出本地有效的那一个。 |

```bash
cd /root/.hermes/skills/security/ip-ban-header-bypass/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```

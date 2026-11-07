---
name: site-triage-fast
description: "Use when 拿到一个新站点要最快变成可打攻击面：3 分钟固定流水线（DNS/端口/HTTP/TLS/指纹/WAF/路径/登录口/JS）。"
version: 1.0.0
tags: [recon, triage, fast, attack-surface, fingerprint, decision-tree, one-shot]
---

# 站点快速分诊：3 分钟把「一个域名」变成「可打清单」

拿到一个目标，**第一分钟决定后面三小时往哪打**。本卡给一条固定流水线 + 一张判据表，
不追求全量，只追求**最快找到那条能进的路**。

与相邻卡的分工：

| 卡 | 管什么 |
|---|---|
| **本卡 `site-triage-fast`** | **正向最快**：从域名到「栈 + 面 + 下一步」 |
| `host-reachability-verification` | 结论**可信度**：探测是否撒谎、假阳性、filtered 怎么说 |
| `recon-negative-validation` | **假阴性**：0 命中时先证伪探针 |
| `attack-surface-recon` | 全量测绘：子域枚举、空间测绘、深度爬取 |

**顺序**：本卡先跑（3 分钟出结论）→ 有方向了再上全量测绘 → 结论可疑时回查后两张。

## 一、一条命令

```bash
python3 scripts/site_triage.py <target> [--deep] [--out DIR]

# 例
python3 scripts/site_triage.py example.com          # 24s，常规
python3 scripts/site_triage.py 1.2.3.4:8080 --deep  # 全端口，约 4-6 分钟
```

输出 `<out>/report.md`（人读）+ `raw/`（原始响应取证）。

实测耗时：**23-34s**（25 个端口 + 35 条路径 + 10 个登录口 + JS 提取，并发 25）。

## 二、流水线（每步的时间预算）

| 阶段 | 做什么 | 预算 | 产出/判据 |
|---|---|---|---|
| S1 | DNS A/AAAA/CNAME/NS + **泛解析对照** | 3s | CNAME 链 = 源站/第三方线索 |
| S2 | 25 个高频端口 + **代答对照** | 10s | 见 §三 三态判定 |
| S3 | HTTP 探测（http/https 都试，含跳转落地） | 8s | 状态码 + 长度 + 标题 + Server |
| S4 | TLS 证书 CN/SAN/issuer/ALPN | 3s | **SAN 是兄弟资产金矿** |
| S5 | 指纹（header + body 正则 + favicon md5） | 5s | 栈决定了走哪套 1day |
| S6 | WAF/CDN 判定 | 1s | 有 CDN → 先找源站，别硬打 |
| S7 | 35 条敏感路径 + **404 基线** | 15s | `.git`/`.env`/actuator 命中即游戏结束 |
| S8 | 10 个登录口 | 8s | 有密码框 = 弱口令面 |
| S9 | 首页 JS → 提 `/api/` 路径 | 10s | **比目录爆破精准十倍** |
| S10 | 汇总 + 按收益排序的下一步 | 1s | |

## 三、端口三态判定（本卡最重要的一条）

**TCP connect 成功 ≠ 端口有服务。** 本机实测同一个域名：

```
example.com:8080 → connect 成功，发数据零回包 → 假 open（中间层 SYN 代答）
example.com:8443 → connect 成功，TLS 握手成功拿证书 → 真服务（CF 的备用 HTTPS 端口）
```

**只看 connect 完全分不出这两个。** 所以必须分三态：

| 状态 | 判据 | 能不能当资产 |
|---|---|---|
| `open` | connect 成功 **且**（收到 banner / TLS 握手成功 / HTTP 回包） | ✅ 能 |
| `synack-only` | connect 成功 **但发数据零回包** | ❌ 中间层代答 |
| `closed` | 收到 RST | 主机活着，端口没服务 |
| `filtered` | 零响应 | 防火墙 DROP |

**必做对照**：同时探两个几乎不可能开放的高位端口（49151/60123）。它们也「连得上」⇒
**本次所有 synack-only 作废**，出口在代答。脚本已内置，报告里会写明「对照组不通 ⇒ 出口诚实」。

> 高防 IP 更狠：任意端口 SYN-ACK（历史案例 `43.159.x`）。那种情况下整个端口扫描结论作废，
> 只能靠应用层响应判活。

## 四、判据表：看到什么走哪条路

### 4.1 敏感路径命中 → 直接跳对应打法

| 命中 | 下一步 | 为什么值钱 |
|---|---|---|
| `/.git/config` | `git-dumper` 拉全量重建源码 | **源码里挖密钥比黑盒快 10 倍** |
| `/.env` | 直读 DB/Redis/云 AK → 连库 | 一次拿到底层 |
| `/actuator/env`、`/actuator/heapdump` | heapdump 抽 JWT/DB 口令 | 见 `spring-boot-actuator-pentest` |
| `/druid/index.html` | Druid 会话/URI 监控 | 免登录看全站 SQL |
| `/swagger-ui.html`、`/v3/api-docs` | 拉全量 API → 逐条测未授权 | 攻击面一次摊开 |
| `/phpinfo.php` | 绝对路径 + `disable_functions` + 扩展 | 配 LFI/上传打 |
| `/backup.zip`、`/db.sql` | 下载解包找源码/配置 | 常含历史版本口令 |
| `/server-status`、`/nginx_status` | 反代拓扑 + 内网后端 | 直接看到 upstream |

### 4.2 指纹 → 1day 路线

| 栈 | 路线 |
|---|---|
| ThinkPHP / Laravel | `thinkphp-*` / `laravel-pentest`，先试 `/index.php?s=` RCE 面 |
| 若依 RuoYi / 芋道 | `ruoyi-*`，先试 druid 弱口令 + `/prod-api/` 未授权 |
| FastAdmin / ThinkPHP 代付 | `fastadmin-*`，`/api/demo/*` 未授权是常客 |
| Spring Boot | `/actuator` 全枚举；`spring-boot-actuator-pentest` |
| WordPress | `wp-json/wp/v2/users` 枚举 + `xmlrpc.php` 爆破 |
| Discuz / DedeCMS / PHPCMS | 老洞库直接查版本 |
| Vue/React SPA | **别扫目录**，去 bundle 里挖 API（S9 已做） |
| Swagger / GraphQL | 攻击面已公开，直接测 authz |

### 4.3 网络层信号

| 信号 | 含义 | 动作 |
|---|---|---|
| 前置 Cloudflare/Akamai/阿里云 WAF | 打的是边缘不是源站 | 先查源站：CNAME 链、证书历史、favicon hash 反查 |
| 证书 SAN 有多个域名 | 同一套基础设施 | **逐个快速分诊**，兄弟站常有一个更软 |
| 非标端口 3306/6379/27017/9200 开 | 数据库/缓存直连 | 免认证概率高，直接连 |
| 80 与 443 指纹不同 | 两个不同的后端 | 分别打，别只打一个 |
| 随机路径返回 200 | 软 404 | 路径结论必须按 body 指纹去重 |

## 五、四个必须知道的坑（都实测过）

### 5.1 `verify_mode=CERT_NONE` 时 `getpeercert()` 返回空

Python `ssl` 在 `CERT_NONE` 下 `getpeercert()` 返回 `{}`，不是 `None` —— 于是「TLS 握手成功但拿不到 CN/SAN」，
看起来像目标没证书。**必须 `getpeercert(binary_form=True)` 拿 DER，再用 `cryptography` 解析。**

### 5.2 `dig` 默认连 `127.0.0.53`（systemd-resolved）会超时

容器/精简系统上 systemd-resolved 常不监听。**必须显式 `@223.5.5.5` / `@8.8.8.8` + `+time=3 +tries=1`**。
否则报告里会出现 `;; communications error ... timed out` 被当成「没有 CNAME」。

### 5.3 软 404 让路径扫描全变假阳性

反代/SPA 对任意路径回 200。**先打一个随机路径做基线**，所有命中按 `len` 与基线比、按 body 指纹去重。
脚本已内置 `paths_baseline`。

### 5.4 `banner` 里的裸 `\r\n` 会打断 markdown 表格

清洗后再入表：`re.sub(r"\s+", " ", banner)`。这个小坑会让整份报告排版崩掉。

## 六、什么时候用 `--deep`

| 场景 | 用不用 |
|---|---|
| 常规开局 | 不用，25 个端口够覆盖 95% |
| 前面 25 个端口全 filtered，但 HTTP 有响应 | 用，端口可能全非标 |
| 已经确认目标有内网暴露面 | 用，配 nmap 更细 |
| 就想快速看一眼前台 | 不用 |

`--deep` 跑 1-9999，约 4-6 分钟。**超过 10 分钟没结果说明该换目标或换出口**，不是继续等。

## 七、和全量测绘的衔接

分诊出方向后，按信号分流：

- 有 CDN → `cdn-origin-tracing` / `cf-hidden-origin-tracing`
- 是 SPA → `spa-api-discovery` / `spa-js-api-mapping`
- 有登录口 → `auth-brute`（先 10-20 个默认口令）或业务逻辑卡
- 有 API 面 → `api-authz-idor-testing`
- 是已知产品 → `1day-nuclei-kit` + `vuln_find`

**不要**在分诊阶段做子域枚举/全端口/大字典 —— 那是全量测绘的活，会把 3 分钟变成 3 小时。

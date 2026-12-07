---
name: cn-geo-gated-platform-access
aliases: ["管理接口只让国内访问", "IP被限制了怎么进", "挂个国内节点再打", "海外IP打不开后台"]
description: "Use when a CN platform geo- or IP-blocks its admin API."
version: 1.0.0
tags: [cn, geo-block, ip-allowlist, waf, domain-rotation, admin-api, invite-code, apk-bait]
---

# CN 地区/白名单封锁的平台访问

资金盘/白标盘的站点和管理 API 常用两类墙：**地区封锁**（非 CN IP 直连 403/断连）和**静态 IP 白名单**（`您的 IP: x 已被禁止访问`）。本卡给穿过这两类墙的固定顺序：先换 CN 出口 → 再挖域名池 → 再按边缘分诊管理门。

## 何时用

- H5/会员站本机直连 403 或 `Empty reply from server`，而 CN 手机能正常打开。
- 管理 API（`/api/admin/*`）在一个域名上回 `您的 IP 已被禁止访问`，但登录/配置路由确实存在。
- 前端 bundle 里出现 `*-domain.json`、`oss-`/`s3.` 之类域名清单。
- 下载落地页给的 APK 装不上或明显是空壳。

## 第 1 步：先拿 CN 出口

```bash
curl -sS -m 20 "https://api.proxyscrape.com/v2/?request=getproxies&protocol=http&country=CN&timeout=5000" -o cn.txt
```

逐个测根路径 + 移动 UA，判定必须是 **200 且正文是真实页面**（几千字节以上的 HTML/JSON），WAF 拦截页/空回一律丢。

- 免费 CN 代理存活率低，通常 10 个里 1 个可用；死了就重拉列表，不要原地重试同一个。
- **头伪造不解决问题**：`X-Forwarded-For` / `X-Real-IP` / `Client-IP` / `CF-Connecting-IP` 对静态白名单中间件全部无效（它取 socket IP），整组试一遍即可收手，换出口才是解。
- 之后的全部请求（页面、JS、API、登录）都走这个出口；该 IP 被列入黑名单（所有请求统一 403）就立刻换。

## 第 2 步：从前端挖域名池

管理 API 打不进时，第一优先不是字典，是**域名轮换池**。前端主包和 api chunk 常有公开的域名清单：

- `https://<oss>.oss-cn-*/*-domain.json`、`https://<bucket>.s3.*.amazonaws.com/*-domain.json`（公开可读，无需鉴权）
- 形如 `["https://h5-a.com","https://h5-b.com","https://api-a.com","http://1.2.3.4:45678"]` 的全量清单

对池里每个 entry 打同一探针（`/api/ping` 回 `pong` = 同一后端），再打管理路由。**同一个后端在不同边缘上挂的中间件不同，必须逐边缘测，不能因为一个边缘 403 就判定整面封死。** 免费 CDN 前置的镜像域（`api.<随机串>.com`）和应用看到的是 CDN 出口而非你的 IP，经常直通后端——这是本类目标最稳的一刀。裸 IP:端口常是同一套 API 的直连端口，同样测。

具体提取命令见 `references/cn-egress-and-pool-probes.md`。

## 第 3 步：按边缘分诊管理门（判据三态）

同一 `/api/admin/...` 在不同入口的响应就说明那一层是什么：

| 响应 | 结论 | 动作 |
|---|---|---|
| `{"status_code":403,"message":"您的 IP: x 已被禁止访问"}` | 静态白名单边缘 | 换池里其他边缘 |
| `{"status_code":401,"message":"请先登录"}` | 后端真身，仅缺 token | **就是这里，开始打登录** |
| `405 The GET method is not supported for route ...` | 路由存在、方法不对，且方法检查在 IP 中间件之前 | 错误方法枚举整张管理路由表 |
| `404`（Laravel 错误页或 nginx 页） | 路由不存在 | 换名字/换方法 |

- **路由存在性 oracle**：白名单未过时，对候选路径发**错误方法**（GET 打 POST-only 路由），405 会直接把路由 URI 和允许方法打出来。凭这张表先画全管理 API 清单，再挑能回 401 的边缘。
- 405 报错体是 Laravel 风格时，说明是 PHP/Laravel 后端；管理路由命名可沿 Laravel 惯例扩展枚举。

## 第 4 步：登录契约与封禁预算（实测规律）

空 body / 逐字段逼出契约；用户名本身就是 oracle：

```
{"username":"admin","password":"x"}  → "账号已被锁定，请联系管理员解锁"   # 账号存在且被锁
{"username":"admin2",...}              → "账号或密码错误"                # 不存在或密码错
```

- **每出口 IP 约 5 次机会**：第 5 次左右翻成 `登录失败次数过多，IP: x 已临时封禁`，之后连未登录接口也统一 403 黑名单。先想清楚再发，别拿免费探针把 IP 烧掉。
- 账号锁是独立机制（`账号已被锁定`），可能长期不解除；看到它就改打内容面/会员面，不要继续硬撞。
- 真要爆破只能上**住宅/轮换代理池**（每 IP ≤5 次），脚本里把「锁/IP 封」与「密码错」分开计数，前者不算覆盖。

## 第 5 步：注册口契约（会员侧）

本类站注册普遍是**实名 + 邀请码**双硬门，校验顺序固定：

1. `name + id_card` 先过实名库（`姓名与身份证号不匹配` = 实名错；换真实匹配对后该错误消失）。
2. 图形码（4 位数字常见）：`ddddocr` **默认模型**读得准；`beta=True` 会把 0 读成 o，别用。
3. `invite_code`：必须是**真实存在的用户码**（share 链接 `?code=` 里那个）。种子码（888888/100000/666666/123456 等）全 `邀请码无效`，码空间未知——**不要规划爆破**；码来自推广群分享链接或客服发放。
4. 频控：连发即 `请求过于频繁`；约 6 秒间隔可稳定推进，提速只能换出口。

注册 chunk 里能直接读到提交体字段名（`name/phone/id_card/password/invite_code/captcha_key/captcha_code`），比猜快一个数量级。卡已注册的死循环时，先取公开配置（公告/客服/官方群链接），推广群里就有码。

## 第 6 步：下载链与诱饵 APK 判别

落地页/加固壳分发的 APK 会**按 IP 地理围栏**：非 CN 出口拿到的是诱饵包。三判据全中即判 bait，不要浪费小时级逆向：

- **无签名**：`unzip -l` 的 `META-INF/` 里没有 `.RSA/.SF`（安卓根本装不上）。
- **载荷是纯随机**：大 asset（如 `assets/xx/upgst`）熵 = 8.0，且壳代码要读的配置资产（`assets/apg/apg.cfg`、`apg/ab/*.bin`）一个都不存在。
- **假配置/假日志**：`assets/backup/config_*.json` 写伪造 AES-256-GCM 元数据，`trace_*.log` 里写死假 key。

真实载荷的加固壳通常是「壳 dex 读 cfg（XOR mask）+ AES/CBC 解密 + 原生 `ep5_decrypt`(JNI, key 运行时派生)」；静态解包性价比低，优先拿 CN 真包（手机下载）或动态抓包。

## 交付口径

用户要「管理面访问确认」时给三件套，不要散文：

1. 管理 API 清单（按边缘分组：白名单边缘 / 直通边缘，附存在性判据）。
2. 登录契约 + 用户名 oracle 实测（哪些用户名存在/锁定/密码错）。
3. L0–L9 分层链，末行写 **断点在 Lx，缺什么**（典型：`断点在 L4：静态 IP 白名单；直通边缘已到 401，缺 admin 凭据；admin 账号处于锁定`）。

报告区分「接口可达 / 有权限 / 已生效」，不要把 401 写成拿到数据。

## 支持文件

- `references/cn-egress-and-pool-probes.md` — 代理拉取/验活、asset 与 domain.json 提取、路由 oracle 脚本骨架、bait 判据脚本。

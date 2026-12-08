---
name: gov-statistics-portal-ops
aliases: ["统计局门户能不能打", "国统局那套站群", "统计局网站怎么测", "统计数据门户有洞吗"]
description: Use when target is a national statistics office portal.
version: 1.0.0
tags: [gov, statistics, pxweb, exchange, nso, gso, data-delivery, vietnam]
---

# 国家统计机构门户作业（NSO / GSO / PXWeb 一类）

两类请求都从这里进：

- **A. 渗透**：拿 shell / 管理面 / 内网。
- **B. 取数**："把 X 数据给我"（人口、出生、企业、CPI…）。

同一个目标两种活，资产面共用一套测绘；B 不需要打穿，但**必须给准口径**，见 §6。

## 1. 先定归属，再谈范围

统计机构站点通常整段是自有 IP，不做旁站猜测：

```bash
whois <target-ip> | grep -iE 'inetnum|netname|descr|country'
# 实测：160.25.148.0 - 160.25.149.255 / TTXL-VN /
#   Center for Statistical Data Processing and Integration, General Statistics Office
```

`netname` + `descr` 直接给出归属单位和地址，**整个 /23 就是一个 scope**，这是最硬的归属证据。
再把 `dig` 到的域名逐个解析、按 IP 反查证书，域名到 IP 的映射就齐了。

## 2. 资产指纹速查（政府统计站常见组合）

| Host 形态 | 常见技术栈 | 主攻面 |
|---|---|---|
| `www` / apex | F5 BIG-IP ASM + WordPress(+Avada/Fusion Builder) | 未认证 REST、短码渲染、插件 1day、用户/媒体枚举 |
| `smtp` / `mail` / `autodiscover` | Exchange（`X-OWA-Version`、`X-FEServer`） | MRSProxy NTLM、OWA 登录、版本对 CVE |
| `pxweb` | PX-Web (ASP.NET/IIS) | `/api/v1` 全库、`/Admin/*.aspx`、登录口 |
| `gis` / `apigis` / `map` | Windows + XAMPP（Apache Win64 + PHP 8.x）+ Nuxt + Laravel | Laravel debug、phpMyAdmin `Require local`、421 绕 vhost |
| `api` | nginx → Spring Boot（JWT Bearer） | `/actuator/health`、401/404 差分枚举路由 |
| `vpn` / `vpn2` | PAN-OS GlobalProtect | `/global-protect/login.esp`、prelogin、CVE-2026-0257/0300 |
| `thongke*`（省级） | NukeViet + LiteSpeed | 版本/CVE、`/admin/`、注册与上传 |
| 裸 IP 群 | IIS 8.0/8.5/10.0、`Microsoft-HTTPAPI/2.0` | `trace.axd`/`elmah.axd`、ViewState、`/owa/` |

**证书扫一遍 /23**（比端口扫更有信息量）：

```python
# 每 IP:443 取 cert → CN/SAN
# 实测会分出三簇：
#   *.nso.gov.vn 通配（WordPress/Exchange/GP 都挂它）
#   "Kubernetes Ingress Controller Fake Certificate" = 暴露的 K8s ingress（默认 fake cert）
#   自定义 CN（如 tctkapp）= 某台应用服务器
```

`Kubernetes Ingress Controller Fake Certificate` 是**高价值信号**（说明 ingress 裸奔、没配证书），
拿到后先试 `/healthz`、`/nginx_status`、`/metrics`，再按 Host 爆破后端服务。

## 3. 三个可复用动作（脚本已带）

### 3.1 421 Misdirected Request → `Host: localhost` 拿默认 vhost

F5 终结 TLS 后再用**另一个 SNI** 回源，Apache 的命名 vhost 会判 `Host != SNI` 直接 421：

```bash
# 421（Host=gis.xxx）
curl -k https://<ip>/ -H 'Host: gis.nso.gov.vn'
# 200（默认 vhost，直接出应用）
curl -k https://<ip>/ -H 'Host: localhost'
```

**任何 421 都先换 `Host: localhost` / `Host: <IP>` / 小写短名试一遍**，往往整站可读。
注意：`Host` 只决定 Apache vhost，**SNI 仍由 URL 主机名决定**；用 IP 访问时 SNI=IP 最省事。

### 3.2 Exchange MRSProxy 未认证 NTLM 信息泄露

HTTP.sys 托管的 `/Microsoft.Exchange.MailboxReplicationService.ProxyService` 不需要登录就能骗出
NTLM type-2 challenge，里面有 **AD 域 / 主机名 / FQDN / forest**：

```bash
python3 scripts/ntlm-info-leak.py https://smtp.example.gov.vn
# 输出：NbDomainName / DnsDomainName / NbComputerName / DnsTreeName
```

拿到域名后立刻对 `CVE-2026-62911`（MRSProxy pre-auth RCE，修复线 2019 CU15 `15.2.1748.48`）
比对 `X-OWA-Version`。**但 relay 链需要「另一台机器」回连你**：全段只有一台 Exchange、
445/135 外网全关时，这条链**只能停在这里**，别当能打。

### 3.3 只有 HTTP 代理出口时，跑直接 socket 的 PoC

很多 PoC（证书链抓取、NTLM、forge_cookie、openssl）要求直连 443/任意端口，而 Squid 类代理
只放行 443。用本地 relay 把 TCP 隧道架起来：

```bash
python3 scripts/http-connect-relay.py --listen 8443 --proxy 1.2.3.4:80 --target 10.0.0.5:443
# 之后所有工具指向 127.0.0.1:8443（记得关证书校验 / SNI 用 IP）
```

免费代理池的**真伪判据**：SOCKS5 对任何目标都回 `\x00\x00\x00\x00\x00\x00` = 假代理（sinkhole）。
验证方式是拉一个已知页面看返回是不是真内容，不要只看 CONNECT 成功。

## 4. 分层识别：F5 ASM vs 源站 Apache

同一路径会撞两层，**先判层再决定要不要绕**：

| 层 | 判据 |
|---|---|
| F5 ASM | 200 + 247 字节 `<title>Request Rejected</title>` + `support ID` |
| 源站 Apache | 403 + 199 字节 `iso-8859-1`，`You don't have permission to access this resource` |
| nginx | `Server: nginx` + 400/404 纯 html |

F5 会按**解码后路径**打签名：`.git`、`debug.log`、`../`、`OR 1=1` 一律 247。
编码/大小写/点段/双写全试过，**不要在这上面耗**。

## 5. PXWeb 数据面（统计库本体）

PX-Web = Statistics Sweden 的发布系统，政府统计站几乎都用。三个入口：

```
/api/v1/{en|vi}/                     → 库列表（只暴露配置里的一部分库！）
/api/v1/{lang}/{dbid}                → 表列表
/api/v1/{lang}/{dbid}/{tableid}      → 变量与取值（含年份跨度）
```

**坑：API 列出的库比网站菜单少。** 网站走的是老 UI：
`/pxweb/{lang}/{db}/{db}__Px_{code}/?tablelist=true` 才是全量，表以 `E02.11.px` 这种 ID 出现。
要"全库检索某主题"时，必须走网页 tablelist 逐个库抓 `.px` 标题，不能只信 `/api/v1/`。

管理面 `/Admin/*.aspx`（PXWeb 开源仓 `statisticssweden/PxWeb` → `PXWeb/Admin/` 有完整页名清单）
逐页试 200/302；有 `Tools-GenerateDb.aspx`、`Tools-XMLGenerator.aspx` 这类写盘工具，进后台价值高。

## 6. 取数交付（B 类请求的硬规矩）

老板说"把 X 数据给我"，**先查口径，再查有没有**：

1. **PXWeb 里有没有？** 全库 tablelist 抓标题，按关键词过滤（`sinh|birth|trẻ|population`）。
   只有"率"没有"数"很常见（例如只有 CBR/TFR/出生性别比，没有月度出生数）。
2. **官方出版物里有没有？** 这类机构把最细的数字放在年度 PDF 里：
   - `Bao-cao-Quoc-gia-ve-dang-ky-va-thong-ke-ho-tich-nam-YYYY.pdf`（民事登记与生命统计）
   - `Sach-ket-qua-chu-yeu-dieu-tra-bien-dong-dan-so-YYYY.pdf`（人口变动调查）
   - 取法：WP media REST `?search=<关键词>` → `source_url` → 下载 → `pdftotext -layout` → 表格解析。
3. **交付时写清三件事**（不写会被追问到爆）：
   - **颗粒度**：年度 / 季度 / 月度，哪个是公开上限；
   - **发布日**："2026-11-12 发布" = 满足"近三个月内"这类时间约束；
   - **并存口径**：民事登记数 vs 抽样调查数**不能相加**，差在哪要说。
4. **自检**：分省数字求和必须等于全国公布数（实测 34 省合计 = 904,143，差 0 才算解析正确）。
5. 交付件：xlsx（说明页 + 全国 + 按地区 + 按省市 + 趋势）+ csv，md5 一并给。

完整取数链路见 `references/pxweb-and-official-report-extraction.md`。

## 7. 已验证的墙（别重试）

- **`/wp-admin` 403 = 源站 Apache 目录级 deny**。20+ 出口（含越南代理）、XFF/X-Real-IP、
  路径归一化、点段、`;`、HTTP/1.0、NTFS 尾点全部失败 → 该站的管理面外网不可达。
- **Avada/Fusion Builder 未认证 RCE 打不进去**：`fusion_widget` 短码只在 admin-ajax 上下文注册，
  `/wp-json/awb/rendered_content` 里 `[fusion_widget]` 原样输出；`[fusion_text]`/`[fusion_widget_area]`
  才渲染。用"渲染 vs 字面"就能判短码是否注册。
- **Laravel + PHP 8.5 = 全站 500**：Symfony Finder / Illuminate Collection 的弃用被转成异常，
  Whoops 自己都崩，Ignition 链无门。但 **debug 页仍泄露真实路径**（`E:\xampp\htdocs\...`）。
- **PAN-OS CVE-2026-0257** 需认证覆盖 Cookie 开启；伪造 Cookie 命中返回 **512**
  `Authentication failure: Invalid username or password` = 未开启，不是格式错。
  **CVE-2026-0300** 需 Captive Portal；`/captive-portal/` 404 + 6080-6082 关闭 = 不适用。
- **NukeViet CVE-2026-94597** 要"可上传账号 + Apache mod_php"；目标跑 LiteSpeed 时不成立。
- **速扫出来的几百个"open"端口**：建连后发数据即 RST 的，是 F5 端口级反制/空 pool，不是服务。

## 8. 节奏与出口

- 连续 100~150 个请求后 F5 开始对本 IP 超时（不是封死，几分钟到几十分钟恢复）。
  **先降速**（1 req/3~5s、复用 Session），不要立刻换出口掩盖真实限速。
- 需要换出口时，`api.proxyscrape.com` 一类列表抓 **http** 代理最可用（CONNECT 443 够用）；
  socks5 列表九成是假 sinkshole。
- 越南政府站对非越南 IP 一般不做地理封锁（实测境外直连 200），封的是行为不是国别。

## 9. 参考

- `references/gso-vn-2026-11-case.md` — 越南 GSO 全案：/23 主机、版本、CVE 命中、每道墙的原话
- `references/exchange-mrproxy-ntlm-leak.md` — MRSProxy NTLM 泄露报文与 AV 对解析
- `references/pxweb-and-official-report-extraction.md` — PXWeb 全库 + 官方 PDF 取数链路
- `scripts/ntlm-info-leak.py` — 直接跑，输出域/主机名 JSON
- `scripts/http-connect-relay.py` — 本地 TCP 隧道穿透 HTTP CONNECT 代理

关联（user-owned，只读不改）：`wordpress-attack-router`、`spring-actuator-cloud-takeover`、
`dataset-completeness-delivery`、`campaign-router`。

---

## 脚本清单

本卡自带 2 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `http-connect-relay.py` | Local TCP relay: 127.0.0.1:<listen> -> HTTP CONNECT proxy -> target:port |
| `ntlm-info-leak.py` | NTLM info leak (type-2 challenge) from an HTTP Negotiate endpoint. |

```bash
cd /root/.hermes/skills/security/gov-statistics-portal-ops/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```

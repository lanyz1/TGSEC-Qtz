---
name: infra-daemon-vuln-matrix
aliases: ["Grafana弱口令进去了", "Prometheus未授权读", "FTP匿名能进吗", "Kafka没认证能连"]
description: "Use when 打 FTP/GitLab/Prometheus/Grafana/n8n/OpenLiteSpeed/Tomcat/Kafka/PG 等基础服务：40 条 SSRF、未授权、ACL 绕过、写文件。"
---

# 基础设施守护进程 漏洞矩阵（39 条，abraxas 2026-10 批次）

## 一句话
同一批来源（`github.com/abraxas`，2026-10-23 后推送）里的 39 个独立漏洞，按产品聚成一张矩阵。每条都有 PoC + README（Class / Reach / 精确版本 / 源码定位）。

## 清单
| 仓 | 级别 | 可达 | 类型 | 要点 |
|---|---|---|---|---|
| `Pwnbox` | - | - | - | Privacy focused NixOS pentesting environment with a customizable desktop and security tools. |
| `bitwarden-cipher-create-acl` | High | IDOR | plant decryptable vault items into collections the caller cannot write |  |
| `element-fragment-guest` | High | Remote | Session | fragment guest creds wipe a real session before whoami |
| `element-ics-javascript` | High | Remote | XSS | Univention ICS navigation.json link becomes a javascript: menu href |
| `element-vector-drive-letter` | High | Local | File | vector: protocol reads Windows files outside the asar jail |
| `gitlab-gitaly-fetch-ssrf` | - | - | - | GitLab - High - Gitaly fetch omits resolved_address |
| `gitlab-gitea-import-ssrf` | High | Gitea HTTPS import SSRF | UrlBlocker pin drop |  |
| `gitlab-webhook-0net-ssrf` | - | - | - | GitLab - High - webhook 0.0.0.0/8 SSRF |
| `grafana-gitsync-dns-rebind` | High | Remote | SSRF | Git Sync URLValidator is admission-only DNS |
| `grafana-signup-invite-join` | High | Remote | Invite join | SignUpStep2 joins pending org invites without the code |
| `hashcat` | - | - | - | World's fastest and most advanced password recovery utility |
| `hyperswitch-payout-confirm-secret` | Hyperswitch | High 7.5 | Unauthenticated POST /payouts/{payout_id}/confirm | Unauthorized payout amount raise |
| `hyperswitch-unsigned-webhook` | Hyperswitch | High 7.5 | Unauthenticated POST /webhooks/{merchant_id}/worldpayxml | Payment bypass (unsigned connector webhook) |
| `kafka-connect-filestream-win` | High | Windows FileStream classpath leftover | unauth file read/write |  |
| `lago-invite-ato` | Lago | Critical 9.6 | Authenticated POST /graphql | Cross-organization account takeover |
| `lago-stripe-invoice-idor` | Lago v1.53.0 | Stripe one-time webhook Invoice.find_by unscoped | Cross-org payment bypass |  |
| `lighttpd-win32-dotdot-space` | High | Remote | Path | native Win32 GET /..%20/ reads outside document-root |
| `n8n-databricks-path-join` | n8n | High 8.6 | Unauthenticated POST /webhook/dbx-space | Credential leak on Databricks tenant |
| `n8n-function-vm2` | n8n | High 8.8 | Authenticated POST /rest/workflows | Host RCE (Hidden Function vm2) |
| `openlitespeed-dup-cookie-litespeed-role` | High | Remote | Privilege leftover | HTTP/1 duplicate Cookie skips litespeed_role 403; lsphp still gets HTTP_COOKIE |
| `openlitespeed-h3-mtls-verifycontext` | High | Remote | mTLS skip | HTTP/3 skips Host-vs-SNI bind |
| `php-oom-longjmp` | Critical | Remote | OOM longjmp | CVE-2026-109618 PHP2Shell. Unauth chunked multipart hits memory_limit before app code on Apache mod_php. Lab v |
| `php-stale-global-uaf` | Critical | Remote | UAF | CVE-2026-109619 PHP2Shell. Same-worker fatal backtrace then INI diagnostic on Apache mod_php. Lab vs 8.5.12. A |
| `postgres-basebackup-symlink` | High | Remote | File write | pg_basebackup follows absolute tar symlink leftover of CVE-2026-6475 |
| `proftpd-rewrite-utf8trans` | High | Remote | Crash | RewriteMap int:utf8trans BSS overflow |
| `proftpd-sftp-copy-file-write` | High | Remote | Privilege leftover / File write | SFTP copy-file skips dest WRITE |
| `proftpd-site-copy-dest-follow` | High | Remote | Privilege leftover / File write | SITE COPY dest follows symlink |
| `prometheus-bearer-redirect` | High | Remote | Credential leak | remote_write google_iam/azuread forwards Bearer on cross-host 3xx |
| `prometheus-unix-socket-dial` | High | Remote | SSRF | http_sd __unix_socket__ unsanitized Dial leftover of UDS scrape |
| `signal-server-dropwizard-admin` | High | Remote | Privilege leftover | unauth Dropwizard admin :8081 |
| `sonic-gnmi-noauth` | SONiC gNMI f13a08e | empty UserAuth fail-open | unauthenticated gNMI Set / gNOI write |  |
| `tomcat-rewrite-ns-loop` | High | Remote | DoS | RewriteValve [NS] worker pin |
| `uptime-kuma-setup-toctou` | Uptime Kuma | High 7.4 | Unauthenticated SOCKET.IO setup | Account takeover (hidden second admin, then disableAuth) |
| `vaultwarden-ip-header-spoof` | - | - | - | Vaultwarden 1.37.3 default X-Real-IP trusted-local bypasses login rate limits on Docker NAT |
| `veneficus` | - | - | - | Super elite end-to-end implant 0day. Full kill-chain. Exploit, escalate, pivot, poison, persistence. |
| `veneficus-implant-public` | - | - | - | Spicy malware 0day. Full kill-chain malware: exploit, pivot, c2, persistence. Rust converted to pseudo-code -  |
| `vsftpd-cmds-denied-alias` | High | Remote | Privilege leftover | cmds_denied misses RFC aliases (XRMD) |
| `vsftpd-deny-file-brace-child` | High | Remote | Privilege leftover | brace deny_file misses .private/secret |
| `vsftpd-ssl-data-any-ticket` | High | Remote | Privilege leftover | FTPS data accepts any resumed ticket |

## 逐条要点（原文摘录）
### `element-fragment-guest`
  - **Class:** Session destruction
  - **Reach:** Remote
### `element-ics-javascript`
  - **Class:** XSS
  - **Reach:** Remote
### `element-vector-drive-letter`
  - **Class:** File read
  - **Reach:** Local
### `grafana-gitsync-dns-rebind`
  - **Class:** SSRF
  - **Reach:** Remote
### `grafana-signup-invite-join`
  - **Class:** Privilege leftover
  - **Reach:** Remote
### `kafka-connect-filestream-win`
  - **Class:** File write / unauth file read-write (Windows CLASSPATH leftover)
  - **Reach:** Remote
### `lighttpd-win32-dotdot-space`
  - **Class:** File read
  - **Reach:** Remote
### `openlitespeed-dup-cookie-litespeed-role`
  - **Class:** Privilege leftover
  - **Reach:** Remote
### `openlitespeed-h3-mtls-verifycontext`
  - **Class:** Privilege leftover
  - **Reach:** Remote
### `php-oom-longjmp`
  - **Class:** OOM longjmp / request-startup abort
  - **Reach:** Remote
### `php-stale-global-uaf`
  - **Class:** UAF / Crash
  - **Reach:** Remote
### `postgres-basebackup-symlink`
  - **Class:** File write
  - **Reach:** Remote
### `proftpd-rewrite-utf8trans`
  - **Class:** Crash
  - **Reach:** Remote
### `proftpd-sftp-copy-file-write`
  - **Class:** Privilege leftover / File write
  - **Reach:** Remote
### `proftpd-site-copy-dest-follow`
  - **Class:** Privilege leftover / File write
  - **Reach:** Remote
### `prometheus-bearer-redirect`
  - **Class:** Credential leak
  - **Reach:** Remote
### `prometheus-unix-socket-dial`
  - **Class:** SSRF
  - **Reach:** Remote
### `signal-server-dropwizard-admin`
  - **Class:** Privilege leftover
  - **Reach:** Remote
### `tomcat-rewrite-ns-loop`
  - **Class:** DoS
  - **Reach:** Remote
### `vsftpd-cmds-denied-alias`
  - **Class:** Privilege leftover
  - **Reach:** Remote
### `vsftpd-deny-file-brace-child`
  - **Class:** Privilege leftover
  - **Reach:** Remote
### `vsftpd-ssl-data-any-ticket`
  - **Class:** Privilege leftover
  - **Reach:** Remote

## 怎么用
1. 先确认组件与版本（这批洞多数绑定精确小版本）。
2. 取原文：`curl -sL https://raw.githubusercontent.com/abraxas/<仓名>/main/README.md`。
3. `Remote` 先打，`Local`/`Authenticated` 留到有 shell 或低权账号之后。
4. 与既有专门卡（`gitlab-*`、`prometheus`/`monitoring-plane-unauth-recon`、`grafana`、`ftp` 相关）重叠时以专门卡流程为主，本卡补 2026-10 新洞。

## 2026-11 追加：MQTT / .NET / Rust 运行时（NuGet + Rust，60 天窗口）

`references/2026-11-mqtt-dotnet-rust-critical.md` — 7 条 CVSS≥9.0，`vuln_find` 只有模糊命中，无一条有打法卡。四条重点：

- **Moquette MQTT broker（9.6，CVE-2026-85724，修 0.18.1）** —— **默认允许匿名客户端连入**，五个预认证问题：① `%c`/`%u` 展开时不校验通配符，clientId 填 `+` 或 `#` 就把 ACL 变成 `sensor/+/data` → 跨租户订阅；② clientId 含 `#` 触发 `Topic.match` NPE 打挂会话线程（`Topic.java:173`）；③ `PostOffice.publishWill()` 不做 canWrite 检查 → Last-Will 可发到任意 topic 含 `$SYS/#`；④ H2 durable 队列命名撞 `sensor_meta` → 跨会话损坏；⑤ 认证类加载失败回落 `PermitAll`/`AcceptAll` → fail-open
- **Microsoft QUIC（9.8，CWE-122）** —— 构造的 **IPv6 QUIC 包**打 HTTP/3 路径堆溢出，无需认证/交互。影响 Windows 上的 .NET 8/9/10/11，修 `2.5.11-ci.159417053`
- **Wasmtime Cranelift ×2（9.9，修 36.0.19）** —— aarch64 后端跳转目标算错 + bit-packing 静默溢出 → 沙箱逃逸。打点：嵌 Wasmtime 的服务（插件系统、边缘计算、FaaS）
- **ASP.NET Core ×2（9.4 / 9.1）** —— Security Feature Bypass，修 8.0.32 / 11.0.0-rc.2；历史上这类多为 DataProtection key 隔离失效或 antiforgery 校验绕过

**口径**：rubygems 在 GHSA 里 30/60 天都是 0 条 —— Ruby 漏洞走 `rubygems.org` + `api.osv.dev`，别查 GHSA。

## 2026-11 追加：JVM / Ruby 生态 OSV 全量批（90 条，GHSA 盲区）

`references/java-ruby-2026-11-osv-critical.md` — **GHSA 对 maven/rubygems 覆盖稀疏**（maven 30 天 critical 仅 2 条且 `cvss=null`，rubygems 全 0）。
改走 **OSV 全量本地过滤**后 60 天拿到 maven 82 + rubygems 8 = **90 条**，88 条是 GHSA 批次没有的。

四条带完整 PoC：
1. **OpenC3 COSMOS RCE 9.9**（CVE-2026-77602）—— 卫星地面站，`targets_modified/` 配置当代码执行；
   ERB / GENERIC conversion / script suite 三条链，**任何认证用户**可达（开源版 authorize 只验 token）。
2. **OGNL 反射绕过**（修 3.4.13）—— `Class.getMethods()` + `Method.invoke()` 当代理，见 ssti 卡。
3. **A2A Java SDK fail-open 7.5** —— `InMemoryTaskStore()` 默认 `authorizationProvider=null`，未授权读任意任务（含消息历史/artifacts）。
4. **jackson-databind `Comparable` 白名单绕过 + `Path` 无 scheme 白名单** —— gadget 链少了过滤层 + 直接 SSRF/文件读。

其他高地：http4s 13 个（**CL.TE/TE.CL/TE.TE/TE.0 四种走私** + H2 五处无界 + CookieJar 跨源泄露）、
async-http-client 15 条凭据泄露、Keycloak 6 条（见 jwt-attacks）、Kestra 未授权 actuator + Pebble SSRF、
Central Dogma 硬编码 ZK 密钥、Netty SNI 分片绕过、MariaDB Connector/J 恶意服务器打客户端。

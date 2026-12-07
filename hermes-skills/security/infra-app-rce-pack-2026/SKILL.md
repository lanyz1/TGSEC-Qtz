---
name: infra-app-rce-pack-2026
aliases: ["中间件未授权RCE", "运维面没认证能打", "Tomcat后台传war", "打中间件拿shell"]
description: "Use when 打中间件/运维面未认证 RCE。"
version: 1.0.0
tags: [infra-app-rce-pack, cve, poc, 2026, cve-2025-55752, cve-2026-29146, cve-2017-13215, cve-2026-20253, cve-2026-23918-poc, cve-2026-40701, cve-2026-44825, analysis, tomcat, rewritevalve, apache, encryptinterceptor, af_alg, defense, framework, splunk, rce, postgresql, nginx, rift, solr, scanner]
---

# 基础设施应用 RCE 补偿包

Tomcat/Jenkins/GitLab/Redis/K8s 等中间件与运维面 RCE。共 **7** 条，最高 CVSS 3.1。

> 每条给出：CVE / 真产品 / 机制 / 触发点 / PoC 绝对路径。目录名是历史批次桶，**不可信**。

| CVE | 产品/标题 | CVSS | 机制 |
|---|---|---|---|
| `CVE-2025-55752` | Analysis    (Tomcat RewriteValve 路径遍历) | 3.1 | RCE |
| `CVE-2026-29146` | Apache Tomcat EncryptInterceptor 绕过漏洞复现 | 3.1 | RCE |
| `CVE-2017-13215` | AF_ALG Defense Framework | ? | RCE |
| `CVE-2026-20253` | Splunk 未授权 RCE（PostgreSQL Sidecar Service） | ? | RCE |
| `CVE-2026-23918-POC` | (未抽出标题) | ? | RCE |
| `CVE-2026-40701` | NGINX Rift | ? | RCE |
| `CVE-2026-44825` | Apache Solr Scanner | ? | RCE |

## 逐条明细

### CVE-2025-55752 — Analysis    (Tomcat RewriteValve 路径遍历)

- CVSS: **3.1** ｜ 类型: `RCE` ｜ 落仓桶: `tomcat`
- PoC 目录: `/root/TGSEC-Qtzuu/domains/0day-exploits/tomcat/CVE-2025-55752`
- 机制: - 根因: RewriteValve 处理 URL 的顺序错误 — 先规范化、后解码; `..%2f`(及 `%2e%2e%2f`)编码序列可绕过安全检测, 访问 `/WEB-INF/` 等受保护目录。CVSS v3.1 7.5, CWE-22。 - 受影响版本(源 README 表格): | 系列 | 受影响 | 已修复 | |---|---|---| | 11.x | 11.0.0-M1 ~ 11.0.10 | 11.0.11+ | | 10.1.x | 10.1.0-M1 ~ 10.1.44 | 10.1.45+ | | 9.0.x | 9.0.0-M11 ~ 9.0.108 | 9.0.109+ | | 8.5.x | 8.5.6 ~ 8.5.

```
http://localhost:8080/rewrite/..%2fWEB-INF/web.xml
```

### CVE-2026-29146 — Apache Tomcat EncryptInterceptor 绕过漏洞复现

- CVSS: **3.1** ｜ 类型: `RCE` ｜ 落仓桶: `tomcat`
- PoC 目录: `/root/TGSEC-Qtzuu/domains/0day-exploits/tomcat/CVE-2026-29146`
- 机制: | 属性 | 详情 | |---|---| | CVE 编号 | CVE-2026-34486 | | 严重程度 | Important / High（CVSS 3.1: 7.5） | | 漏洞类型 | CWE-311 敏感数据缺失加密 / CWE-807 不可信输入约束 | | 受影响版本 | Apache Tomcat 9.0.116 / 10.1.53 / 11.0.20 | | 修复版本 | Apache Tomcat 9.0.117 / 10.1.54 / 11.0.21 | | 根因 | `EncryptInterceptor.messageReceived()` 中 `super.messageReceived(msg)` 被移到 try
- 触发点: `/com.sun.crypto.provider.CipherCore.doFinal`

```
# CVE-2026-34486 Apache Tomcat EncryptInterceptor 绕过漏洞复现

## 一、漏洞概述

| 属性 | 详情 |
|---|---|
| CVE 编号 | CVE-2026-34486 |
| 严重程度 | Important / High（CVSS 3.1: 7.5） |
| 漏洞类型 | CWE-311 敏感数据缺失加密 / CWE-807 不可信输入约束 |
| 受影响版本 | Apache Tomcat 9.0.116 / 10.1.53 / 11.0.20 |
| 修复版本 | Apache Tomcat 9.0.117 / 10.1.54 / 11.0.21 |
| 根因 | `EncryptInterceptor.messageReceived()` 中 `super.messageReceived(msg)` 被移到 try-catch 块外部 |

### 漏洞根
```

### CVE-2017-13215 — AF_ALG Defense Framework

- CVSS: **?** ｜ 类型: `RCE` ｜ 落仓桶: `apache`
- PoC 目录: `/root/TGSEC-Qtzuu/domains/0day-exploits/apache/CVE-2017-13215`
- 机制: [![CI](https://github.com/example/af-alg-defense/actions/workflows/ci.yml/badge.svg)](./.github/workflows/ci.yml) [![License](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](./LICENSE)
- 触发点: `//github.com/example/af-alg-defense/actions/workflows/ci.yml/badge.svg`

```
## Components

### 1. Runtime observability — eBPF tracer

`ebpf/af_alg_tracer.py` attaches a `kprobe` to `security_socket_create`.
The probe filters on `family == 38` at the BPF program level so the
verifier prunes unrelated socket creations and the per-event overhead
stays in nanoseconds. It emits one JSON record per attempt:
```

### CVE-2026-20253 — Splunk 未授权 RCE（PostgreSQL Sidecar Service）

- CVSS: **?** ｜ 类型: `RCE` ｜ 落仓桶: `splunk`
- PoC 目录: `/root/TGSEC-Qtzuu/domains/0day-exploits/splunk/CVE-2026-20253`
- 机制: - **英文名:** Splunk Pre-Auth RCE via PostgreSQL Sidecar - **产品:** Splunk Enterprise - **CWE:** CWE-306 关键功能缺认证 → RCE - **CVSS:** 未标注 - **受影响:** Splunk Enterprise 10.2.3（vulnerable）；10.2.4 已修 - **修复版本:** 10.2.4+ - **攻击向量:** `/v1/postgres/recovery/backup` 端点未授权可达 - **影响:** 未授权 RCE - **前置条件:** Splunk 安装了 PostgreSQL Sidecar Service

```
python3 watchTowr-vs-Splunk-CVE-2026-20253.py -H http://vulnerable.splunk.lab:8000 -r en-US
```

### CVE-2026-23918-POC — (未抽出标题)

- CVSS: **?** ｜ 类型: `RCE` ｜ 落仓桶: `apache`
- PoC 目录: `/root/TGSEC-Qtzuu/domains/0day-exploits/apache/CVE-2026-23918-POC`  **[目录不存在]**

### CVE-2026-40701 — NGINX Rift

- CVSS: **?** ｜ 类型: `RCE` ｜ 落仓桶: `nginx`
- PoC 目录: `/root/TGSEC-Qtzuu/domains/0day-exploits/nginx/CVE-2026-40701`
- 机制: RCE Proof of concept for **CVE-2026-42945**, a critical heap buffer overflow in NGINX's `ngx_http_rewrite_module` introduced in 2008. The bug enables unauthenticated remote code execution against servers using `rewrite` and `set` directives.

### CVE-2026-44825 — Apache Solr Scanner

- CVSS: **?** ｜ 类型: `RCE` ｜ 落仓桶: `apache-solr`
- PoC 目录: `/root/TGSEC-Qtzuu/domains/0day-exploits/apache-solr/CVE-2026-44825`
- 机制: This repository contains a Go-based scanner for detecting and testing Apache Solr instances that may be affected by CVE-2026-44825, related to Velocity Template Remote Code Execution (RCE) conditions.

```
This will produce the binary named solr_scanner.

## Usage

![Screen Capture](https://raw.githubusercontent.com/gagaltotal/CVE-2026-44825-Apache-Solr-Scanner/refs/heads/main/images/Screenshot%20from%202026-07-08%2023-44-47.png)

### Scan a single target
```

## 用法

```bash
# 1) 确认目标产品与版本
# 2) 进对应 PoC 目录读 README/analysis 确认前置
# 3) 按上面的触发点/载荷打，先做单发验证再做批量
ls -la <上面对应的 PoC 目录>
```

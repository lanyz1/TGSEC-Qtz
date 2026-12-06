---
name: webapp-rce-pack-2026
aliases: ["未登录能不能直接执行命令", "web应用RCE从哪找", "前台打点到shell", "未授权RCE有payload吗"]
description: "Use when 打 Web 应用未认证 RCE。"
version: 1.0.0
tags: [webapp-rce-pack, cve, poc, 2026, cve-2026-35616, cve-2026-44578, cve-2026-27579, cve-2026-82090, cve-2025-61757, cve-2026-32746, cve-2025-12916, cve-2026-0300, cve-2026-1731, cve-2026-1999, cve-2026-20643, cve-2026-20841, cve-2026-21385, cve-2026-21508, cve-2026-22200, cve-2026-23416, cve-2026-23489, cve-2026-23744, cve-2026-23870, cve-2026-24061, cve-2026-25643, cve-2026-25769, cve-2026-26118, cve-2026-26128, cve-2026-27607, cve-2026-27831, cve-2026-27912-resetnightmare, cve-2026-2796, cve-2026-29000, cve-2026-29909, cve-2026-30368, cve-2026-33725, cve-2026-34159, cve-2026-34621, cve-2026-35273, cve-2026-39875, cve-2026-40003, cve-2026-40175, cve-2026-45185, cve-2026-49881-tlpe, cve-2026-53264, cve-2026-53359-januscape, cve-2026-5865, cve-2026-62911, cve-2026-7669, cve-2026-80428-edb-52682, cve-2026-89011, cve-2026-93962, cve-2026-94003, cve-2026-94109, forticlient, ems, vulnerability, nextjs, cors, misconfiguration, leading, xss, click, day, oracle, identity, manager, telnetd, linemode, slc, osm, rce, blind, jwde, webkit, navigationapi, sop, unclear, whether, this]
---

# Web 应用 RCE 补偿包

通用 Web 应用/组件未认证 RCE。共 **50** 条，最高 CVSS 9.1。

> 每条给出：CVE / 真产品 / 机制 / 触发点 / PoC 绝对路径。目录名是历史批次桶，**不可信**。

| CVE | 产品/标题 | CVSS | 机制 |
|---|---|---|---|
| `CVE-2026-35616` | FortiClient EMS Vulnerability Detector | 9.1 | RCE |
| `CVE-2026-44578` | nextjs | 8.6 | RCE |
| `CVE-2026-27579` | – CORS Misconfiguration Leading to Authenticated Data E | 7.4 | RCE |
| `CVE-2026-82090` | XSS 0 Click / 0 Day Vulnerability Report | 4.0 | RCE |
| `CVE-2025-61757` | Oracle Identity Manager 认证绕过 → Groovy RCE 检测 | 3.1 | RCE |
| `CVE-2026-32746` | telnetd LINEMODE SLC Buffer Overflow | 3.1 | RCE |
| `CVE-2025-12916` | 深信服 OSM 未授权 RCE 批量检测 | ? | RCE |
| `CVE-2026-0300` | (未抽出标题) | ? | RCE |
| `CVE-2026-1731` | Blind RCE PoC | ? | RCE |
| `CVE-2026-1999` | jwde | ? | RCE |
| `CVE-2026-20643` | WebKit NavigationAPI SOP Bypass | ? | RCE |
| `CVE-2026-20841` | It is unclear whether this is the correct PoC trigger m | ? | RCE |
| `CVE-2026-21385` | Qualcomm Vulnerability Scanner | ? | RCE |
| `CVE-2026-21508` | Proof of concept for | ? | RCE |
| `CVE-2026-22200` | osTicket 1.18.1 Environment () Lab | ? | RCE |
| `CVE-2026-23416` | PoC | ? | RCE |
| `CVE-2026-23489` | generic | ? | RCE |
| `CVE-2026-23744` | (未抽出标题) | ? | RCE |
| `CVE-2026-23870` | Next.js v16.2.4 Security PoC Collection | ? | RCE |
| `CVE-2026-24061` | telnetd | ? | RCE |
| `CVE-2026-25643` | github enterprise | ? | RCE |
| `CVE-2026-25769` | njeru | ? | RCE |
| `CVE-2026-26118` | MCP Attack Detection   Sentinel Lab | ? | RCE |
| `CVE-2026-26128` | (未抽出标题) | ? | RCE |
| `CVE-2026-27607` | (未抽出标题) | ? | RCE |
| `CVE-2026-27831` | POC | ? | RCE |
| `CVE-2026-27912-RESETNIGHTMARE` | (未抽出标题) | ? | RCE |
| `CVE-2026-2796` | SpiderMonkey WebAssembly Sandbox Escape | ? | RCE |
| `CVE-2026-29000` | cve 2026 29000 | ? | RCE |
| `CVE-2026-29909` | MRCMS V3.1.2   Unauthenticated Directory Enumeration | ? | RCE |
| `CVE-2026-30368` | Proof of concept | ? | RCE |
| `CVE-2026-33725` | (未抽出标题) | ? | RCE |
| `CVE-2026-34159` | (未抽出标题) | ? | RCE |
| `CVE-2026-34621` | Advanced Exploit Generator | ? | RCE |
| `CVE-2026-35273` | PeopleSoft unauth SSRF / RCE | ? | RCE |
| `CVE-2026-39875` | macos cups | ? | RCE |
| `CVE-2026-40003` | cve | ? | RCE |
| `CVE-2026-40175` | (未抽出标题) | ? | RCE |
| `CVE-2026-45185` | Nuclei Template Validation Lab | ? | RCE |
| `CVE-2026-49881-TLPE` | TLPE   android telecom | ? | RCE |
| `CVE-2026-53264` | generic | ? | RCE |
| `CVE-2026-53359-JANUSCAPE` | (未抽出标题) | ? | RCE |
| `CVE-2026-5865` | Minimal .js PoC for v8 | ? | RCE |
| `CVE-2026-62911` | generic | ? | RCE |
| `CVE-2026-7669` | SGLang silent trust_remote_code override | ? | RCE |
| `CVE-2026-80428-EDB-52682` | EDB 52682   ilias | ? | RCE |
| `CVE-2026-89011` | isomorphic git getRemoteInfo prototype pollution | ? | RCE |
| `CVE-2026-93962` | analysis | ? | RCE |
| `CVE-2026-94003` | analysis | ? | RCE |
| `CVE-2026-94109` | analysis | ? | RCE |

## 逐条明细

### CVE-2026-35616 — FortiClient EMS Vulnerability Detector

- CVSS: **9.1** ｜ 类型: `RCE` ｜ 落仓桶: `forticlient-ems`
- PoC 目录: `/root/TGSEC-Qtzuu/domains/0day-exploits/forticlient-ems/CVE-2026-35616`
- 机制: [![Python 3.6+](https://img.shields.io/badge/python-3.6+-blue.svg)](https://www.python.org/downloads/) [![License](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)

### CVE-2026-44578 — nextjs

- CVSS: **8.6** ｜ 类型: `RCE` ｜ 落仓桶: `nextjs`
- PoC 目录: `/root/TGSEC-Qtzuu/domains/0day-exploits/nextjs/CVE-2026-44578`
- 触发点: `//internal-api` , `/admin`

```
The `//` in `http://` triggers `normalizeRepeatedSlashes` early-exit, setting `statusCode: 308` and `finished: true`. The vulnerable upgrade handler **ignores both flags** and calls `proxyRequest` when `parsedUrl.protocol` is truthy — proxying the request to the attacker-controlled host on **port 80**.
```

### CVE-2026-27579 — – CORS Misconfiguration Leading to Authenticated Data Exposure

- CVSS: **7.4** ｜ 类型: `RCE` ｜ 落仓桶: `collabplatform`
- PoC 目录: `/root/TGSEC-Qtzuu/domains/0day-exploits/collabplatform/CVE-2026-27579`
- 机制: * CVE ID: **CVE-2026-27579** * GHSA: GHSA-qh5m-p8jh-hx88 * Vendor: karnop * Product: realtime-collaboration-platform * Severity: HIGH (CVSS 7.4) * Vector: `CVSS:3.1/AV:N/AC:L/PR:N/UI:R/S:C/C:H/I:N/A:N`

```
Or dynamic reflection of arbitrary origins.

This violates CORS security principles because:

> Browsers allow credentialed cross-origin requests only when the origin is explicitly trusted.

Instead, the application trusted **any origin**, creating a cross-origin data exfiltration vector.

---

## ⚠️ Impact Analysis

| Impact Area     | Effect  |
| --------------- | ------- |
| Confidentiality | HIGH    |
| Integrity
```

### CVE-2026-82090 — XSS 0 Click / 0 Day Vulnerability Report

- CVSS: **4.0** ｜ 类型: `RCE` ｜ 落仓桶: `pocket-android`
- PoC 目录: `/root/TGSEC-Qtzuu/domains/0day-exploits/pocket-android/CVE-2026-82090`
- 机制: ![CVE](https://img.shields.io/badge/CVE-2026--82090-red) ![CVSS](https://img.shields.io/badge/CVSS_4.0-9.2_CRITICAL-critical) ![Status](https://img.shields.io/badge/Status-PUBLISHED-brightgreen) ![CNA](https://img.shields.io/badge/CNA-MITRE_Corporation-blue) ![Tag](https://img.shields.io/badge/Tag-unsupported--when--assigned-ora
- 触发点: `//api.jquery.com/html/`

```
// article content was retrieved
loadCallback : function(content)
{
    // TODO : 3.0 : If file was missing, handle that correctly
    $(document.body).html(content);
```

### CVE-2025-61757 — Oracle Identity Manager 认证绕过 → Groovy RCE 检测

- CVSS: **3.1** ｜ 类型: `RCE` ｜ 落仓桶: `oracle-identity-manager`
- PoC 目录: `/root/TGSEC-Qtzuu/domains/0day-exploits/oracle-identity-manager/CVE-2025-61757`
- 机制: - 背景(README): SecurityFilter 对请求 URI 处理不当, 路径追加 `;.wadl`(path parameter)即可绕过身份认证, 进而利用 Groovy 脚本在处理器编译时执行任意代码; CVSS 3.1 = 9.8。 - 指纹: GET `/iam/governance/applicationmanagement/api/v1/applications/groovyscriptstatus`(不带 ;.wadl) → 401 或响应头含 Oracle/www-authenticate → 判定为 OIM 目标。 - 认证绕过验证: POST 同路径 + `;.wadl`、空 body → 200 + Content-
- 触发点: `/iam/governance/applicationmanagement/api/v1/applications/groovyscriptstatus`

### CVE-2026-32746 — telnetd LINEMODE SLC Buffer Overflow

- CVSS: **3.1** ｜ 类型: `RCE` ｜ 落仓桶: `misc-cve`
- PoC 目录: `/root/TGSEC-Qtzuu/domains/0day-exploits/misc-cve/CVE-2026-32746`
- 机制: Pre-authentication buffer overflow in GNU InetUtils telnetd's LINEMODE SLC (Set Local Characters) handler.

```
# Build the vulnerable lab environment
docker compose up -d

# Detect (non-destructive)
python3 detect.py 127.0.0.1 2323

# Exploit (triggers overflow, verifies via response)
python3 exploit.py 127.0.0.1 2323

# Clean up
docker compose down
```

### CVE-2025-12916 — 深信服 OSM 未授权 RCE 批量检测

- CVSS: **?** ｜ 类型: `RCE` ｜ 落仓桶: `sangfor`
- PoC 目录: `/root/TGSEC-Qtzuu/domains/0day-exploits/sangfor/CVE-2025-12916`
- 机制: - 目标: 深信服运维安全管理系统(OSM) < 3.0.12 20241106(README 声明)。 - 入口: 未授权 `POST /fort/portal_login`, JSON 体 `{"userName": "...", "loginUrl": "<cmd>"}`; loginUrl 参数被拼入命令执行。 - 检测 payload: 内置 3 组 (id / whoami / pwd); 响应回显含 uid=/gid=/groups=/webuser/(webuser) → 判定 VULNERABLE。 - 已修复特征: 响应含 "loginurl为空"(小写匹配) → 判 PATCHED。 - 自动化: 多线程批量(默认 20 线程, 
- 触发点: `/fort/portal_login`

### CVE-2026-0300 — (未抽出标题)

- CVSS: **?** ｜ 类型: `RCE` ｜ 落仓桶: `pan-os`
- PoC 目录: `/root/TGSEC-Qtzuu/domains/0day-exploits/pan-os/CVE-2026-0300`

```
# CVE-2026-0300

Proof-of-Concept exploit for CVE-2026-0300.

## Proof of Concept

Refer to the exploit code in this directory.

## References

- NVD entry: https://nvd.nist.gov/vuln/detail/CVE-2026-0300
```

### CVE-2026-1731 — Blind RCE PoC

- CVSS: **?** ｜ 类型: `RCE` ｜ 落仓桶: `beyondtrust`
- PoC 目录: `/root/TGSEC-Qtzuu/domains/0day-exploits/beyondtrust/CVE-2026-1731`
- 机制: - **Privileged Remote Access**: <= 24.3.4 - **Remote Support**: <= 25.3.1
- 触发点: `//attackerkb.com/topics/jNMBccstay/cve-2026-1731/rapid7-analysis`

```
# CVE-2026-1731 Blind RCE PoC

#### Effected Versions:
- **Privileged Remote Access**: <= 24.3.4
- **Remote Support**: <= 25.3.1

For further information I recommend you read the analysis by attackerkb.com.

## References
https://github.com/win3zz/CVE-2026-1731

https://nvd.nist.gov/vuln/detail/CVE-2026-1731

#### Excellent analysis: https://attackerkb.com/topics/jNMBccstay/cve-2026-1731/rapid7-analysis
```

### CVE-2026-1999 — jwde

- CVSS: **?** ｜ 类型: `RCE` ｜ 落仓桶: `jwde`
- PoC 目录: `/root/TGSEC-Qtzuu/domains/0day-exploits/jwde/CVE-2026-1999`

```
initial content


## References

- NVD entry: https://nvd.nist.gov/vuln/detail/CVE-2026-1999
```

### CVE-2026-20643 — WebKit NavigationAPI SOP Bypass

- CVSS: **?** ｜ 类型: `RCE` ｜ 落仓桶: `zeroxjf`
- PoC 目录: `/root/TGSEC-Qtzuu/domains/0day-exploits/zeroxjf/CVE-2026-20643`
- 机制: **WebKit Navigation API — Same-Origin Policy bypass via cross-port interception (CVE-2026-20643)**

```
The WebKit mainline fix adds strict per-component equality (scheme / user / password / host / **port**) before allowing interception.

## PoC

Serve `poc_min.html` on port `8000` and open it on an affected device:
```

### CVE-2026-20841 — It is unclear whether this is the correct PoC trigger method; therefor

- CVSS: **?** ｜ 类型: `RCE` ｜ 落仓桶: `cve`
- PoC 目录: `/root/TGSEC-Qtzuu/domains/0day-exploits/cve/CVE-2026-20841`

```
# It is unclear whether this is the correct PoC trigger method; therefore, it is provided for reference only.

CVE-2026-20841 - Windows notepad.exe RCE

### Exploitation condition:
* Notepad Version < 11.2510

### step 1.
![](./img/poc_1.png)

### step 2.
![](./img/poc_2.png)
```

### CVE-2026-21385 — Qualcomm Vulnerability Scanner

- CVSS: **?** ｜ 类型: `RCE` ｜ 落仓桶: `github-enterprise`
- PoC 目录: `/root/TGSEC-Qtzuu/domains/0day-exploits/github-enterprise/CVE-2026-21385`
- 机制: The Qualcomm Vulnerability Scanner is a tool designed to scan Android devices for the recently exploited Qualcomm flaw CVE-2026-21385. This tool provides a simple and efficient way to identify vulnerable devices and apply necessary patches.

### CVE-2026-21508 — Proof of concept for

- CVSS: **?** ｜ 类型: `RCE` ｜ 落仓桶: `github-enterprise`
- PoC 目录: `/root/TGSEC-Qtzuu/domains/0day-exploits/github-enterprise/CVE-2026-21508`
- 机制: **_For more information see:_** [https://0xc4r.github.io/posts/CVE-2026-21508](https://0xc4r.github.io/posts/CVE-2026-21508)

### CVE-2026-22200 — osTicket 1.18.1 Environment () Lab

- CVSS: **?** ｜ 类型: `RCE` ｜ 落仓桶: `remnant`
- PoC 目录: `/root/TGSEC-Qtzuu/domains/0day-exploits/remnant/CVE-2026-22200`
- 机制: Containerized educational lab for local security testing workflows.

```
# osTicket 1.18.1 Environment (CVE-2026-22200) Lab

Containerized educational lab for local security testing workflows.

## Scope and Safety

- Run only in an isolated local environment.
- Do not expose this lab to untrusted/public networks.
- Use this lab for defensive validation and hardening practice.

## Project Files

- `compose.yaml`: runtime definition for Docker Compose and Podman Compose
- `Dockerfile`: osTi
```

### CVE-2026-23416 — PoC

- CVSS: **?** ｜ 类型: `RCE` ｜ 落仓桶: `nextjs`
- PoC 目录: `/root/TGSEC-Qtzuu/domains/0day-exploits/nextjs/CVE-2026-23416`
- 机制: > Vulnerability discovered by **Antonius** / [Blue Dragon Security](https://bluedragonsec.com)

```
The problem: `vma_modify_flags()` — called during the iteration — can **merge VMAs**, changing `vma->vm_end` in place. This makes the `curr_end` value that was captured before the merge **stale**. On the next iteration, `curr_start` is set to the now-stale `curr_end`, producing an **incorrect starting address**.

In debug kernels (`CONFIG_DEBUG_VM`), this inconsistent `vmg` state triggers:
```

### CVE-2026-23489 — generic

- CVSS: **?** ｜ 类型: `RCE` ｜ 落仓桶: `generic`
- PoC 目录: `/root/TGSEC-Qtzuu/domains/0day-exploits/generic/CVE-2026-23489`
- 机制: - Source repo: `poc-CVE-2026-23489` (ingested 2026-09-17) - Notes: CVE-2026-23489 PoC - Files copied: 2

```
# POC CVE-2026-23489

Proof of concept for CVE-2026-23489 GLPI "Fields" plugin &lt;= 1.23.2
```

### CVE-2026-23744 — (未抽出标题)

- CVSS: **?** ｜ 类型: `RCE` ｜ 落仓桶: `misc-web`
- PoC 目录: `/root/TGSEC-Qtzuu/domains/0day-exploits/misc-web/CVE-2026-23744`
- 机制: > Install libraries with: pip install -r requirements.txt - use python CVE-2026-23744 --help to info

```
# CVE-2026-23744
Exploit to MCPJam Inspector &lt;=1.4.2

> Install libraries with: pip install -r requirements.txt - use python CVE-2026-23744 --help to info


## References

- NVD entry: https://nvd.nist.gov/vuln/detail/CVE-2026-23744
```

### CVE-2026-23870 — Next.js v16.2.4 Security PoC Collection

- CVSS: **?** ｜ 类型: `RCE` ｜ 落仓桶: `nextjs`
- PoC 目录: `/root/TGSEC-Qtzuu/domains/0day-exploits/nextjs/CVE-2026-23870`
- 机制: This repository collects reverse-engineered proof-of-concept material for the security issues fixed in Next.js `v16.2.5`. The root of the repo holds the release-window analysis, and `poc/` holds one PoC bundle per advisory.

```
TARGET=http://localhost:3000 ./poc/CVE-2026-44574_GHSA-492v-c6pp-mqqv/exploit.sh
```

### CVE-2026-24061 — telnetd

- CVSS: **?** ｜ 类型: `RCE` ｜ 落仓桶: `proftpd`
- PoC 目录: `/root/TGSEC-Qtzuu/domains/0day-exploits/proftpd/CVE-2026-24061`
- 机制: Idk what to do here, ill edit soon, but its for the telnetd CVE-2026-24061

```
# telnetd
Idk what to do here, ill edit soon, but its for the telnetd CVE-2026-24061


## References

- NVD entry: https://nvd.nist.gov/vuln/detail/CVE-2026-24061
```

### CVE-2026-25643 — github enterprise

- CVSS: **?** ｜ 类型: `RCE` ｜ 落仓桶: `github-enterprise`
- PoC 目录: `/root/TGSEC-Qtzuu/domains/0day-exploits/github-enterprise/CVE-2026-25643`
- 机制: <h1 align="center">Frigate NVR ≤ 0.16.3 Blind RCE Exploit (CVE-2026-25643) PoC</h1>
- 触发点: `//api.visitorbadge.io/api/visitors?path=https%3A%2F%2Fgithub.com%2Fjoshuavanderpoll%2FCVE-2026-25643&label=Views&countColor=%2337d67a` , `/api/config/raw` , `/dev/tcp/host.docker.internal/1111`

```
## 💻 Example
![Execute PoC](/assets/execute.jpg)
![Receive connection](/assets/listener.jpg)

## 🕵🏼 References
- Inspiration from https://github.com/jduardo2704/CVE-2026-25643-Frigate-RCE

## 📢 Disclaimer
This tool is provided for educational and research purposes only. The creator assumes no responsibility for any misuse or damage caused by the tool.
```

### CVE-2026-25769 — njeru

- CVSS: **?** ｜ 类型: `RCE` ｜ 落仓桶: `njeru`
- PoC 目录: `/root/TGSEC-Qtzuu/domains/0day-exploits/njeru/CVE-2026-25769`
- 机制: CVE-2026-25769 is a critical Remote Code Execution (RCE) vulnerability in Wazuh, the open-source security platform used for threat prevention, detection, and response.

```
## CVE-2026-25769

#### what is CVE-2026-25769 ?
CVE-2026-25769 is a critical Remote Code Execution (RCE) vulnerability in Wazuh, the open-source security platform used for threat prevention, detection, and response.

####  what is wazuh ?
Wazuh  is a free and open-source security platform used for threat prevention, detection, and response. It is widely deployed across enterprises as a Security Information and Event
```

### CVE-2026-26118 — MCP Attack Detection   Sentinel Lab

- CVSS: **?** ｜ 类型: `RCE` ｜ 落仓桶: `active-directory`
- PoC 目录: `/root/TGSEC-Qtzuu/domains/0day-exploits/active-directory/CVE-2026-26118`
- 机制: Sentinel detection lab for **MCP (Model Context Protocol) attack chains**: SSRF token theft ([CVE-2026-26118](https://msrc.microsoft.com/update-guide/vulnerability/CVE-2026-26118)), tool poisoning, cross-server data exfiltration, and identity post-exploitation. Maps detections to the [OWASP Top 10 for Agentic Applications (2026)

```
## Prerequisites

- Azure subscription with Microsoft Sentinel enabled
- Entra ID diagnostic settings: `AuditLogs`, `ServicePrincipalSignInLogs`, `ManagedIdentitySignInLogs`
- Azure Activity Log connector enabled in Sentinel
- PowerShell 7.0+ with Azure CLI
- Roles: Microsoft Sentinel Contributor, Security Reader

## Data Sources

| Table | Purpose |
|-------|---------|
| `AADManagedIdentitySignInLogs` | Detect MCP m
```

### CVE-2026-26128 — (未抽出标题)

- CVSS: **?** ｜ 类型: `RCE` ｜ 落仓桶: `github-enterprise`
- PoC 目录: `/root/TGSEC-Qtzuu/domains/0day-exploits/github-enterprise/CVE-2026-26128`
- 机制: ![Example](https://github.com/jarnovandenbrink/CVE-2026-26128/blob/main/assets/example.png)

```
# CVE-2026-26128
![Example](https://github.com/jarnovandenbrink/CVE-2026-26128/blob/main/assets/example.png)

Python tool to exploit Kerberos reflection via Unicode normalization in Windows Active Directory. Based on research by [Guillaume André / Synacktiv](https://www.synacktiv.com/en/publications/bypassing-windows-authentication-reflection-mitigations-for-system-shells-part).

### Installation

These tools are onl
```

### CVE-2026-27607 — (未抽出标题)

- CVSS: **?** ｜ 类型: `RCE` ｜ 落仓桶: `rustfs`
- PoC 目录: `/root/TGSEC-Qtzuu/domains/0day-exploits/rustfs/CVE-2026-27607`
- 机制: Proof of concept for CVE-2026-27607, published as [GHSA-w5fh-f8xh-5x3p](https://github.com/rustfs/rustfs/security/advisories/GHSA-w5fh-f8xh-5x3p).

```
# CVE-2026-27607

Proof of concept for CVE-2026-27607, published as [GHSA-w5fh-f8xh-5x3p](https://github.com/rustfs/rustfs/security/advisories/GHSA-w5fh-f8xh-5x3p).

## Run
Needs Node.js and docker + compose.
- Install dependencies: `npm ci`
- Start vulnerable RustFS instance: `docker compose up`
- wait for startup
- Run demo: `./exploit.js`
```

### CVE-2026-27831 — POC

- CVSS: **?** ｜ 类型: `RCE` ｜ 落仓桶: `cve`
- PoC 目录: `/root/TGSEC-Qtzuu/domains/0day-exploits/cve/CVE-2026-27831`
- 机制: This is proof of concept exploit for remote heap based out-of-bound read at rldns version 1.3 that causes denial of service. rldns is an open source DNS server for linux, freebsd & netbsd, running on x86_64 architecture. Rldns Version 1.3 has a heap-based out-of-bounds read that leads to denial of service. Version 1.4 contains a

```
# CVE-2026-27831-POC
Poc Exploit for CVE-2026-27831

This is proof of concept exploit for remote heap based out-of-bound read at rldns version 1.3 that causes denial of service.
rldns is an open source DNS server for linux, freebsd & netbsd, running on x86_64 architecture. 
Rldns Version 1.3 has a heap-based out-of-bounds read that leads to denial of service. Version 1.4 contains a patch for the issue.
Vulnerability 
```

### CVE-2026-27912-RESETNIGHTMARE — (未抽出标题)

- CVSS: **?** ｜ 类型: `RCE` ｜ 落仓桶: `active-directory`
- PoC 目录: `/root/TGSEC-Qtzuu/domains/0day-exploits/active-directory/CVE-2026-27912-RESETNIGHTMARE`  **[目录不存在]**

### CVE-2026-2796 — SpiderMonkey WebAssembly Sandbox Escape

- CVSS: **?** ｜ 类型: `RCE` ｜ 落仓桶: `firefox-spidermonkey`
- PoC 目录: `/root/TGSEC-Qtzuu/domains/0day-exploits/firefox-spidermonkey/CVE-2026-2796`
- 机制: Proof-of-concept exploit chain for **CVE-2026-2796**, a JIT miscompilation / type-confusion in Mozilla SpiderMonkey's WebAssembly import optimization ("JavaScript: WebAssembly" component). A crafted wasm module obtains **arbitrary read/write of the entire host process** and **arbitrary native code execution**, escaping the WebAs

```
On a patched build (Firefox ≥ 148), `poc-crash.js` instead throws
`TypeError: bad type` — the signature check is restored.

## Portability notes

Offsets are for **macOS arm64** (`js` shell, this exact revision/build flags):
`WasmArrayObject` { +16 numElements, +24 data_, +40 inline data },
`JSFunction` native @ +0x20, `WasmFuncRef` { +0x40 typeDef, +0x38 call
target }. They are empirically validated at runtime by th
```

### CVE-2026-29000 — cve 2026 29000

- CVSS: **?** ｜ 类型: `RCE` ｜ 落仓桶: `pac4j`
- PoC 目录: `/root/TGSEC-Qtzuu/domains/0day-exploits/pac4j/CVE-2026-29000`

```
# cve-2026-29000
cve-2026-29000 exploit


## References

- NVD entry: https://nvd.nist.gov/vuln/detail/CVE-2026-29000
```

### CVE-2026-29909 — MRCMS V3.1.2   Unauthenticated Directory Enumeration

- CVSS: **?** ｜ 类型: `RCE` ｜ 落仓桶: `mrcms`
- PoC 目录: `/root/TGSEC-Qtzuu/domains/0day-exploits/mrcms/CVE-2026-29909`
- 机制: MRCMS V3.1.2 contains an unauthenticated directory enumeration vulnerability in the file management module. The /admin/file/list.do endpoint lacks authentication controls and proper input validation, allowing remote attackers to enumerate directory contents on the server without any credentials.
- 触发点: `/admin/file/list.do` , `/admin/file/list.do?path=../../../src/main/resources/`

```
# CVE-2026-29909: MRCMS V3.1.2 - Unauthenticated Directory Enumeration

## CVE ID
CVE-2026-29909

## Description
MRCMS V3.1.2 contains an unauthenticated directory enumeration vulnerability in the file management module. The /admin/file/list.do endpoint lacks authentication controls and proper input validation, allowing remote attackers to enumerate directory contents on the server without any credentials.

## Proof 
```

### CVE-2026-30368 — Proof of concept

- CVSS: **?** ｜ 类型: `RCE` ｜ 落仓桶: `ls`
- PoC 目录: `/root/TGSEC-Qtzuu/domains/0day-exploits/ls/CVE-2026-30368`
- 机制: > [!IMPORTANT] > ## This is patched and now requires credentials, use the [workaround](#workaround) to perform actions on yourself.

```
These will be used when we modify the wasm go runtime to intercept and modify values used by the LS classroom wasm.
Make sure to replace YOUR_EXTENSION_ID with your extension ID and worker_copy.js to the filename of the copy of the original worker.js you mad
```

### CVE-2026-33725 — (未抽出标题)

- CVSS: **?** ｜ 类型: `RCE` ｜ 落仓桶: `github-enterprise`
- PoC 目录: `/root/TGSEC-Qtzuu/domains/0day-exploits/github-enterprise/CVE-2026-33725`
- 机制: A proof-of-concept exploit for CVE-2026-33725, a Remote Code Execution and Arbitrary File Read via H2 JDBC INIT Injection in EE Serialization Import in Metabase.

### CVE-2026-34159 — (未抽出标题)

- CVSS: **?** ｜ 类型: `RCE` ｜ 落仓桶: `cve`
- PoC 目录: `/root/TGSEC-Qtzuu/domains/0day-exploits/cve/CVE-2026-34159`
- 机制: 0 Click RCE exploit for CVE-2026-34159 Lama.cpp RPC server version b8487

```
# CVE-2026-34159
0 Click RCE exploit for CVE-2026-34159 Lama.cpp RPC server version b8487

exploit was developed by Hassan Ali @Casp3r0x0

you can find the full write up at 

https://www.pwntricks.com/ZeroClick-RCE-CVE-2026-34159-llama.cpp
```

### CVE-2026-34621 — Advanced Exploit Generator

- CVSS: **?** ｜ 类型: `RCE` ｜ 落仓桶: `misc-cve`
- PoC 目录: `/root/TGSEC-Qtzuu/domains/0day-exploits/misc-cve/CVE-2026-34621`
- 机制: [![Python 3.7+](https://img.shields.io/badge/python-3.7+-blue.svg)](https://www.python.org/) [![License](https://img.shields.io/badge/license-Educational%20Use%20Only-red.svg)](LICENSE)

```
### 2. (Optional) Create a Virtual Environment
```

### CVE-2026-35273 — PeopleSoft unauth SSRF / RCE

- CVSS: **?** ｜ 类型: `RCE` ｜ 落仓桶: `peoplesoft`
- PoC 目录: `/root/TGSEC-Qtzuu/domains/0day-exploits/peoplesoft/CVE-2026-35273`
- 机制: - Status: **POC_FUSED** - Sink: POST `/PSIGW/HttpListeningConnector` XML sourceURL - Exploit: `exploit/cve_2026_35273_exploit.py`

### CVE-2026-39875 — macos cups

- CVSS: **?** ｜ 类型: `RCE` ｜ 落仓桶: `macos-cups`
- PoC 目录: `/root/TGSEC-Qtzuu/domains/0day-exploits/macos-cups/CVE-2026-39875`
- 机制: - Source repo: `cve-2026-39875-macos-cups-lpe` (ingested 2026-09-17) - Notes: macOS CUPS LPE - Files copied: 6

### CVE-2026-40003 — cve

- CVSS: **?** ｜ 类型: `RCE` ｜ 落仓桶: `cve`
- PoC 目录: `/root/TGSEC-Qtzuu/domains/0day-exploits/cve/CVE-2026-40003`
- 机制: CVE-2026-40003 aka Joselito is arbitrary memory write vulnerability found in the ZXIC/Sanechips ZX297520V3 SoC BootROM.

```
The `usbdl_init` function initializes USB IP and enters the download loop:
```

### CVE-2026-40175 — (未抽出标题)

- CVSS: **?** ｜ 类型: `RCE` ｜ 落仓桶: `axios`
- PoC 目录: `/root/TGSEC-Qtzuu/domains/0day-exploits/axios/CVE-2026-40175`

```
# CVE-2026-40175

Proof-of-Concept exploit for CVE-2026-40175.

## Proof of Concept

Refer to the exploit code in this directory.

## References

- NVD entry: https://nvd.nist.gov/vuln/detail/CVE-2026-40175
```

### CVE-2026-45185 — Nuclei Template Validation Lab

- CVSS: **?** ｜ 类型: `RCE` ｜ 落仓桶: `nextjs`
- PoC 目录: `/root/TGSEC-Qtzuu/domains/0day-exploits/nextjs/CVE-2026-45185`
- 机制: This repository is not a general-purpose exploit PoC repository. It is a local validation lab for reproducing and reviewing the behavior of a `CVE-2026-45185` template intended for contribution to `projectdiscovery/nuclei-templates`.

```
# CVE-2026-45185 Nuclei Template Validation Lab

This repository is not a general-purpose exploit PoC repository. It is a local
validation lab for reproducing and reviewing the behavior of a
`CVE-2026-45185` template intended for contribution to
`projectdiscovery/nuclei-templates`.
```

### CVE-2026-49881-TLPE — TLPE   android telecom

- CVSS: **?** ｜ 类型: `RCE` ｜ 落仓桶: `android-telecom`
- PoC 目录: `/root/TGSEC-Qtzuu/domains/0day-exploits/android-telecom/CVE-2026-49881-TLPE`
- 机制: This is a PoC and a writeup for CVE-2026-49881, a logic issue in the `InCallController` class in Android 17's Telecom service that allows an unprivileged app to gain arbitrary code execution as UID 1000 `system_server` with no extra user interaction. We also show here that `system_server` code execution can still be easily adapt

```
### Writeup

This is an unusually direct vulnerability. Whenever certain Telecom-related actions happen `InCallController` attempts to discover available services through `getInCallServiceComponents`. This naturally triggers when a call is registered with the system, but an app can actually trigger it on-demand as well thanks to the transactional calls API `TelecomManager.addCall`. (note: this is what the "Start Expl
```

### CVE-2026-53264 — generic

- CVSS: **?** ｜ 类型: `RCE` ｜ 落仓桶: `generic`
- PoC 目录: `/root/TGSEC-Qtzuu/domains/0day-exploits/generic/CVE-2026-53264`
- 机制: - Source repo: `cve-2026-53264` (ingested 2026-09-17) - Notes: CVE-2026-53264 PoC - Files copied: 10

```
# CVE-2026-53264

Description: https://www.cve.org/CVERecord?id=CVE-2026-53264

## Donate

Support the maintenance of this project with PayPal or by scanning the QR code below.

[![paypal](https://www.paypalobjects.com/en_US/i/btn/btn_donateCC_LG.gif)](https://www.paypal.com/donate/?hosted_button_id=GHBZLGLY76KNA)

<p>
  <img src="https://raw.githubusercontent.com/HORKimhab/awesome-cybersecurity-resources/refs/heads/
```

### CVE-2026-53359-JANUSCAPE — (未抽出标题)

- CVSS: **?** ｜ 类型: `RCE` ｜ 落仓桶: `kvm`
- PoC 目录: `/root/TGSEC-Qtzuu/domains/0day-exploits/kvm/CVE-2026-53359-JANUSCAPE`  **[目录不存在]**

### CVE-2026-5865 — Minimal .js PoC for v8

- CVSS: **?** ｜ 类型: `RCE` ｜ 落仓桶: `v8`
- PoC 目录: `/root/TGSEC-Qtzuu/domains/0day-exploits/v8/CVE-2026-5865`

```
# Minimal .js PoC for v8 CVE-2026-5865

## Quick Run

Install deps:
```

### CVE-2026-62911 — generic

- CVSS: **?** ｜ 类型: `RCE` ｜ 落仓桶: `generic`
- PoC 目录: `/root/TGSEC-Qtzuu/domains/0day-exploits/generic/CVE-2026-62911`
- 机制: - Source repo: `cve-2026-62911` (ingested 2026-09-17) - Notes: CVE-2026-62911 PoC - Files copied: 2

```
## WCF interface (relevant methods)
```

### CVE-2026-7669 — SGLang silent trust_remote_code override

- CVSS: **?** ｜ 类型: `RCE` ｜ 落仓桶: `sglang`
- PoC 目录: `/root/TGSEC-Qtzuu/domains/0day-exploits/sglang/CVE-2026-7669`
- 机制: - Status: **POC_FUSED** - Affected: SGLang 0.5.10+ (not 0.5.9) - Class: CWE-94 / 829 - Exploit: `exploit/run_poc.py` (sglang_source/ NOT vendored)

### CVE-2026-80428-EDB-52682 — EDB 52682   ilias

- CVSS: **?** ｜ 类型: `RCE` ｜ 落仓桶: `ilias`
- PoC 目录: `/root/TGSEC-Qtzuu/domains/0day-exploits/ilias/CVE-2026-80428-EDB-52682`
- 机制: - Source file: `_web/edb_52682.html` - Notes: Exploit-DB 52682: ILIAS unauth PHP object injection via Shibboleth → RCE - Poison check: external writeup/EDB/V8 test — stored as reference material

### CVE-2026-89011 — isomorphic git getRemoteInfo prototype pollution

- CVSS: **?** ｜ 类型: `RCE` ｜ 落仓桶: `isomorphic-git`
- PoC 目录: `/root/TGSEC-Qtzuu/domains/0day-exploits/isomorphic-git/CVE-2026-89011`
- 机制: - Status: **ANALYSIS_ONLY** - Advisory: GHSA-83vg-jxvh-fx76 - Sink: `src/api/getRemoteInfo.js` walks advertised refs on a plain object; `__proto__` pollutes Object.prototype - Did not vendor the 29MB source tree
- 触发点: `/api/getRemoteInfo.js`

### CVE-2026-93962 — analysis

- CVSS: **?** ｜ 类型: `RCE` ｜ 落仓桶: `kamailio`
- PoC 目录: `/root/TGSEC-Qtzuu/domains/0day-exploits/kamailio/CVE-2026-93962`
- 机制: A weakness has been identified in Kamailio up to 5.8.8/6.0.7/6.1.4/6.2.0-dev1. The impacted element is the function shm_malloc of the file src/modules/cdp/receiver.c of the component CDP Diameter Receiver. Executing a manipulation can lead to heap-based buffer overflow. It is possible to launch the attack remotely. The exploit h

```
if (sp->buf_len == DIAMETER_HEADER_LEN) {          /* 20 bytes received */
    sp->length = get_3bytes(sp->buf + 1);          /* attacker-controlled length */
    if (sp->length > DP_MAX_MSG_LENGTH) {          /* :612 upper bound only ... */
        ...
        goto error_and_reset;                       /* ... no lower bound! */
    }
    sp->msg = shm_malloc(sp->length);              /* :621  alloc = 5 */
    ...
 
```

### CVE-2026-94003 — analysis

- CVSS: **?** ｜ 类型: `RCE` ｜ 落仓桶: `comfast`
- PoC 目录: `/root/TGSEC-Qtzuu/domains/0day-exploits/comfast/CVE-2026-94003`
- 机制: A vulnerability has been found in Comfast CF-N1-S 2.6.0.1. Impacted is the function get_css_path_from_uri of the file /cgi-bin/mbox-config of the component Web Management Interface. The manipulation leads to stack-based buffer overflow. The attack can be initiated remotely. The exploit has been disclosed to the public and may be

```
GET /cgi-bin/mbox-config/AA?height=1&width=1 HTTP/1.1

Host: 127.0.0.1:8080

sec-ch-ua: "Not_A Brand";v="8", "Chromium";v="120"

Accept: text/javascript, application/javascript, application/ecmascript, application/x-ecmascript, */*; q=0.01

X-Requested-With: XMLHttpRequest

sec-ch-ua-mobile: ?0

User-Agent: Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.6099.71 Safari/53
```

### CVE-2026-94109 — analysis

- CVSS: **?** ｜ 类型: `RCE` ｜ 落仓桶: `openequella`
- PoC 目录: `/root/TGSEC-Qtzuu/domains/0day-exploits/openequella/CVE-2026-94109`
- 机制: openEQUELLA versions before 2026.1.0 contain a remote code execution vulnerability in FreeMarker template compilation due to an unsandboxed TemplateClassResolver configuration. Authenticated attackers can inject malicious template expressions through collection summaries, dashboard portlets, or MIME templates to instantiate dang

## 用法

```bash
# 1) 确认目标产品与版本
# 2) 进对应 PoC 目录读 README/analysis 确认前置
# 3) 按上面的触发点/载荷打，先做单发验证再做批量
ls -la <上面对应的 PoC 目录>
```

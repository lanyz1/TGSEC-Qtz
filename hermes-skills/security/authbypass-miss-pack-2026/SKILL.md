---
name: authbypass-miss-pack-2026
aliases: ["越权访问怎么测", "普通用户能改别人单吗", "接口没校验权限", "换个uid就能读数据", "后台接口不验身份"]
description: "Use when 打认证与授权绕过。"
version: 1.0.0
tags: [authbypass-miss-pack, cve, poc, 2026, cve-2026-20182, cve-2026-28363, cve-2026-19490, cve-2026-0073, cve-2026-0265, cve-2026-10520-cve-2026-10523, cve-2026-2699-cve-2026-2701, cve-2026-2991, cve-2026-33186, cve-2026-67276, cve-2026-93958, cisco, catalyst, wan, openclaw, security, monitor, netscaler, saml, http, android, adbd, tls, vulnerability, assessment, tool, ivanti, sentry, rce, progress, sharefile, bypass, patient, mikrotik, routeros, link, r95, be9500]
---

# 认证绕过补偿包

认证/授权逻辑绕过。共 **11** 条，最高 CVSS 9.9。

> 每条给出：CVE / 真产品 / 机制 / 触发点 / PoC 绝对路径。目录名是历史批次桶，**不可信**。

| CVE | 产品/标题 | CVSS | 机制 |
|---|---|---|---|
| `CVE-2026-20182` | Cisco Catalyst SD WAN Controller / Manager Authenticati | 10.0 | AuthBypass |
| `CVE-2026-28363` | OpenClaw Security Monitor | 9.9 | AuthBypass |
| `CVE-2026-19490` | NetScaler SAML HTTP Redirect 绑定未授权会话伪造 | 4.0 | AuthBypass |
| `CVE-2026-0073` | Android ADBD TLS Auth Bypass | ? | AuthBypass |
| `CVE-2026-0265` | Vulnerability Assessment Tool | ? | AuthBypass |
| `CVE-2026-10520-CVE-2026-10523` | +    Ivanti Sentry 认证绕过 + RCE | ? | AuthBypass |
| `CVE-2026-2699-CVE-2026-2701` | +    Progress ShareFile 认证绕过（→ 可链 RCE） | ? | AuthBypass |
| `CVE-2026-2991` | Bypass a patient | ? | AuthBypass |
| `CVE-2026-33186` | (未抽出标题) | ? | AuthBypass |
| `CVE-2026-67276` | mikrotik routeros | ? | AuthBypass |
| `CVE-2026-93958` | D Link R95 BE9500 Wi Fi 7 Smart Router | ? | AuthBypass |

## 逐条明细

### CVE-2026-20182 — Cisco Catalyst SD WAN Controller / Manager Authentication Bypass

- CVSS: **10.0** ｜ 类型: `AuthBypass` ｜ 落仓桶: `cisco-sdwan`
- PoC 目录: `/root/TGSEC-Qtzuu/domains/0day-exploits/cisco-sdwan/CVE-2026-20182`
- 机制: A proof-of-concept exploit for **CVE-2026-20182**, a critical (CVSS 10.0) authentication bypass in the vdaemon DTLS service (UDP/12346) on Cisco Catalyst SD-WAN Controller (vSmart) and Manager (vManage).
- 触发点: `//www.rapid7.com/blog/post/ve-cve-2026-20182-critical-authentication-bypass-cisco-catalyst-sd-wan-controller-fixed/` , `/home/vmanage-admin/.ssh/authorized_keys`

```
### Options

| Argument | Description |
|----------|-------------|
| `-t`, `--target` | Target IP or hostname |
| `--port` | vdaemon UDP port (default: 12346) |
| `--key-file` | Path to an existing SSH public key to inject (optional) |
| `--netconf` | Verify exploitation by connecting to NETCONF via SSH |

### Examples
```

### CVE-2026-28363 — OpenClaw Security Monitor

- CVSS: **9.9** ｜ 类型: `AuthBypass` ｜ 落仓桶: `ghost-cms`
- PoC 目录: `/root/TGSEC-Qtzuu/domains/0day-exploits/ghost-cms/CVE-2026-28363`
- 机制: Proactive security monitoring, threat scanning, and real-time visibility for [OpenClaw](https://github.com/openclawai/openclaw) deployments. Detects threats from the **ClawHavoc** campaign (824+ malicious skills), **AMOS stealer**, **Vidar infostealer**, **GhostSocks** proxy malware, **ClawJacked** WebSocket brute-force, workspa
- 触发点: `//platform.openai.com/api-keys` , `//research.checkpoint.com/2026/rce-and-api-token-exfiltration-through-claude-code-project-files-cve-2025-59536/` , `//www.wiz.io/blog/exposed-moltbook-database-reveals-millions-of-api-keys` , `/api-key`

```
# Clone into OpenClaw skills directory
git clone https://github.com/adibirzu/openclaw-security-monitor.git \
  ~/.openclaw/workspace/skills/openclaw-security-monitor

cd ~/.openclaw/workspace/skills/openclaw-security-monitor

# Make scripts executable
chmod +x scripts/*.sh scripts/remediate/*.sh

# Run a 41-point scan (read-only, no system changes)
./scripts/scan.sh

# Preview what remediation would do (dry-run, no c
```

### CVE-2026-19490 — NetScaler SAML HTTP Redirect 绑定未授权会话伪造

- CVSS: **4.0** ｜ 类型: `AuthBypass` ｜ 落仓桶: `citrix-netscaler`
- PoC 目录: `/root/TGSEC-Qtzuu/domains/0day-exploits/citrix-netscaler/CVE-2026-19490`
- 机制: - **英文名:** NetScaler SAML authentication bypass / session forgery - **产品:** Citrix NetScaler ADC/Gateway - **CWE:** CWE-288 认证绕过（Alternate Path） - **CVSS:** 4.0 9.3 - **受影响:** 14.1 < 14.1-73.32 · 13.1 < 13.1-63.21 - **修复版本:** 14.1-73.32+ / 13.1-63.21+ - **攻击向量:** `GET /cgi/samlauth?SAMLResponse=...`（HTTP-Redirect 绑定） - **影响:** 未

```
python3 poc.py --target https://<netscaler>   # 见 README 完整用法
bash demo/run-demo.sh   # 实验室一键复现
bash lab/setup-cpx.sh   # CPX 容器靶机
```

### CVE-2026-0073 — Android ADBD TLS Auth Bypass

- CVSS: **?** ｜ 类型: `AuthBypass` ｜ 落仓桶: `cve`
- PoC 目录: `/root/TGSEC-Qtzuu/domains/0day-exploits/cve/CVE-2026-0073`
- 机制: [![Python 3.10+](https://img.shields.io/badge/Python-3.10+-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://python.org) [![CVE-2026-0073](https://img.shields.io/badge/CVE--2026--0073-CRITICAL-DC3545?style=for-the-badge)](https://cve.mitre.org/cgi-bin/cvename.cgi?name=CVE-2026-0073) [![Android](https://img.shields

```
| `EVP_PKEY_cmp()` return | Meaning | Truthy in C? | Result |
|:-:|---|:-:|---|
| `1` | Keys match | ✅ | Authorized (correct) |
| `0` | Keys differ | ❌ | Rejected (correct) |
| **`-1`** | **Type mismatch** | **✅** | **Authorized (BUG)** |

---

## ⚡ Quick Start

### Install dependencies
```

### CVE-2026-0265 — Vulnerability Assessment Tool

- CVSS: **?** ｜ 类型: `AuthBypass` ｜ 落仓桶: `nextjs`
- PoC 目录: `/root/TGSEC-Qtzuu/domains/0day-exploits/nextjs/CVE-2026-0265`
- 机制: Safely determine whether a [Palo Alto Networks PAN-OS](https://www.paloaltonetworks.com/network-security/next-generation-firewall) GlobalProtect portal is vulnerable to CVE-2026-0265 without authenticating any session or modifying any state.
- 触发点: `/global-protect/prelogin.esp`

```
Requires Python 3.9+ and the `requests` package.

## Usage

Pass one or more targets as positional arguments, via `--targets-file`, or on stdin. Hostnames and `host:port` strings are auto-wrapped to `https://`.
```

### CVE-2026-10520-CVE-2026-10523 — +    Ivanti Sentry 认证绕过 + RCE

- CVSS: **?** ｜ 类型: `AuthBypass` ｜ 落仓桶: `ivanti-sentry`
- PoC 目录: `/root/TGSEC-Qtzuu/domains/0day-exploits/ivanti-sentry/CVE-2026-10520-CVE-2026-10523`
- 机制: - **英文名:** Ivanti Sentry Authentication Bypass and RCE - **产品:** Ivanti Sentry (formerly MobileIron) - **CWE:** CWE-306 缺认证 + 命令注入 → RCE - **CVSS:** 未标注（watchtowr / Sonny） - **受影响:** 见 watchtowr 博文（Ivanti Sentry / MobileIron Sentry） - **修复版本:** 见厂商 advisory - **攻击向量:** `POST /mics/api/v2/sentry/mics-config/handleMessage` + `exec
- 触发点: `/mics/api/v2/sentry/mics-config/handleMessage`

```
python3 watchTowr-vs-Ivanti-Sentry-RCE-CVE-2026-10520-CVE-2026-10523.py --url https://127.0.0.1 --cmd "uname -a"
```

### CVE-2026-2699-CVE-2026-2701 — +    Progress ShareFile 认证绕过（→ 可链 RCE）

- CVSS: **?** ｜ 类型: `AuthBypass` ｜ 落仓桶: `progress-sharefile`
- PoC 目录: `/root/TGSEC-Qtzuu/domains/0day-exploits/progress-sharefile/CVE-2026-2699-CVE-2026-2701`
- 机制: - **英文名:** Progress ShareFile Authentication Bypass - **产品:** Progress ShareFile - **CWE:** CWE-287 认证绕过 - **CVSS:** 未标注（watchtowr / Sonny + Piotr） - **受影响:** 见 watchtowr 博文 / Progress advisory - **修复版本:** 见厂商 advisory - **攻击向量:** `GET /ConfigService/Admin.aspx` 未授权可达 - **影响:** 认证绕过 → zone takeover；可链 **CVE-2026-2701** 升级为 RCE -

```
python3 watchTowr-vs-Progress-ShareFile-CVE-2026-2699.py -H http://sharefile.lab.local
```

### CVE-2026-2991 — Bypass a patient

- CVSS: **?** ｜ 类型: `AuthBypass` ｜ 落仓桶: `kivicare`
- PoC 目录: `/root/TGSEC-Qtzuu/domains/0day-exploits/kivicare/CVE-2026-2991`
- 机制: <h1 align="center">KiviCare <= 4.1.2 - Authentication Bypass (CVE-2026-2991) PoC</h1>
- 触发点: `//api.visitorbadge.io/api/visitors?path=https%3A%2F%2Fgithub.com%2Fjoshuavanderpoll%2FCVE-2026-2991&label=Views&countColor=%2337d67a` , `/admin.jpg` , `/wp-json/kivicare/v1/auth/patient/social-login`

```
python3 CVE-2026-2991.py --url <TARGET_URL> --email <TARGET_EMAIL> [--login-type <google|apple>] [--timeout <SECONDS>] [--useragent <UA>]
```

### CVE-2026-33186 — (未抽出标题)

- CVSS: **?** ｜ 类型: `AuthBypass` ｜ 落仓桶: `cve`
- PoC 目录: `/root/TGSEC-Qtzuu/domains/0day-exploits/cve/CVE-2026-33186`
- 机制: gRPC-Go RBAC Authorization Policy Bypass via Missing `:path` Slash (Auth Bypass)

### CVE-2026-67276 — mikrotik routeros

- CVSS: **?** ｜ 类型: `AuthBypass` ｜ 落仓桶: `mikrotik-routeros`
- PoC 目录: `/root/TGSEC-Qtzuu/domains/0day-exploits/mikrotik-routeros/CVE-2026-67276`
- 机制: - Source repo: `mikrotrick-poc` (ingested 2026-09-17) - Notes: RouterOS SSH public-key MikroTrick - Files copied: 12

```
python3 -m venv .venv
./.venv/bin/python -m pip install -r requirements.txt
ssh-keygen -q -t rsa -b 2048 -N '' -C victim-key -f victim_rsa
```

### CVE-2026-93958 — D Link R95 BE9500 Wi Fi 7 Smart Router

- CVSS: **?** ｜ 类型: `AuthBypass` ｜ 落仓桶: `d-link`
- PoC 目录: `/root/TGSEC-Qtzuu/domains/0day-exploits/d-link/CVE-2026-93958`
- 机制: - Vendor：D-Link - Product：R95 - Product Model：BE9500 - Firmware Version：1.01B06 - Vulnerability Type：Authenticated Command Injection
- 触发点: `/etc/rg_config/admin`

```
uci set %s="%s" > /dev/null
```

## 用法

```bash
# 1) 确认目标产品与版本
# 2) 进对应 PoC 目录读 README/analysis 确认前置
# 3) 按上面的触发点/载荷打，先做单发验证再做批量
ls -la <上面对应的 PoC 目录>
```

---
name: deser-miss-pack-2026
aliases: ["反序列化链怎么打", "PHP反序列化pop链", "Java反序列化怎么打", "NET反序列化怎么打", "有pop链没利用点"]
description: "Use when 打反序列化链（PHP/Java/.NET）。"
version: 1.0.0
tags: [deser-miss-pack, cve, poc, 2026, cve-2026-23869, cve-2026-27172, cve-2026-78006, nextjs, camel, consul, consulregistry, generic]
---

# 反序列化补偿包

PHP/Java/.NET/Python 反序列化。共 **3** 条，最高 CVSS 7.5。

> 每条给出：CVE / 真产品 / 机制 / 触发点 / PoC 绝对路径。目录名是历史批次桶，**不可信**。

| CVE | 产品/标题 | CVSS | 机制 |
|---|---|---|---|
| `CVE-2026-23869` | nextjs | 7.5 | Deser |
| `CVE-2026-27172` | camel consul ConsulRegistry Deserialization Vulnerabili | ? | Deser |
| `CVE-2026-78006` | generic | ? | Deser |

## 逐条明细

### CVE-2026-23869 — nextjs

- CVSS: **7.5** ｜ 类型: `Deser` ｜ 落仓桶: `nextjs`
- PoC 目录: `/root/TGSEC-Qtzuu/domains/0day-exploits/nextjs/CVE-2026-23869`
- 机制: <p align="center"> <img src="https://img.shields.io/badge/CVE-2026--23869-red?style=for-the-badge&logo=hackthebox&logoColor=white" alt="CVE"> <img src="https://img.shields.io/badge/Severity-HIGH%207.5-orange?style=for-the-badge" alt="Severity"> <img src="https://img.shields.io/badge/React-≤19.2.4-blue?style=for-the-badge&logo=re

```
**Each `$Q0`** triggers a `new Map()` constructor that iterates over **all n valid entries**. The Map constructor throws an error (because the entries are malformed), but the critical bug is: **the `consumed` flag is never set on failure**.

This means the **next `$Q0`** recomputes the exact same Map from scratch → creating **O(n²)** complexity:
```

### CVE-2026-27172 — camel consul ConsulRegistry Deserialization Vulnerability Reproducer (

- CVSS: **?** ｜ 类型: `Deser` ｜ 落仓桶: `apache-camel`
- PoC 目录: `/root/TGSEC-Qtzuu/domains/0day-exploits/apache-camel/CVE-2026-27172`
- 机制: This project demonstrates a **Java deserialization vulnerability** in Apache Camel's `camel-consul` component (`ConsulRegistry`), tracked as **CVE-2026-27172**. It is the same class of issue as **CVE-2024-22369**, **CVE-2024-23114** and **CVE-2026-25747**, and was overlooked during the original remediation of those CVEs.

```
Any object stored in the Consul KV store under a key that Camel later looks up is
deserialized. An attacker who can write to that KV path can plant a gadget-chain payload
that executes when the registry lookup happens.

## Prerequisites

- Java 17+
- Maven 3.8+
- A running Consul agent (KV store) — e.g. via Docker
- ysoserial (for payload generation)

## Reproduction Steps

### Step 1: Start Consul
```

### CVE-2026-78006 — generic

- CVSS: **?** ｜ 类型: `Deser` ｜ 落仓桶: `generic`
- PoC 目录: `/root/TGSEC-Qtzuu/domains/0day-exploits/generic/CVE-2026-78006`
- 机制: - Source repo: `CVE-2026-78006-POC` (ingested 2026-09-17) - Notes: CVE-2026-78006 PoC - Files copied: 2
- 触发点: `/uploads/`

```
---

# Affected Plugin

**Plugin:** The Events Calendar

**Vulnerability:** Unauthenticated PHP Object Injection leading to
Remote Code Execution

**Affected versions:** All versions up to and including **6.17.4**,
according to the Wordfence advisory.

> [!IMPORTANT]
> The research PoC currently published with this repository identifies
> itself internally as targeting `<= 6.17.2`.
>
> The version range stated above 
```

## 用法

```bash
# 1) 确认目标产品与版本
# 2) 进对应 PoC 目录读 README/analysis 确认前置
# 3) 按上面的触发点/载荷打，先做单发验证再做批量
ls -la <上面对应的 PoC 目录>
```

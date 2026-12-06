---
name: sharepoint-2026-unauth-rce-chain
aliases: ["不用登录就打进SharePoint", "那条未授权RCE链在哪", "打SharePoint那台机器"]
description: "Use when 打 SharePoint 未认证 RCE 链。"
version: 1.0.0
tags: [sharepoint, sharepoint-server, sharepoint-2016, sharepoint-2019, sharepoint-se, cve-2026-55040, cve-2026-63520, 55040, 63520, jwt, s2s-token, auth-bypass, bdc, business-data-connectivity, unsafe-type-instantiation, objectdataprovider, dotnet, deserialization, trust, ws-federation, machine-key, rce, unauth, preauth, pwn2own, stephen-fewer, rapid7, vulncheck, cisa]
---

# SharePoint 2026 未认证 RCE 链

```
CVE-2026-55040  JWT 认证绕过 9.1  ┐
                                  ├→ 未认证 RCE
CVE-2026-63520  .NET 类型实例化 8.1 ┘

Stephen Fewer (Rapid7) 在 Pwn2Own Berlin 2026 演示 55040
Rapid7 后续发现 63520；VulnCheck 独立找到另一条 gadget
CISA 在 PoC 公开后数小时内告警，已在野利用
```

## 链一：CVE-2026-55040 —— JWT 认证绕过（CVSS 9.1）

**SharePoint 的 S2S token 验证有四个独立弱点，串起来可伪造任意用户 JWT（含 site admin），不需要知道任何口令。**

```
S2S (server-to-server) token = SharePoint 内部服务间信任
四个弱点任一单独都只是绕过，串联后 → 完全认证绕过
```

## 链二：CVE-2026-63520 —— 不安全 .NET 类型实例化（CVSS 8.1）

**BDC（Business Data Connectivity）从上传的 XML 里解析任意 .NET 类型名，没有 allowlist。**

```
BDC Model XML  →  解析 TypeName  →  Activator.CreateInstance
指向 ObjectDataProvider 一类 gadget → 命令执行
```

**加上 55040 的 JWT 伪造，就完全未认证。**

## 链三：`/_trust` WS-Federation 反序列化

```
影响：SharePoint 2016 / 2019 / Subscription Edition
修复：2026-07 累积更新
作者：WismanSec（完整入侵重建 + 检测 + 持久化）
仓库：gh-2026-batch2/WismanSec_sharepoint-2026-poc（5.1M，含 artifacts/detection/scripts）
```

`/_trust` 端点处理 WS-Federation 登录响应，machine key 可提取 → 伪造 token → 反序列化。

## 打

```bash
cd TGSEC-Qtzuu/domains/0day-exploits/gh-2026-batch2

# 55040 + 63520 链
cd hypnguyen1209_CVE-2026-63520 && head -60 README.md && python3 poc.py --help

# _trust 路线（含检测与持久化细节）
cd ../WismanSec_sharepoint-2026-poc && head -60 README.md && ls scripts/ detection/
```

## 判据

```bash
# 指纹
curl -skI https://TARGET/ | grep -iE 'microsoftsharepointteamservices|SPIisWebSite'
curl -sk -o /dev/null -w '%{http_code}\n' https://TARGET/_layouts/15/start.aspx
curl -sk -o /dev/null -w '%{http_code}\n' https://TARGET/_vti_bin/client.svc
# _trust
curl -sk -o /dev/null -w '%{http_code}\n' 'https://TARGET/_trust/default.aspx'
```

```
L1  /_layouts/15/ 可达 + 版本头         → SharePoint
L2  S2S 端点 /_vti_bin/client.svc 应答   → 55040 面在
L3  BDC 导入接口可达                    → 63520 面在
L4  JWT 伪造后能建 BDC model            → RCE
```

## 坑

- 55040 和 63520 **必须串用**：单 63520 需要已认证（能做 BDC model），单 55040 只是进后台。
- `/_trust` 路线需要 machine key；Subscription Edition 默认配置与 2019 不同。
- SharePoint 的补丁是累积更新，按 KB 号对，不是按版本号。
- 已在野利用，**目标如果有 EDR/AMSI 会拦 ObjectDataProvider**。

## 关联

`exchange-mrsproxy-preauth-rce-2026`（同 Pwn2Own 批）、`m365-entra-attack`、`deser-miss-pack-2026`、`ntlm-relay-attack`。

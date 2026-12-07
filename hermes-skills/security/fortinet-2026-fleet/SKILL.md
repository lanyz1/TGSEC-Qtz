---
name: fortinet-2026-fleet
aliases: ["目标一堆飞塔设备", "飞塔邮件网关怎么打", "终端装了飞塔客户端", "飞塔全家桶怎么下手"]
description: "Use when 目标跑 Fortinet（FortiMail/Manager/FortiClient）。"
version: 1.0.0
tags: [fortinet, fortimail, fortimanager, fortianalyzer, forticlient, fortisandbox, fortigate, fg-ir-26-199, fg-ir-26-200, fg-ir-26-219, jsonrpc, jrpc, json-injection, cwe-116, cwe-78, cwe-22, path-traversal, command-injection, ha-join, arbitrary-file-write, cve-2026-39808, 39808, rce, unauth, management-interface, 标跑]
---

# Fortinet 2026 全家桶

```
FortiMail    路径穿越（任意文件写→命令执行）FG-IR-26-199
FortiMail    HA join-request OS 命令注入
FortiManager/FortiAnalyzer  JRPC API JSON 注入 FG-IR-26-20x
FortiSandbox RCE  CVE-2026-39808
FortiClient  Local API Origin 校验错误
```

## FortiMail 路径穿越（任意文件写 → 命令执行）

```
影响：8.0.0–8.0.1 / 7.6.0–7.6.6 / 7.4.0–7.4.8 / 7.2 全版本
修复：8.0.2 / 7.6.7 / 7.4.9
公告：FG-IR-26-199（2026-11-10）
```

**根因（一行）：** 管理接口把调用方给的 name 直接拼在受限根目录后面交给文件系统：
```python
return os.path.join(ROOT, name), None     # name 里塞 ../ 就出去了
```

```bash
cd TGSEC-Qtzuu/domains/0day-exploits/gh-2026-batch/googlesky__CVE-2026-[PWD]
# 该仓是 FortiMail 路径穿越或 HA 命令注入，看 README 头部分辨
head -20 README.md
```

**利用思路：** 往 Web 根或 cron 目录写 → 执行。

## FortiMail HA join-request 命令注入（CWE-78）

```
影响：8.0.0–8.0.1 / 7.6.0–7.6.6
修复：8.0.2 / 7.6.7
```

**根因：**
```python
argv = build_argv(msg_type, fields)
cmdline = " ".join(argv)          # 拼完直接进 shell，无转义
```

**前置：** 目标开了 HA（高可用集群），join 请求面可达。

## FortiManager / FortiAnalyzer JRPC JSON 注入（CWE-116）

```
影响：FortiAnalyzer 8.0.0–8.0.2 / 7.6.0–7.6.7
      FortiManager  8.0.0–8.0.2 / 7.6.0–7.6.7
      FortiAnalyzer Cloud / BigData 同系
端点：POST /jsonrpc
```

**根因：** 自定义 `_scan_value()` 解析 JSON 请求时对转义的处理与实际 JSON 语义不一致：
```python
def _scan_value(s, i):
    """Recover the value that starts at s[i].
    For a string the JSON escapes of the request are interpreted;
    for every other token the literal text of the request is ..."""
```
→ 解析器看到的结构和后端看到的不一样 → 注入。

## FortiSandbox RCE（CVE-2026-39808）

```bash
cd TGSEC-Qtzuu/domains/0day-exploits/gh-2026-batch/joel-correa__Fortinet-Exploits-CVE-2026-39808-CVE-2026-10765
ls; head -30 README.md
```

## FortiClient Local API Origin 校验错误

```bash
cd TGSEC-Qtzuu/domains/0day-exploits/gh-2026-batch/tc4dy__CVE-2026-[PWD]-Toolkit
head -25 README.md
```

**特征：** 本地 Local API 未验证 `Origin` 头，任意网页可让 FortiClient 执行动作。

## 判据（全家桶通用）

```bash
# 指纹
curl -skI https://TARGET/ | grep -iE 'forti|FORTIGATE|FortiMail'
curl -sk https://TARGET/remote/login | head -5      # FortiGate
curl -sk https://TARGET/api/v1/ | head -3           # FortiMail/Mail
curl -sk https://TARGET/jsonrpc -d '{}'             # FortiManager
```

```
L1  /jsonrpc 返回 JSON-RPC 错误格式     → FortiManager/Analyzer
L2  路径穿越写文件后能读到              → 写成立
L3  写入的可执行位置生效                → RCE
```

## 坑

- FortiMail 和 FortiGate 是**完全不同的两个产品**，告警常混。看 `/remote/login` 是 Gate，`/api/v1/` 是 Mail。
- Fortinet 的补丁版本号经常分叉（8.0.2 vs 7.6.7 vs 7.4.9），按分支分别对。
- 打 FortiMail 管理接口通常需要**已认证**（除 HA join 和部分路径穿越入口）。
- FortiManager 的 JRPC 有大量内置 method，先探测应答再构造注入。

## 关联

`network-device-rce-pack-2026`、`enterprise-vpn-attack`（GlobalProtect / Check Point 同属边缘设备）、`cisco-networking-cve-pack-2026`。

---
name: php-tzcache-uaf-rce
aliases: ["开机日志把那块内存释放了", "第一个请求能触发UAF", "PHP8.3上打UAF", "刚启动那个请求能打吗"]
description: "Use when PHP 8.2-8.5 on Apache prefork - startup error_log frees tzcache, first-request UAF."
tags: [php, apache, mod-php, uaf, rce, preauth, tzcache, cve-2026-129496]
---

# CVE-2026-129496 — PHP timezone cache UAF（启动期日志 → 首个请求 destructor）

CVSS 4.0 **9.2**（`AV:N/AC:H/AT:P/PR:N/UI:N/VC:H/VI:H/VA:H`），CWE-416/459。**研究级**：证明需要本地内存映射，PHP 官方也承认独立远程 ASLR 绕过未演示。

## 影响

- PHP **8.2 < 8.2.36**、**8.3 < 8.3.37**、**8.4 < 8.4.28**、**8.5 < 8.5.13**
- 修在 8.2.36 / 8.3.37 / 8.4.28 / 8.5.13（2026-11-19）

## 机制

模块启动期写 **文件** `error_log` 时，date 扩展的 tzcache 在堆上分配又被 startup 释放，**指针残留**。date 扩展要等下一个请求开始解析输入后才清。在这个窗口里，一个超过 `memory_limit` 的 POST 让 cleanup 调用**已释放 cache 里的 destructor** —— 可控函数指针。

## 前置（缺一不可，实战场极窄）

- **非线程安全（NTS）Apache `apache2handler`**；ZTS 不走路，FPM 自己的 error log 也不走。
- `error_log` 指向**文件**（不是 syslog）。
- 启动期诊断存在：`date.timezone=Not/AZone` 之类，让 startup 打日志。
- `memory_limit` 小（lab 用 2M），`LimitRequestFieldSize` 够放 token。
- **fresh worker**（刚 fork、还没处理过请求）+ 已知堆地址（ASLR 绕过未证明）。

## 探（先判面，不盲打）

```bash
curl -s http://T/phpinfo.php | grep -E 'Server API|Thread Safety|error_log|memory_limit|date.timezone'
# 命中组合：Server API = Apache 2.0 Handler + Thread Safety = disabled + error_log = 文件路径
```

## 打（lab 形态）

```
POST /index.php HTTP/1.1
Authorization: Basic <大字段 token>
Content-Length: <超过 memory_limit 的 body>

<body 撑爆 memory_limit>
```

8.4.27 上 worker 以 `www-data` 执行 planted destructor（lab 用 `printf` 写 `/tmp/w`），连接 reset；8.4.28 回 500、witness 文件不存在、worker 存活。

## 判据

- 回显/落盘 witness（`/tmp/w` 内容）= RCE 成立。
- 只有连接 reset 可能是崩溃不是执行 —— 必须有执行证据。
- 8.4.28 对照组：500 + 无 witness。

## 坑

- 别把「500 / 连接重置」当 RCE。UAF 崩溃与代码执行都长这样。
- 打一次就换 worker 状态，重复打需要等新 worker。
- 目标若是 **ZTS** 构建 → 不走这条路。但 **FPM 不是排除项**：官方 GHSA-gr4f-wgx5-jpfv 明确写 FPM / mod_php 的 worker 会从父进程**继承 stale reference**，窗口持续到该 worker 完成首个正常请求；新建/回收的 worker 会重现同一条件。本卡 lab 用 Apache prefork 只是因为好搭，**不代表只打 Apache**。
- 已演示的本地 FPM 原生命令执行链需要额外配置：`auto_globals_jit=0`、`request_order` 含 cookies、`Authorization` 头大于 nginx 默认单头上限，靠**早期 HTTP Basic 凭据解码**替换 stale cache，再复用 request-data 分配并在构造 `$_REQUEST` 时触发销毁。这是**那条链**的条件，不是缺陷本身的条件 —— 其它利用路径可能存在。
- 默认 `max_input_vars` + 普通 nginx 头限制就足以打崩 FPM worker（`max_input_vars` 警告是最容易的首请求早期诊断）。

## 7 CVE 总卡

同批 7 个 Critical 的分档、版本矩阵、真假 PoC 甄别见 `php-2026-11-critical-wave`。本洞在该波里属 **D 档**（PoC 在但非纯 HTTP 可达）。

nuclei：`/root/TGSEC-Qtzuu/domains/0day-exploits/php-2026-11/nuclei/129496/nuclei-template.yaml`（版本 + 暴露面，6 请求）。

## 来源

`abraxas/php-tzcache-rce`（lab 完整：Dockerfile + prefork 单 worker + `/proc/<pid>/mem` 读地址）。GHSA-gr4f-wgx5-jpfv。

**已剔除的灌水仓**：`LLCForge/CVE-2026-129496`。它把根因写成「多线程 PHP-FPM 并发 `gc_collect_cycles` 与 tzcache 竞争」、CVSS 3.1 7.5 —— 与官方 GHSA 相反（官方是 **NTS 构建 + 启动期 file-based error_log 诊断 + 首个请求早期诊断**，CVSS 4.0 9.2 / 3.1 9.8）。它的 `poc.py` 要求目标跑一个自定义 `CircularDateTime` 脚本才能触发，不是可用攻击面。以后看到这个仓直接过。

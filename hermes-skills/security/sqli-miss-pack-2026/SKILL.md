---
name: sqli-miss-pack-2026
aliases: ["登录口有注入", "预认证注入怎么打", "时间盲注sleep跑不动"]
description: "Use when 打预认证 SQLi 与时间盲注。"
version: 1.0.0
tags: [sqli-miss-pack, cve, poc, 2026, cve-2024-57521, cve-2026-28576, cve-2026-27470, cve-2026-23980, cve-2026-22683, cve-2026-14762, cve-2026-94104, cve-2025-10184, cve-2026-2749, cve-2026-48842, cve-2026-56292, cve-2026-9082, ruoyi, vue, sql, injection, zoneminder, second, order, apache, superset, nextjs, coloros, oxygenos, roundcube, webmail, acymailing, joomla, extract, postgresql]
---

# SQL 注入补偿包

未授权/预认证 SQLi，含时间盲注与堆叠。共 **13** 条，最高 CVSS 8.8。

> 每条给出：CVE / 真产品 / 机制 / 触发点 / PoC 绝对路径。目录名是历史批次桶，**不可信**。

| CVE | 产品/标题 | CVSS | 机制 |
|---|---|---|---|
| `CVE-2024-57521` | RuoYi Vue 代码生成器 SQL 注入（审计笔记） | 10.0 | SQLi |
| `CVE-2026-28576` | SQL Injection in the Android Contacts Provider | 10.0 | SQLi |
| `CVE-2026-27470` | ZoneMinder Second Order SQL Injection | 8.8 | SQLi |
| `CVE-2026-23980` | Apache Superset Authenticated SQL Injection | 6.5 | SQLi |
| `CVE-2026-22683` | nextjs | 4.0 | SQLi |
| `CVE-2026-14762` | 利用要点 | 3.1 | SQLi |
| `CVE-2026-94104` | analysis | 3.1 | SQLi |
| `CVE-2025-10184` | Analysis    (ColorOS/OxygenOS TelephonyProvider 权限绕过) | ? | SQLi |
| `CVE-2026-2749` | Exploits for ,  and | ? | SQLi |
| `CVE-2026-48842` | Roundcube Webmail 预认证 SQL 注入 技术分析 | ? | SQLi |
| `CVE-2026-56292` | AcyMailing (Joomla) 未认证 SQL 注入 技术分析 | ? | SQLi |
| `CVE-2026-9082` | Extract PostgreSQL version | ? | SQLi |

## 逐条明细

### CVE-2024-57521 — RuoYi Vue 代码生成器 SQL 注入（审计笔记）

- CVSS: **10.0** ｜ 类型: `SQLi` ｜ 落仓桶: `ruoyi-vue`
- PoC 目录: `/root/TGSEC-Qtzuu/domains/0day-exploits/ruoyi-vue/CVE-2024-57521`
- 机制: - Source: `ruoyi-generator` `GenController.createTableSave` — 认证后 POST `/tool/gen/createTable`，参数 `sql`(建表语句)、`tplWebType`；进入业务前调用 `SqlUtil.filterKeyword(sql)` - Filter: `ruoyi-common` `SqlUtil.filterKeyword` — 黑名单 `SQL_REGEX` 关键词带**尾随空格**(如 `"and "`、`"select "`)，但匹配前执行 `value.replaceAll("\p{Z}|\s","")` 先清空全部空白 → 带空格关键词 `indexOf

```
@PostMapping("/createTable")
public AjaxResult createTableSave(@RequestParam("sql") String sql, @RequestParam("tplWebType") String tplWebType)
{
    try
    {
        SqlUtil.filterKeyword(sql); // 在进入业务前调用过滤器
```

### CVE-2026-22557 — 🛡️    **Critical Path Traversal Vulnerability in Ubiquiti UniFi Networ

- CVSS: **10.0** ｜ 类型: `SQLi` ｜ 落仓桶: `github-enterprise`
- PoC 目录: `/root/TGSEC-Qtzuu/domains/0day-exploits/github-enterprise/CVE-2026-22557`
- 机制: <img width="1536" height="1024" alt="CVE-2026-22557 vulnerability alert image" src="https://github.com/user-attachments/assets/12f0557e-c6d3-40a3-9720-d3f84953d8bb" />

### CVE-2026-28576 — SQL Injection in the Android Contacts Provider

- CVSS: **10.0** ｜ 类型: `SQLi` ｜ 落仓桶: `android-contacts`
- PoC 目录: `/root/TGSEC-Qtzuu/domains/0day-exploits/android-contacts/CVE-2026-28576`
- 机制: **One picked contact, every contact: a targetSdk compat gate turns a single-contact picker grant into a full contacts database dump.**

```
## Setting Up the Test Environment

You need an Android 17 emulator with a security patch level before `2026-07-01`
(we used AVD `A17-Userdebug`, `sdk_gphone16k_arm64-userdebug 17 CP31.260623.012`,
SPL `2026-07-05` — a beta image that still carries the vulnerable compat gate).
```

### CVE-2026-27470 — ZoneMinder Second Order SQL Injection

- CVSS: **8.8** ｜ 类型: `SQLi` ｜ 落仓桶: `zoneminder`
- PoC 目录: `/root/TGSEC-Qtzuu/domains/0day-exploits/zoneminder/CVE-2026-27470`
- 机制: ![CVE](https://img.shields.io/badge/CVE-2026--27470-red) ![CVSS](https://img.shields.io/badge/CVSS-8.8%20HIGH-orange) ![Affected](https://img.shields.io/badge/Affected-ZoneMinder%20%E2%89%A41.36.37%20%2F%201.37.61--1.38.0-blue) ![Fixed](https://img.shields.io/badge/Fixed-1.36.38%20%2F%201.38.1-green)
- 触发点: `/ajax/event.php` , `/ajax/status.php` , `/index.php` , `/index.php?request=status&entity=nearevents&id=1&sort_field=Name&sort_asc=1`

```
At this point everything looks clean. The payload is sitting quietly in the `Events.Name` column.

**Phase 2 — Vulnerable Read**

The attacker triggers `getNearEvents()` by requesting the near events for the same event record. The function reads the stored `Name` value back from the database and **concatenates it directly into a new SQL query** without any escaping:
```

### CVE-2026-23980 — Apache Superset Authenticated SQL Injection

- CVSS: **6.5** ｜ 类型: `SQLi` ｜ 落仓桶: `apache`
- PoC 目录: `/root/TGSEC-Qtzuu/domains/0day-exploits/apache/CVE-2026-23980`
- 触发点: `/api/v1/chart/data`

```
# CVE-2026-23980 - Apache Superset Authenticated SQL Injection
```

### CVE-2026-22683 — nextjs

- CVSS: **4.0** ｜ 类型: `SQLi` ｜ 落仓桶: `nextjs`
- PoC 目录: `/root/TGSEC-Qtzuu/domains/0day-exploits/nextjs/CVE-2026-22683`
- 机制: <p align="center"> <img src="https://media.giphy.com/media/3o7qDSOvfaCO9b3MlO/giphy.gif" alt="mic drop" width="400"> </p>
- 触发点: `//github.com/rapid7/metasploit-framework/pull/21242` , `//github.com/rapid7/metasploit-framework/pull/21243` , `//github.com/rapid7/metasploit-framework/pull/21244` , `//github.com/rapid7/metasploit-framework/pull/21245`

```
// backend/windmill-api/src/jobs.rs
async fn get_log_file(Path((_w_id, file_p)): Path<(String, String)>) -> error::Result<Response> {
    let local_file = format!("{TMP_DIR}/logs/{file_p}"); // ← No sanitization!
    // ...
}
```

### CVE-2026-14762 — 利用要点

- CVSS: **3.1** ｜ 类型: `SQLi` ｜ 落仓桶: `hotel-reservation`
- PoC 目录: `/root/TGSEC-Qtzuu/domains/0day-exploits/hotel-reservation/CVE-2026-14762`
- 机制: - 目标: Code-Projects Hotel & Tourism Reservation 1.0; 注入点 `GET /admin/rooms.php?delete=` - 类型: 时间盲注 (CWE-89); CVSS 3.1 = 7.3 (HIGH); Python >= 3.11, 依赖 requests / urllib3 / colorama(可选) - 判定 Payload: `150' AND IF(1=1, SLEEP(5), 0) AND '1'='1` — 响应耗时 >= sleep*0.8 视为条件成立 (basic_exploit.py 阈值 4.5s) - 提取: 对 `ASCII(SUBSTRING((<subquer
- 触发点: `/admin/rooms.php` , `/admin/rooms.php?delete=` , `/path/to/shell.php` , `/shell.php`

```
150' AND IF(<condition>, SLEEP(<delay>), 0) AND '1'='1
```

### CVE-2026-94104 — analysis

- CVSS: **3.1** ｜ 类型: `SQLi` ｜ 落仓桶: `nivocart`
- PoC 目录: `/root/TGSEC-Qtzuu/domains/0day-exploits/nivocart/CVE-2026-94104`
- 机制: NivoCart through 2.4.0 contains an arbitrary file upload vulnerability in the File Manager multi() endpoint that fails to validate file extensions for new filenames or when chunks parameter is 2 or higher. Attackers with view-only back-office access can upload PHP files to the web-accessible image/data/ directory and execute the
- 触发点: `//github.com/nivocart/nivocart/blob/6ea6600cda1263ae70c0aab0a70d31091a32c46b/upload/admin/controller/common/filemanager.php` , `//github.com/nivocart/nivocart/blob/6ea6600cda1263ae70c0aab0a70d31091a32c46b/upload/admin/controller/common/filemanager_full.php` , `//www.vulncheck.com/advisories/nivocart-through-2.4.0-arbitrary-file-upload-rce-via-filemanager` , `/admin/controller/common/filemanager.php`

### CVE-2025-10184 — Analysis    (ColorOS/OxygenOS TelephonyProvider 权限绕过)

- CVSS: **?** ｜ 类型: `SQLi` ｜ 落仓桶: `coloros`
- PoC 目录: `/root/TGSEC-Qtzuu/domains/0day-exploits/coloros/CVE-2025-10184`
- 机制: 要点均取自源仓库(README.md / MainActivity.java / QueryParser.java / TelephonyHookModule.kt / opex cfg):
- 触发点: `//upforme.ru/uploads/001c/43/d3/2/136629.jpg` , `//upforme.ru/uploads/001c/43/d3/2/244342.jpg` , `//upforme.ru/uploads/001c/43/d3/2/346162.jpg` , `//upforme.ru/uploads/001c/43/d3/2/348877.jpg`

```
0,1,2,3,4,5,6,7,8,9
#,*,+,@,.,【,(,（,，
-,/,!,码,中,余,元,退,
a,b,c,d,e,f,g,h,i,j,
k,l,m,n,o,p,q,r,s,t,
u,v,w,x,y,z,A,B,C,D,
E,F,G,H,I,J,K,L,M,N,
O,P,Q,R,S,T,U,V,W,X,
Y,Z,零,一,二,三,四,五,六,
七,八,九,十,百,千,万
```

### CVE-2026-2749 — Exploits for ,  and

- CVSS: **?** ｜ 类型: `SQLi` ｜ 落仓桶: `centreon`
- PoC 目录: `/root/TGSEC-Qtzuu/domains/0day-exploits/centreon/CVE-2026-2749`
- 机制: This repository contains exploits for CVE-2026-2749, CVE-2026-2751, and CVE-2026-2750 in Centreon, exploiting Path Traversal, SQL Injection, and Command Injection vulnerabilities.

```
# Exploits for CVE-2026-2749, CVE-2026-2751 and CVE-2026-2750 

This repository contains exploits for CVE-2026-2749, CVE-2026-2751, and CVE-2026-2750 in Centreon, exploiting Path Traversal, SQL Injection, and Command Injection vulnerabilities.

## Vulnerable Versions

- All versions prior to 25.10

- 24.10

- 24.04

# CVE-2026-2749

**Path Traversal to RCE** — Arbitrary file write via path traversal in Open Tickets u
```

### CVE-2026-48842 — Roundcube Webmail 预认证 SQL 注入 技术分析

- CVSS: **?** ｜ 类型: `SQLi` ｜ 落仓桶: `roundcube`
- PoC 目录: `/root/TGSEC-Qtzuu/domains/0day-exploits/roundcube/CVE-2026-48842`
- 机制: - **英文名:** Roundcube Webmail Pre-Auth SQL Injection via virtuser_query - **产品:** `roundcube` - **CWE:** CWE-89 SQL 注入 - **受影响:** 1.6.x < 1.6.16 · 1.7.x < 1.7.1 - **修复版本:** 1.6.16 / 1.7.1 - **前置条件:** `virtuser_query` 插件已启用（非默认） - **攻击向量:** 网络 / 预认证
- 触发点: `/var/log/roundcube/userlogins.log`

```
// virtuser_query.php (简化)
$sql = str_replace('%u', $rcmail->db->quote($email), $query_template);
// 问题: quote() 输出 'user@domain.com'
// 攻击: 输入 user' UNION SELECT ... -- 
// quote() 输出 'user\' UNION SELECT ... --'
// 反斜杠转义了闭合引号, UNION 进入 SQL 上下文
```

### CVE-2026-56292 — AcyMailing (Joomla) 未认证 SQL 注入 技术分析

- CVSS: **?** ｜ 类型: `SQLi` ｜ 落仓桶: `acymailing-joomla`
- PoC 目录: `/root/TGSEC-Qtzuu/domains/0day-exploits/acymailing-joomla/CVE-2026-56292`
- 机制: - **英文名:** AcyMailing for Joomla Unauthenticated SQL Injection - **产品:** `acymailing-joomla` - **CWE:** CWE-89 SQL 注入 - **受影响:** AcyMailing 6.x / WP 10.x - **修复版本:** 11.0.3 / 6.19.3 - **攻击向量:** 网络 / 未认证 - **端点:** `index.php?option=com_acym&ctrl=frontentityselect&task=loadEntityFront`
- 触发点: `/var/www/html/configuration.php`

```
// 简化的脆弱代码路径
public function loadEntityFront() {
    $columns = $this->input->getString('columns', 'id');
    // 问题: $columns 直接拼入 SQL
    $query = "SELECT DISTINCT {$columns} FROM #__acym_user AS user ...";
    $db->setQuery($query);
    $results = $db->loadObjectList();
}
```

### CVE-2026-9082 — Extract PostgreSQL version

- CVSS: **?** ｜ 类型: `SQLi` ｜ 落仓桶: `drupal`
- PoC 目录: `/root/TGSEC-Qtzuu/domains/0day-exploits/drupal/CVE-2026-9082`
- 机制: <h1 align="center">CVE-2026-9082 - Drupal Core PostgreSQL SQL Injection PoC</h1>
- 触发点: `/modules/pgsql/src/EntityQuery/Condition.php`

## 用法

```bash
# 1) 确认目标产品与版本
# 2) 进对应 PoC 目录读 README/analysis 确认前置
# 3) 按上面的触发点/载荷打，先做单发验证再做批量
ls -la <上面对应的 PoC 目录>
```

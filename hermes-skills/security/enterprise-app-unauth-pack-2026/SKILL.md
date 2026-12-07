---
name: enterprise-app-unauth-pack-2026
aliases: ["这套应用不用登录就能进", "rConfig后台能绕过吗", "Contao那套有没有洞", "企业应用未授权面怎么打"]
description: "Use when 打企业应用未授权面（EPM/rConfig/Contao）。"
version: 1.0.0
tags: [ivanti, ivanti-epm, endpoint-manager, cve-2024-29824, zdi-24-507, wsevents, asmx, sqli, rce, rconfig, rconfig-core, horizon, redis, queue-poisoning, cwe-502, deserialization, contao, contao-cms, tpl-editor, privilege-escalation, basercms, realpath-bypass, git-lfs, git-lfs-ssh, command-injection, cwe-78, webmin, shorewall, stored-xss, dell, powerstore, sdnas, nslookup-host, unauth, preauth, 8-2-19, 5-3-50, 3-8-0, 2-670]
---

# 企业应用未认证面补偿包

六个不同产品，共同点：**一个没检查的参数/注解/守卫**。

## 1. Ivanti Endpoint Manager Core 未认证 SQLi → RCE

```
影响：EPM 2024 SU7 及更早    修复：2024 SU8
CWE-89 → CWE-78
同一缺陷类：ZDI-24-507 / CVE-2024-29824
```

**调用链（真实栈）：**
```
StatusEvents.EventHandler.UpdateStatusEvents   [WebMethod] ASMX
端点：/WSStatusEvents
  └─ Patch.UpdateActionHistory
       └─ AppMonitorAction.RecordPatchIssue
            └─ PatchBiz.RecordGoodApp      ← string 直接拼 SQL
```

```bash
cd TGSEC-Qtzuu/domains/0day-exploits/gh-2026-batch/googlesky__CVE-2026-[PWD]
head -30 README.md
```

```bash
# 指纹
curl -sk https://TARGET/WSStatusEvents -H 'Content-Type: text/xml' \
  -d '<?xml version="1.0"?><soap:Envelope xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/"><soap:Body/></soap:Envelope>'
```

## 2. rConfig Core 未认证 RCE（Redis/Horizon 队列投毒）

```
影响：rConfig Core ≥8.0.0 <8.2.19（Pro 同系）
CWE-502 反序列化   CVSS 9.8
```

**根因：**
```php
Artisan::call($this->task['task_command'] . ' ' . $this->task['id']);
// task_command 可注入 → 进 shell
```

**链：** 往 Redis 塞恶意 Horizon 任务 → worker 取出 → `Artisan::call` 拼接 → RCE。

```bash
# 指纹
curl -sI https://TARGET/ | grep -iE 'rconfig|laravel_session'
curl -s https://TARGET/login | grep -oiE 'rconfig[^<]{0,20}'
```

## 3. Contao 权限自授 → RCE

```
影响：< 5.3.50（5.7.x 线补丁前）    修复：5.3.50（commit 211498f28）
组件：contao/core-bundle
     CheckTemplateEditorSaveListener / TemplateEditorModuleVoter
```

**根因（最典型的「守卫覆盖不全」）：**
```php
// 只注册在 fields.modules.save
if (!\is_array($newModules) || !\in_array('tpl_editor', $newModules, true)) {
    return $value;   // themes/theme_import 从不被检查 → 自授隐式 admin 能力
}
```

→ 非 admin 用户给自己开 `tpl_editor` 权限 → 编辑模板 → 插入 PHP → RCE。

```bash
# 指纹
curl -s https://TARGET/contao/login | grep -oiE 'contao[^<]{0,20}'
```

## 4. baserCMS realpath() 守卫绕过

```
影响：>= 5.2.3, < 5.3.0      修复：5.3.0
组件：BcThemeFileService::getFullpath()  (plugins/bc-theme-file)
CWE-22 路径穿越
是 CVE-2026-30940 的不完整修复
```

**根因：**
```php
$resolvedBase = realpath($baseDir);
if ($resolvedBase !== false) {        // ← 目录不存在时 realpath 返回 false
    ... str_starts_with($targetDir, $resolvedBase) ...   // 整段守卫被跳过
}
return $fullPath;                     // 直接返回未校验路径
```

**绕过：** 让 `$baseDir` 不存在（比如先删/改名），守卫自动跳过。

## 5. Git LFS SSH URL 命令注入

```
影响：0.5.0 – 3.8.0        修复：3.8.1（commit 091a95a7, GHSA-w3f2-pr6x-wwjc）
组件：ssh.GetLFSExeAndArgs()  (ssh/ssh.go)
CWE-78 / CWE-88
```

**根因：**
```go
args = append(args, fmt.Sprintf("%s %s %s", command, meta.Path, operation))
// meta.Path 来自仓库 .lfsconfig，未加引号 → 可直接注入参数
```

**攻击方式：** 恶意仓库的 `.lfsconfig` 里写带空格/shell 元字符的 path → 受害者 `git lfs pull` 时执行。

## 6. Dell PowerStore SDNAS 命令注入

```
组件：SDNAS 网络诊断 REST API
参数：nslookup_host
CWE-78
```

**根因：**
```python
def run_network_diagnostics(params: dict) -> dict:
    host = params.get("nslookup_host", "")
    result = subprocess.run(f"nslookup {host}", shell=True)   # ← shell=True + 未过滤
```

**前置：** 需要任意有效 API 凭据（低权即可）。

## 7. Webmin ≤2.670 Shorewall stored XSS

```
影响：<= 2.670        修复：post-2.670（commit 01b988dbf）
模块：Shorewall / Shorewall6 的 list.cgi
```

**根因：** `list.cgi` 渲染防火墙表时不调 `html_escape()`。
有 Shorewall 模块权限的账户可持久化 HTML/JS（`savecmt.cgi` 写注释，或 `save.cgi` 写规则字段）。
admin 打开 list.cgi → 执行。

→ 用 XSS 打 admin session（`xss-session-harvest`）。

## 判据速查

```
Ivanti EPM     /WSStatusEvents 返回 SOAP 应答（非 404）
rConfig        /login 出现 rConfig 字样 + laravel_session
Contao         /contao/login
baserCMS       /admin/ 或 /bc-admin/
Git LFS        客户端侧：git lfs version < 3.8.1
PowerStore     REST API 可达 + 任意有效 token
Webmin         :10000 + Shorewall 模块可见
```

## 坑

- 这七条分散在六个产品，**别混**。先指纹再选。
- Ivanti EPM 与 Ivanti Sentry / Connect Secure 是**不同产品线**，CVE 不能互套。
- Contao 的链要求先有普通账号（非完全未认证），是「低权 → admin」。
- baserCMS 的绕过依赖 `$baseDir` 不存在——生产环境目录通常存在，先确认。
- Webmin XSS 需要已有 Shorewall 权限，门槛不低。

## 关联

`infra-app-rce-pack-2026`、`admin-panel-postauth`、`xss-session-harvest`、`deser-miss-pack-2026`。

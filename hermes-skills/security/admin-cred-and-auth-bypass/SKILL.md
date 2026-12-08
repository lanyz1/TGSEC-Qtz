---
name: admin-cred-and-auth-bypass
aliases: ["后台密码不知道从哪找", "弱口令全试完了进不去", "有没有别的路子进后台", "管理员口令都试遍了"]
description: "admin管理后台打不进去时用:凭据产地14类+登录绕过13族,非弱口令爆破。"
version: 1.0.0
author: hermes-curator
license: MIT
metadata:
  hermes:
    tags: [pentest, admin-panel, credential-acquisition, auth-bypass, default-credentials, jwt, actuator, cwe-306, cwe-862, surveyengine-absorbed]
    related_skills: [admin-console-discovery, sensitive-dir-credential-hunt, heapdump-credential-hunter, jwt-attacks, frontend-auth-bypass, reset-token-disclosure-ato, api-authz-idor-testing, middleware-unauth-family, cn-admin-framework-pentest, spring-boot-api-pentest, admin-backdoor-persistence, credential-stuffing, vcs-repo-exposure, vendor-doc-default-credentials, server-getshell-playbook]
---

# 管理端凭据获取与登录绕过家族

<!-- split-index -->

## Section index

- [When to Use](references/split-01-when-to-use.md)
- [0. 心法(先立规矩,再谈技术)](references/split-02-0.md)
- [1. 攻击面 × 漏洞形态 总矩阵](references/split-03-1.md)
- [2. 凭据产地 14 类](references/split-04-2-14.md)
- [3. 登录绕过 13 族](references/split-05-3-13.md)
- [4. 国内后台框架专项(默认值 = 第一顺位)](references/split-06-4.md)
- [5. 执行决策树](references/split-07-5.md)
- [6. 工具](references/split-08-6.md)
- [7. Pitfalls](references/split-09-7-pitfalls.md)
- [8. Verification](references/split-10-8-verification.md)
- [支持文件](references/split-11-section.md)

---

## 脚本清单

本卡自带 2 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `admin_cred_hunter.py` | admin_cred_hunter.py — 管理端后台「凭据来源」系统化清道夫(纯 stdlib,零依赖) |
| `vuln_admin_site.py` | 本机靶场:模拟一个"凭据到处漏"的管理后台,用来验证 admin_cred_hunter.py。 |

```bash
cd /root/.hermes/skills/security/admin-cred-and-auth-bypass/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```

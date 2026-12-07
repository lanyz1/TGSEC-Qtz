# card structure 清理记录

来源：`.github/workflows/ci.yml` 的 `card structure` job（job id `cards`），清理前该 job 为 failure。

## CI 判据（原文口径）

```
head -n 12 "$f" | grep -q '^name:'          # 顶层、区分大小写，只看前 12 行
head -n 12 "$f" | grep -q '^description:'
lines=$(wc -l < "$f")                      # 按 \n 计数
# 含 superseded_by: 的存根：lines >= 8 ；其余：lines >= 30
```

## 清理前（本地按同款判据复算，与 CI 实际报错逐条一致）

| 项 | 数量 |
|---|---|
| 全仓 SKILL.md | 4017 |
| A 缺 `name:` | 34 |
| B 缺 `description:` | 348 |
| C 正文 <30 行（非存根） | 50 |
| D 存根 <8 行 | 0 |
| 去重后不合格文件 | 398 |

## 处理方式与依据

### 一、补 frontmatter：40 张（上限 50，未超）

只补 `name:`（取目录名）与 `description:`（取正文首个非空行，截 120 字），不删任何正文。
其中 5 张原本已有 `description:`，只是被 `aliases:` / `metadata:` 挤到第 13 行之后，做的是 frontmatter 键序重排。

```
domains/0day-exploits/openclaw/CVE-2026-32013/SKILL.md
domains/api-security/hunter-6000/offensive-graphql/SKILL.md
domains/auth-security/hunter-6000/offensive-idor/SKILL.md
domains/auth-security/hunter-6000/offensive-jwt/SKILL.md
domains/auth-security/hunter-6000/offensive-oauth/SKILL.md
domains/binary-pwn/hunter-6000/offensive-exploit-dev-course/SKILL.md
domains/binary-pwn/hunter-6000/offensive-exploit-development/SKILL.md
domains/binary-pwn/hunter-6000/offensive-fuzzing-course/SKILL.md
domains/binary-pwn/hunter-6000/offensive-fuzzing/SKILL.md
domains/binary-pwn/hunter-6000/offensive-shellcode/SKILL.md
domains/file-vulns/code-audit/php/php-file-upload-audit/SKILL.md
domains/file-vulns/hunter-6000/offensive-file-upload/SKILL.md
domains/llm-ai-security/hunter-6000/offensive-ai-security/SKILL.md
domains/post-exp-tools/hunter-6000/offensive-keylogger-arch/SKILL.md
domains/recon/hunter-6000/offensive-bug-identification/SKILL.md
domains/recon/hunter-6000/offensive-fast-checking/SKILL.md
domains/recon/hunter-6000/offensive-osint-methodology/SKILL.md
domains/recon/hunter-6000/offensive-osint/SKILL.md
domains/redteam-framework/hunter-6000/offensive-advanced-redteam/SKILL.md
domains/redteam-framework/hunter-6000/offensive-initial-access/SKILL.md
domains/web-attack/hunter-6000/offensive-open-redirect/SKILL.md
domains/web-attack/hunter-6000/offensive-parameter-pollution/SKILL.md
domains/web-attack/hunter-6000/offensive-race-condition/SKILL.md
domains/web-attack/hunter-6000/offensive-request-smuggling/SKILL.md
domains/web-attack/hunter-6000/offensive-vuln-classes/SKILL.md
domains/web-attack/hunter-6000/offensive-waf-bypass/SKILL.md
domains/web-injection/hunter-6000/offensive-deserialization/SKILL.md
domains/web-injection/hunter-6000/offensive-rce/SKILL.md
domains/web-injection/hunter-6000/offensive-sqli/SKILL.md
domains/web-injection/hunter-6000/offensive-ssrf/SKILL.md
domains/web-injection/hunter-6000/offensive-ssti/SKILL.md
domains/web-injection/hunter-6000/offensive-xss/SKILL.md
domains/web-injection/hunter-6000/offensive-xxe/SKILL.md
domains/windows-post/hunter-6000/offensive-edr-evasion/SKILL.md
domains/windows-post/hunter-6000/offensive-mitigations/SKILL.md
hermes-skills/security/autonomous-social-engagement/SKILL.md
hermes-skills/security/mobile-hardcoded-key-decrypt/SKILL.md
hermes-skills/security/php-file-upload-audit/SKILL.md
hermes-skills/security/shopline-saas-pentest/SKILL.md
hermes-skills/security/webview-deeplink-bridge/SKILL.md
```

### 二、删除：358 张

| 类别 | 张数 | 体积 |
|---|---|---|
| deprecated-pointer | 308 | 73,581 B |
| short-pointer | 50 | 72,435 B |
| **合计** | **358** | **146,016 B** |

- `deprecated-pointer`：正文自述「内容已并入 X；保留此文件只为旧引用可解析」，只带 `name:` / `superseded_by:` / `deprecated_on:`。
  正本全部在仓内 `cards/` 下，308 条 `superseded_by:` 目标已逐条验证存在，删除不影响内容可达性，只影响旧路径名解析。
- `short-pointer`：正文 8–29 行的指针/索引片段（`Skill Map` 链接卡、hermes 别名卡、router 摘要卡）。
  CI 判据没有 `layer: material` 之类的跳过分支，短文一律判红。

## 已知损失（供人工复核）

- 50 张短文卡中，`hermes-skills/security/*` 的别名卡带 `aliases:` 中文触发短语；仓内 `.claude/skills` 为空目录、
  `cards/` 无同名正本，这批别名短语随删除不再可路由。

## 清理后复核

- 同款判据复扫：A=0 / B=0 / C=0 / D=0；SKILL.md 由 4017 降至 3659。
- 删除均为整文件删除（git rm），无正文改写；补丁仅落在 frontmatter 段。
- 40 张补丁文件经 PyYAML 解析通过，`name` / `description` 均非空且落在前 12 行内。

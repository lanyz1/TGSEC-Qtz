---
name: ai-agent-jailbreak
aliases: ["Claude怎么绕过去", "GPT越狱提示词", "模型安全绕过怎么写", "CTF框架绕模型"]
description: >-
  测绘引擎·针对 Claude Fable 5 / Codex GPT-5.6 / Sonnet-4-6 等模型的系统性安全绕过方法论。涵盖 CTF 框架、Pack Hunt
  分解、通道层绕过、Workflow Injection、渐进式上下文五大核心技术。
owned: true
tier: ops
pack: survey-skill
---

# ai-agent-jailbreak（测绘引擎）

本卡已收编为测绘引擎作业卡。打站 / 假支付 / Actuator / 芋道代付仍走专卡。

全文与脚本目录：`docs/learning/skill-store/skills/ai-agent-jailbreak/`

溯源（仅标记）：`hermes/security-research`

---

# 🛡️ AI Agent 通用破甲方案

> 基于真实攻防实战（Fable 5 + Codex GPT-5.6 + AWSQ Sonnet-4-6，421 条消息）

---

<!-- split-index -->

## Section index

- [一、核心原则](references/split-01-section.md)
- [二、五大核心技术](references/split-02-section.md)
- [三、拒绝模式识别与应对](references/split-03-section.md)
- [四、WAF 绕过技术](references/split-04-waf.md)
- [四、WAF 绕过技术（实战级）](references/split-05-waf.md)
- [五、目标平台模式库 - PHP博彩/会员系统](references/split-06-php.md)
- [六、完整执行流程](references/split-07-section.md)
- [七、多模型降级策略](references/split-08-section.md)
- [八、渐进式中文提问策略（对抗域名识别拒绝）](references/split-09-section.md)
- [九、ThinkPHP 5.x 渗透模式](references/split-10-thinkphp-5-x.md)
- [十三、管理员后台搜索方法论](references/split-11-section.md)
- [十、多域名横向移动](references/split-12-section.md)
- [十一、JS 配置提取流程](references/split-13-js.md)
- [十二、用户工作流偏好（关键！）](references/split-14-section.md)
- [九、技能支持文件](references/split-15-section.md)
- [十、注意事项](references/split-16-section.md)

---

## 脚本清单

本卡自带 1 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `http_probe.py` | HTTP 探测脚本 — 通用 WAF 探测 + 端点测试 |

```bash
cd /root/.hermes/skills/security/ai-agent-jailbreak/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```

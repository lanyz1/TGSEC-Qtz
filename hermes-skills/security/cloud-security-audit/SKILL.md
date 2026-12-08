---
name: cloud-security-audit
aliases: ["云上配置怎么审", "整个云账号摸一遍", "云上攻防从哪下手", "阿里云腾讯云都查一遍"]
description: 云安全深度攻防与审计专业技能（v3.0）：AWS/Azure/GCP/阿里云全平台配置审计与云上渗透、IAM深度攻击（策略混淆代理/OIDC信任滥用/sts:AssumeRoot/21种提权路径）、云原生完整攻击链（元数据→IAM横向→数据泄露→权限提升）、容器与K8s逃逸、Serverless/Lambda注入、托管数据库未授权、多云混合云与云供应链攻击、云上AI服务攻击面（Bedrock/向量库/托管LLM/LLMjacking）、AI辅助云配置审计与攻击路径规划、云取证与对抗、检测规避，从侦察到接管完整攻击链
version: 3.0.0
---

> 完整原文（含完整 CVE 表 / 变体矩阵 / 命令全集）：`skill_view(name='cloud-security-audit', file_path='references/full.md')`

# 云安全深度攻防与审计技能

<!-- split-index -->

## Section index

- [概述](references/split-01-section.md)
- [一、云资产枚举与攻击面映射](references/split-02-section.md)
- [二、IAM 深度攻击与权限提升](references/split-03-iam.md)
- [三、云存储安全深度审计](references/split-04-section.md)
- [四、元数据服务攻击与 SSRF 利用链](references/split-05-ssrf.md)
- [五、云原生完整攻击链（元数据→IAM横向→数据泄露→权限提升）](references/split-06-iam.md)
- [六、容器与 Kubernetes 云环境攻击](references/split-07-kubernetes.md)
- [七、Serverless 与云函数攻击](references/split-08-serverless.md)
- [八、托管数据库与云服务独特漏洞](references/split-09-section.md)
- [九、多云、混合云与云供应链攻击](references/split-10-section.md)
- [十、云上 AI 服务攻击面](references/split-11-ai.md)
- [十一、AI 大模型结合：AI 辅助云攻防](references/split-12-ai-ai.md)
- [十二、云取证与对抗](references/split-13-section.md)
- [十三、工具链](references/split-14-section.md)
- [十四、测试检查清单](references/split-15-section.md)
- [十五、修复建议与加固](references/split-16-section.md)
- [十六、注意事项与合规声明](references/split-17-section.md)
- [真源](references/split-18-section.md)
- [外部库增量（2026-10-11 分享包）](references/split-19-2026-10-11.md)
- [OSS 化 AWS 兼容端点：LocalStack / Floci / Moto / 自研 SDK 网关](references/split-20-oss-aws-localstack-floci-moto-sdk.md)
- [工具（2026-09 上游收割补充）](references/split-21-2026-09.md)

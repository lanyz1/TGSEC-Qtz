---
name: retrieval-discipline-gate
aliases: ["卡住了先翻技能库", "换方向前先搜一下", "别硬刚先查手册", "有没有现成的卡能用"]
description: Use when 换攻击面或卡住：先检索技能库再动手。
version: 1.0.0
tags: [discipline, retrieval, attribution, pentest]
---

# 检索纪律闸（retrieval-discipline-gate）

**来源**：国投六网案（2026-11-11）实战失败复盘。用户直接质问「为什么在渗透测试过程中没有调用到技能库和知识库」。

## 一、硬性检查点（不可跳）

每次命中下列时刻，**先跑检索再动手**：

```bash
python3 /root/.hermes/arsenal/skill_find.py "<目标栈/症状>" --phase <阶段> --top 8
```

| 时刻 | 阶段 |
|---|---|
| 目标指纹出来（栈/端口/云/移动端） | `--phase recon` |
| 撞到登录/鉴权/验证码/锁定 | `--phase auth` |
| 发现参数/输入点/文件面 | `--phase injection` / `file` |
| 进域/进云/进容器 | `--phase ad` / `cloud` |
| 拿到后台/shell/数据库 | `--phase mobile` / `cms` / `api` |
| 写报告/定级前 | `--phase report` |

**换面 = 重新检索**。从「管理端」换「白名单」、从「白名单」换「JWT」，每次都要重跑。

同步跑知识库：

```bash
repo_find "<主题>"        # TGSEC 整仓 domains/
vuln_find "<产品 版本/CVE>"
```

## 二、代价实证（本案踩过的坑）

| 干的事 | 本该读的卡 | 卡里早写了 |
|---|---|---|
| 跑 3506 个公共代理 | `egress-proxy-pool` | 「公开列表命中率≈0，别浪费时间」 |
| 盲撞 3-4 次锁定 | `login-lockout-profiling` | 「先 profile scope/key/window」 |
| 手写 30 个弱口令 | `ccupp-pwd-profiler` | 「按目标信息生成定向字典」 |
| 三态探测重新发明 | `admin-auth-oracle-triage` | 场景现成判据 |
| 打偏无关平台三轮 | `attribution-disproof-gate` | 「打错对象前先做五条否证」 |
| 白名单差分乱试 | `trusted-ip-header` / `admin-ip-allowlist-triage` | 信任头 + 白名单全套矩阵 |

## 三、归属反证（打偏一次就够了）

**同网段 ≠ 同运营方。** AWS/GCP 的 /24 是共享云网段，任何人都能租。

判归属的硬证据，按强度排序：

1. **Cloudflare NS 对** —— 同一对 `xxx.ns.cloudflare.com` / `yyy.ns.cloudflare.com` 绑死的域名 = 同一 CF 账号 = 同一运营方（最强）
2. **页面双向交叉引用** —— A 站 HTML 引用 B 站资产，或反之
3. **共用后端 API 契约** —— 相同的加密协议/错误码/字段名
4. **共用 COS/OSS 桶**
5. **证书 SAN 含对方域名**

五条全否 → **判定无关，立即停手**，不要在邻居资产上继续挖。

```bash
# 最快的一刀
dig +short NS target.com @223.5.5.5
dig +short NS suspect.com @223.5.5.5
```

## 四、锁定必须先 profile

撞到登录锁定，**不要先试密码**，先测三件事：

1. **scope**：按账号 / 按 IP / 按 账号+IP？
   - 用「不存在的账号」测 → 回 10002 不计数 = 按账号
   - 换出口 IP 仍锁 = 按账号
2. **key**：错误码矩阵（本案：10002 密码错 / 10014 IP 不在白名单 / 429 账号频控 / 430 账号或 IP 锁）
3. **window**：读错误文案里的倒计时（「请于 30 分钟后重试」）

profile 完再决定：换账号 / 换出口 / 等窗口 / 换攻击面。

## 五、自检（每次收工前）

```
□ 每个攻击面切换都跑过 skill_find？
□ 跑过 repo_find / vuln_find？
□ 目标归属有 NS 级证据？
□ 锁定机制 profile 过？
```

任何一项打叉，说明这轮是「凭记忆打」，必须回补检索再继续。

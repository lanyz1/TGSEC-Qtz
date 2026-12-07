---
name: kvm-escape-trilogy-2026
aliases: ["虚机里想逃到宿主", "kvm逃逸怎么打", "出了guest怎么碰宿主内核"]
description: "Use when KVM 虚机要逃逸到宿主内核。"
version: 1.0.0
tags: [kvm, qemu, escape, guest-to-host, vgic, vgic-its, its, arm64, x86, race, double-put, itscape, januscape, zapscape, v4bel, hyunwoo-kim, 46316, 53359, 64561, cwe-362, multi-tenant]
---

# KVM 逃逸三部曲（V4bel / Hyunwoo Kim）

同一作者的三条 guest→host 逃逸，按架构分工。**本地只有前两条。**

| 代号 | CVE | 架构 | 机制 | 本地 PoC |
|---|---|---|---|---|
| **ITScape** | CVE-2026-46316 | KVM/**arm64** | vGIC-ITS 模拟竞态 → double-put | ✅ `kvm/CVE-2026-46316-ITScape/` |
| **Januscape** | CVE-2026-53359 | KVM/**x86** | 同作者，中期篇 | ✅ `kvm/CVE-2026-53359-Januscape/` |
| **Zapscape** | CVE-2026-64561 | — | 第三篇 | ❌ 未落仓 |

## 前置（决定有没有得打）

```
① 你在 guest 里有 root（或至少能跑任意代码）
② 宿主是 KVM，且接受不可信 guest
③ arm64 云：多租户公有云（AWS Graviton / 华为鲲鹏 / 阿里倚天）最典型
```

## ITScape（arm64）

**CWE-362 竞态。** vGIC-ITS（GIC 中断翻译服务）的模拟层在 guest 侧并发动作下
出现 double-put → 先释放的宿主内核对象被二次释放 → 控堆后变代码执行。

受影响：KVM/arm64，v7.1-rc6 前；已打补丁。

```bash
cd TGSEC-Qtzuu/domains/0day-exploits/kvm/CVE-2026-46316-ITScape/exploit
ls -la          # 看 build 说明
./build.sh 2>/dev/null || make
```

## Januscape（x86）

```bash
cd TGSEC-Qtzuu/domains/0day-exploits/kvm/CVE-2026-53359-Januscape
cat README.md | head -60
ls poc.c Makefile
make && ./poc
```

## 判据

**L1（崩溃/报错）**：guest 内侧跑 PoC → 宿主 dmesg 出现 KASAN splat / double free in vgic 或相应子系统。
```bash
# 宿主侧（需宿主权限）
dmesg -w | grep -iE 'kasan|double free|vgic|its|kvm'
```

**L2（代码执行）**：PoC 里回连地址改成宿主可访问的 IP → 宿主收到 shell。

**L3（无权限观测）**：只能看 guest 是否被强制关机/宿主机重启 —— 这是弱信号，不能当命中。

## 坑

- **架构必须对**：arm64 的 PoC 在 x86 上跑就是一条 Illegal instruction，别当失败。
  `uname -m` 先看。
- 多租户云上打逃逸 = 打别人的虚机。**先确认租户边界与授权范围**。
- 版本窗口窄：v7.1-rc6 之后的 KVM/arm64 已修，主流云早打完补丁 → 真实目标上大概率不适用，
  这是**自家 KVM 集群 / 自建 OpenStack** 的检查项。
- Zapscape（64561）本地无 PoC，需要时先去 `V4bel/Zapscape` 取。

## 关联

`linux-privilege-escalation`、`cloud-cred-to-host-rce`、`kvm-vhost-csum-host-read`、`lpe-miss-pack-2026`。

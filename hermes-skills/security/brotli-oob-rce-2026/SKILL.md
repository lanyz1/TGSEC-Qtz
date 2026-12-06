---
name: brotli-oob-rce-2026
aliases: ["brotli解压炸内存", "Node服务brotli能打通吗", "跑着ClickHouse怎么进"]
description: "Use when 目标跑 Node.js/ClickHouse（Brotli OOB）。"
version: 1.0.0
tags: [brotli, brotli-decoder, brotli-1-2-0, out-of-bounds-write, oob, decoder, nodejs, node, clickhouse, rce, cwe-787, cvss-9-5, unauth, ringbuffer, block-switch, block-type, decodeblocktypeandlength, cve-2026-node, cve-2026-clickhouse]
---

# Brotli Decoder OOB Write → RCE（Node.js / ClickHouse 同根因）

```
根因：brotli v1.2.0 的 DecodeBlockTypeAndLength() 混淆了两种失败
影响：Node.js < 22.23.4 · ClickHouse Server（CVSS 9.5 未认证）
```

## 根因（这是整条链的灵魂）

```c
static BROTLI_INLINE BROTLI_BOOL DecodeBlockTypeAndLength(
    int safe, BrotliDecoderState* s, int tree_type) {
  brotli_reg_t max_block_type = s->num_block_types[tree_type];
  ...
  if (max_block_type <= 1) {          // block switch 非法
    return BROTLI_FALSE;              // ← 和「需要更多输入」用同一个返回值！
  }
```

`DecodeBlockTypeAndLength()` 用 `BROTLI_FALSE` 同时表达：
```
① 「需要更多输入」（可恢复，正常）
② 「非法流」（该中止）
```

而调用方 `DecodeLiteralBlockSwitch()` **是 void function**——收到的 `BROTLI_FALSE` 直接丢弃，
继续用非法状态处理后续数据 → **写越界 ringbuffer** → 堆破坏 → RCE。

**触发条件：** 恶意构造的 brotli 流只声明一个 block type，但请求 block switch。

## 打 Node.js

```
影响：Node.js < 22.23.4
入口：任何接受压缩请求体的 HTTP 服务
     （node 的 Accept-Encoding: br 处理链）
```

```bash
cd TGSEC-Qtzuu/domains/0day-exploits/gh-2026-batch/googlesky__CVE-2026-[PWD]
# 找 Node.js Brotli 那仓，看 README 里的版本与入口
head -30 README.md
```

```bash
# 指纹
node -v                              # 目标侧（若有 shell）
curl -sI https://TARGET/ | grep -iE 'x-powered-by.*node|express'
curl -sI -H 'Accept-Encoding: br' https://TARGET/ | grep -i 'content-encoding'
```

## 打 ClickHouse（未认证，CVSS 9.5）

```
AV:N/AC:H/AT:N/PR:N/UI:N/VC:H/VI:H/VA:H/SC:H/SI:H/SA:H
ClickHouse Server 的 HTTP 接口（8123）接受压缩请求体
```

```bash
cd TGSEC-Qtzuu/domains/0day-exploits/gh-2026-batch/googlesky__CVE-2026-[PWD]
head -30 README.md
ls lab/ 2>/dev/null
```

```bash
# 指纹 —— ClickHouse HTTP 接口
curl -s 'http://TARGET:8123/?query=SELECT%20version()'
# 返回 25.x.x.x 即 ClickHouse
```

## 判据

```
L1  Node < 22.23.4 或 ClickHouse 版本在受影响区间   → 面在
L2  发构造的 brotli 流 → 进程崩溃/异常重启          → OOB 成立
L3  崩溃可控 + 堆布局 → 代码执行                    → RCE
```

**注意：L1→L2 之间通常只能是 DoS。** 真 RCE 需要精确堆布局，PoC 里带 lab 的才有完整链。

## 坑

- 这是 **OOB write**，不是逻辑洞。白盒子测试能打，黑盒远程要反复试堆布局。
- ClickHouse 的 `AC:H` 说明利用复杂度高——别当一条 curl 就能 RCE。
- Node.js 的 brotli 走 `zlib` 内置模块，不是 npm 包，升级 Node 才修。
- 压缩流要先过 `Content-Encoding: br` 的入口，很多反代不转 br → 打不到。

## 关联

`nodejs-pentest`、`infra-app-rce-pack-2026`、`windows-kernel-rce-pack-2026`（同为内存破坏）。

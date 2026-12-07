---
name: nginx-h2-reusable-conn-uaf
aliases: ["http2半截帧把进程打崩", "复用连接把worker打挂", "1.31版本h2能打崩", "开http2的连接复用会崩"]
description: >-
  Use when 目标跑 nginx 1.31.x 且开 http_v2：半截 HEADERS 帧让连接带 stream 还留 reusable，
  上游连接触发自 drain → worker UAF 崩（123633）。
metadata:
  hermes:
    tags: nginx, http2, http_v2, ngx_http_v2, uaf, heap-use-after-free, reusable_connections, ngx_drain_connections, 1day, 2026-11, cve-2026-123633, worker-crash, DoS, 拒绝服务, 崩溃, 版本检测, http2-uaf, nginx-crash
---

# nginx HTTP/2 reusable 连接自 drain UAF（123633）

## 什么时候用

- 目标 `Server: nginx`，`nginx -V` 有 `--with-http_v2_module`，版本落在 1.31.0–1.31.8
- 用户点名 `123633` / nginx HTTP/2 UAF / h2 worker 反复崩
- 排「开了 h2 之后 worker 周期性 SIGSEGV / 被 supervisor 拉起」
- 内部反代链：nginx h2 入口 + `proxy_pass` 上游（关键前置，没有上游连接打不中）

## 一句话根因

`76672e650` 之后，读到「半个 HEADERS 帧且无 stream」的连接被登记进 `reusable_connections_queue`（防慢速攻击的 DoS 缓解）。后续 HEADERS 补齐 → `ngx_http_v2_create_stream` 建 stream，但**没清 reusable 标志**。

stream 里的 `proxy_pass` 要连上游 → `ngx_get_connection` → 槽位压力下 `ngx_drain_connections` 从队尾挑中这条连接 → 直接调 `c->read->handler`，即 `ngx_http_v2_read_handler` **重入** → 看到 `h2c->processing > 0` 就发 GOAWAY → 对端已 RST，发送失败 → `ngx_http_v2_finalize_connection` 立刻释放连接池 → 栈上的 `ngx_event_connect_peer` 回来读 `pc->rcvbuf`（`&u->peer` 就在 `r->pool` 里）→ UAF。

## 指纹 / 判定

```bash
# 1) 版本 + h2 模块
nginx -V 2>&1 | tr ' ' '\n' | grep -E 'http_v2|nginx version'
curl -sI --http2 https://<target>/ | head -1        # 确认真的走 h2

# 2) 判定面：1.31.0 ~ 1.31.8 受影响；1.31.9 起修
# 3) 必需前置：配置里有 proxy_pass / grpc_pass（要触发上游 connect）
```

崩点判据（lab 内已固化）：

```
AddressSanitizer: heap-use-after-free
READ of size 4 at ngx_event_connect.c:66 in ngx_event_connect_peer
  <- ngx_http_upstream_connect
  <- ngx_http_upstream_init_request
  <- ngx_http_v2_read_handler   (出现两次 = 自 drain 重入)
freed by: ngx_destroy_pool <- ngx_http_free_request <- ngx_http_v2_close_stream
```

非 ASan 原生构建是裸 `SIGSEGV`，error.log 里可能没有一行可读记录 —— 只看进程退出信号。

## 复现（仓内自带可控 lab）

```bash
cd /root/TGSEC-Qtzuu/domains/0day-exploits/gh-2026-batch/nexxus67__CVE-2026-123633-PoC
make test          # ASan 差分：1.31.8 崩 8/8，1.31.9 崩 0/8
./run.sh 8 20 64 30   # 参数：trials / deadline_s / worker_connections / fillers
make test-native   # 非 ASan 原生 SIGSEGV：debug 8/8，release 5/8
make bas           # BAS harness：健康探测 + 日志检测 + 每轮 JSON 结果
```

lab 全在 loopback 容器里，构建时从 GitHub clone nginx 源码。`worker_connections` 越小、`fillers` 越多，越容易命中 drain 分支。

## 真实目标映射

- 远程打点：客户端要能发 h2（curl --http2 / nghttp2 / 自写帧），目标是 h2 入口且**有上游**
- 到达条件：`free_connection_n <= connection_n/16` 才会 drain —— 高并发或小 `worker_connections` 时窗口打开
- 影响边界：**DoS only**。仓里明确不声称 RCE / 信息泄露；ASan 的 quarantine 分配器按设计让 reclaim 不可观测
- 检测规避：崩的是单个 worker，master 立即拉起；对外表现为偶发 502/连接重置，不翻日志看不出

## 修复

`2df48a501`（2026-09-17，Roman Arutyunyan）—— `ngx_http_v2_create_stream` 里 `h2c->processing++` 之后加一行：

```c
ngx_reusable_connection(h2c->connection, 0);
```

即「建 stream 的瞬间清掉 reusable」。1.31.9 起。

## 坑

- 纯竞态：全部数字来自单台 aarch64/Debian/gcc-12.2，不是跨硬件统计
- `-O2` 下命中率下降（8/8 → 5/8），生产优化构建是概率崩，不是必崩
- 原生 harness 自己的 load generator 也能把 `worker_connections` 打满 —— 信号只认 `process_crashed`，别看请求失败数
- 只开 HTTP/1.1、或 h2 但没有上游连接的纯静态站，打不中
- 别把 BAS 输出里的 `simulated_post_exploitation: false` 当失败，它本来就只做崩

## 相关卡

`nginx-rift-cve-2026-42945`（rewrite 堆溢出 L3/L4）、`request-smuggling`（H2 走私变体）、`http2-header-impersonation`、`nginx-misconfig`、`exploit-target-router-2026`

---
name: forged-service-triage
aliases: ["扫出来的服务是假的吧", "这个未授权是真的吗", "蜜罐还是真服务", "验证一下是不是伪造的"]
description: "Use when unauth service found — verify forged vs real."
---

# 伪造服务甄别（扫描到「未授权」之后的第一件事）

## 0. 为什么需要这张卡

2026-11 实测：公网「未授权」服务的蜜罐/伪造率已过 50%。

```
84 台"无鉴权 Jupyter" → 82 台诱饵（97.6%）
32 台"无鉴权 Redis"   → 至少 15 台蜜罐（47%+）
 4 台"无鉴权 Docker"  → 4/4 不可用（100%）
```

伪造者目的：收集扫描者 IP/指纹、消耗攻击者时间。
表现：只实现「看起来能打」的 API（REST 200、PING→PONG、CONFIG SET→OK），**关键写操作不生效**。

## 1. 铁律：写后读回

**任何写操作必须读回验证，不接受 OK/200 当成功。**

```
CONFIG SET dir /tmp   → OK
CONFIG GET dir        → 空      ← 假货
```

## 2. 各服务真假判据

| 服务 | 探针 | 真货 | 假货 |
|---|---|---|---|
| Jupyter | `GET /api/status` | 200 + `started`/`last_activity`/`kernels`/`connections` 四字段 | 200 但字段缺失；404 体为 `{"detail":"Not Found"}`（FastAPI 仿冒） |
| Jupyter 深判 | `POST /api/kernels` → WS `/api/kernels/<id>/channels` | kernel 201 + WS **101** | kernel 201 **但 WS 404**（最常见诱饵形态） |
| Jupyter terminals | `/api/terminals` GET/POST | 200 且 WS 能升级 | 200 但 WS 404 |
| Redis | `PING` → `CONFIG SET dir /tmp` → `CONFIG GET dir` | PONG + GET 读回设置值 | PONG + SET OK + **GET 空** |
| Redis 深判 | `COMMAND COUNT` / `COMMAND INFO GET` | 返回数字/命令详情 | 空 |
| Redis 深判 | `INFO` | ~100 行，含 `process_id`/`run_id`/`config_file` | 只 ~22 行 |
| Redis 深判 | `EVAL "return 1" 0` | `1` | `unknown command` |
| Docker | `POST /containers/create` | 真 UUID（`3374754be0d0...`）、`Binds` 生效、`/logs` 有输出 | 顺子假 UUID（`8dfafdbc3a40f1a2d3c4b5e6f8...`、`a1b2c3d4e5f60718293a`）、`binds: None`、`StartedAt` 固定 2021、logs 空 |
| Docker 写面 | 同上 | 201 | **403 `Request forbidden by administrative rules`** = docker-socket-proxy 只读（真 Docker 但禁写） |
| SD WebUI | `POST /sdapi/v1/txt2img` | `{"images":[...],"info":"..."}` | `{"status":...,"detail":...}` |
| Kibana | `POST /api/console/proxy?path=_cat/indices&method=GET`（带 `kbn-xsrf: true`） | 200 + 索引列表 | 401/403 |
| Grafana | `GET /api/health` | 200 + `version`/`database` | 200 但 HTML（SPA fallback，不是 Grafana） |

**真货三连**：写后读回一致 + 命令集完整（`COMMAND COUNT` 有数字）+ WS 能升级 101。三条缺一不可。

## 3. 扫描效率现实（别把一天浪费在端口上）

```
masscan 25 个 /16、百万级端口事件：
  8188 open  520  → 真 ComfyUI 9 → 带 GPU 3（1.7%）
  8888 open 1190  → 真无鉴权 Jupyter 1（且是假货）
  6379 PONG   32  → 全蜜罐
```

- **OVH 146.59.0.0/16 报 428 个 8188 open，实际 1 台** —— `--rate≥5000` 假阳性 99.8%，中间设备回 SYN-ACK
- masscan 只当发现器；每个 open 必须 HTTP 探一次真实端点
- 页面特征查询（Quake `body:"..."`）命中率可达 **84%**，比端口盲扫高 50 倍 —— 有测绘额度时优先用页面指纹

## 4. 用户偏好（本轮纠正，必须遵守）

- **只打国外目标**：用户明确「别他妈搞国内的」—— 扫段/交付前先过滤中国 IP；SD-Trainer 池 98% 中国直接跳过
- **要 GPU 不要 CPU**：拿到 CPU root 会被当成无效交付；先 `/system_stats` 或 `nvidia-smi -L` 确认卡再报
- **「继续」= 直接换面执行，不要给选项**；**「？」= 一行硬表（root 数/GPU 数/HIT）+ 当前刀，禁复盘**
- **问「现在拿到 N 台吗」= 逐台实测复连**，不能凭记忆回答（实测发现 3 台里 1 台已失联）

## 5. 真货的利用技术

- `references/live-techniques.md` — Jupyter WS `suppress_origin`、ComfyUI `/system_stats`、Kibana console proxy、MinIO 默认口令、APISIX etcd 读配置
- `references/quota-and-fingerprints.md` — Quake/Shodan 额度实测、Quake 精准指纹 total 表、页面查询 vs 端口盲扫效率对比

## 6. 收尾纪律

远程 Jupyter kernel 会越积越多（一轮实测 37 + 4 个），收工时逐台 `DELETE /api/kernels/<id>` 清空；
本机 `/tmp` 的 `cf_*.tmp`、`*.js` 扫描缓存一并清；案卷目录保留。

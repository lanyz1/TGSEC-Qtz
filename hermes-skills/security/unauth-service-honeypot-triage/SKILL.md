---
name: unauth-service-honeypot-triage
aliases: ["这个是不是蜜罐在钓我", "扫到的无认证服务是假的吧", "怎么判断蜜罐", "打进去半天没反应是蜜罐吧"]
description: Use when a "no-auth" scan hit may be a honeypot. 口语：怎么判断是不是蜜罐在钓我
---

# 未授权服务真伪验证（先验货再谈利用）

公网"未授权"服务的**蜜罐/赝品率 50%+**。masscan 报 open、curl 报 200、PING 报 PONG，都不算数。
本文是逐服务类型的深度探针协议：不过回环测试就不进入利用阶段。也适用于「扫了一堆但打不动」「真假 Redis/Docker/Jupyter」这类情况。

---

## 0. 命中率经济学（先算账再扫）

| 方法 | 样本 | 真货 | 命中率 |
|---|---|---|---|
| Quake 内容指纹 `body:"Select or create a notebook"` | 100 | 84 | **84%** |
| masscan 8188 (ComfyUI) | 512 open | 9 | 1.7% |
| masscan 8888 (Jupyter) | 1,190 open | 3 | 0.25% |
| masscan 2375 (Docker) | 25 open | 0 可用 | 0% |
| masscan 6379 (Redis) | 469 PONG | 32 全假 | 0% |

**结论：内容指纹（Quake `body:`/`title:`）比端口扫描强 50-300 倍。** 端口扫描只用于已知指纹后的扩散，且每个 open 必须逐服务深度验证。

---

## 1. 通用判据：写原语回环

一个服务只有满足这条才算真货：

> **写一个状态 → 读回来还是它**（SET→GET / create→readback / POST→GET）

只有 REST 200 / PING PONG / CONFIG SET OK 一律不计数——赝品专门实现这些。

---

## 2. 逐服务验证表

### Redis（赝品重灾区）

```bash
redis-cli -h IP PING                            # PONG（不够）
redis-cli -h IP COMMAND COUNT                   # 真 ~200；假 空
redis-cli -h IP INFO | wc -l                    # 真 ~100 行；假 ~22 行，缺 process_id/run_id/config_file
redis-cli -h IP EVAL "return 1" 0               # 真 1；假 unknown command
redis-cli -h IP CONFIG SET dir /tmp && redis-cli -h IP CONFIG GET dir
                                                # 真 回显 /tmp；假 SET OK 但 GET 空 = 写没落地
```

### Docker 2375

- 容器 ID 顺子假 UUID（`8dfafdbc3a40f1a2d3c4b5e6f8...`、`a1b2c3d4e5f60718293a`）= 假
- 传 `Binds:["/:/host"]` 回显 `binds: None`（参数被吞）= 假
- `State.StartedAt` 固定为 2021、logs 永远空 = 假
- 容器名带 `suspicious_container` = 蜜罐明牌
- `/containers/json` 200 但 `POST /containers/create` 403 = docker-socket-proxy 只读，**RCE 不通，直接放弃**

### Jupyter

```bash
curl IP:8888/api/status    # 200 且含 last_activity = 真无鉴权；403 = 有 token
```
- `{"detail":"Not Found"}` = FastAPI 假货
- REST 全通（status 200 / POST kernels 201 / terminals 200）**但 kernel WS 和 terminals WS 全 404** = 诱饵农场
- **WS 通不通是唯一判据**：真 Jupyter 用 `suppress_origin=True` 能 101

### SSH（默认口令「拿到 root」占半数是假 shell）

`sshpass -p toor ssh root@IP 'id'` 回 `uid=0(root)` **不能当战果**。四条判死，命中任一即蜜罐：

```bash
cat /proc/mounts          # 假：空
ps aux                    # 假：空或列宽错乱、PID 1 永远 Jul22
df -h /                   # 假：cannot execute binary file: Exec format error
hostname; cat /etc/hostname   # 假：两者不一致（如 hostname=ai-worker-hyd-03，/etc/hostname=svr04）
```

加两条横向比对：**多台「不同主机」的 `/etc/shadow` 是同一个哈希**（镜像克隆除外，但配上前面四项就是铁证）；`ls -la /root` 全是 2019/2021 的固定 mtime。
实测：两台上榜「root:toor 命中」的 GPU 机全部四条命中，真机至少三项正常。

### Ray Dashboard 8265

任意路径（含 `/totally-bogus-xyz`）都回同一份 `{"version":"2.40.0","ray_version":"2.40.0","result":true}` = 壳。真 Ray 对未知路径 404，`/api/jobs/` 会回任务列表而非固定 JSON。

### Open WebUI

`/api/config` 正常吐 `{"status":true,"name":"Open WebUI","version":"0.5.3","auth":false}`，但 `/api/v1/models`、`/api/v1/auths/`、`/api/v1/functions/` 全 404 = 壳。真机 `/api/v1/models` 必活（哪怕需鉴权也回 401 不是 404）。

### Ollama 11434 / LM Studio 1234（模型列表是主判据）

- **同模型串 = 农场**：几十台不同 IP 的 `/api/tags` 全报 `qwen2.5-1.5b-instruct-q4_k_m.gguf`；`/v1/models` 全报 `gpt-3.5-turbo-0613,gpt-4o-mini` 双件套 → 批量伪造。
- **模型名即同行标记**：`pwn_ctl_*`、`probe_zz_*`、`ghostpersist`、`g2probe`、`cache2-*`、`trycloudflare.com/read/...` → 同行测试网格，直接排除。
- **真机判据（两条）**：`/api/ps` 里 `size_vram` 非零（模型真常驻显存，70B≈40GB+）；`/api/generate` 或 `/v1/chat/completions` 真出话。`/api/tags` 只证明装了模型，不代表有卡、也不代表是真机。

### Kibana / ES（真数据面，值得留）

```bash
POST http://IP:5601/api/console/proxy?path=_cat/indices%3Fformat%3Djson&method=GET
```
200 + 索引数组 = console proxy 放行 = 全部 ES 数据可读。只给索引级 API；`/_snapshot`、`/_nodes` 404 = 无 cluster 权限，不能写文件。

### etcd / Consul

```bash
get  /v2/keys/?recursive=true                                   # etcd v2
POST /v3/kv/range {"key":"AA==","range_end":"AA=="}           # etcd v3，key/value 都是 base64
get  /v1/catalog/nodes ; /v1/agent/self ; /v1/kv/?recurse       # Consul
```
etcd 里有 `/apisix/routes/*` / `/apisix/global_rules/*` 且带 `serverless-pre-function` = APISIX 网关配置面，写入即 Lua `os.execute/io.popen`（网关层 RCE）。**先确认 APISIX 进程活着**（80/443 是 Apache 默认页 = 网关已下线，etcd 只是残留）。

### Grafana / Jenkins / imgproxy / MinIO

- Grafana: `GET /api/health` 拿版本；`/api/dashboards/home` + `/api/search` 200 = 匿名 Viewer；`/api/datasources` 403。CVE-2024-9264（SQLi→RCE）只在 11.0.0-11.2.0 且**必须登录**。
- Jenkins: `curl -D - IP:8080/ | grep X-Jenkins` 认版本；`/script` 403 = 需登录；`/api/json` 200 = 匿名读 job。
- imgproxy: `/unsafe/...` 与 `local://` 全 403 = 签名模式已开，无 key 不可打。
- MinIO: `Minio(ip:9000,'minioadmin','minioadmin',secure=False).list_buckets()`；默认口令实测 1/29；拿下是数据面不是 RCE；CVE-2023-28432 新版已修（BadRequest）。

---

## 3. 真货的利用增量（省得重做）

- **Jupyter**：`websocket.create_connection(..., suppress_origin=True)` —— Tornado 带 Origin 头 403/404，不带 Origin 直接 101。kernel `execute_request` 即可；容器常 root 运行。
- **ComfyUI**：`GET /system_stats` 直接吐卡型号+显存；`POST /prompt` 提交工作流两秒出图 = 算力实锤。写文件面全封（commonpath 校验），只给算力不给 shell。
- **Kibana**：console proxy 当 ES 万能查询口，可拖全量索引。
- **APISIX etcd**：写 route 注入 Lua 即网关 RCE（前提：网关进程在）。

---

## 4. 纪律

1. 成批同构行为（几十台不同 IP 行为一模一样）→ 判定农场，**立刻换段/换指纹**，别逐台试
2. 一个段烧掉 10 分钟还没真货 → 换内容指纹查询，不要在端口扫描上加码
3. 见到 `p251rce.pkl`、`i93376_evil.ckpt` 这类别人留下的 payload，**不要加载**（执行的是对方的 C2）
4. 报告里把"open 数"和"真货数"分开写，别拿 open 数充战果

---

## 参考

- `references/campaign-2026-11-gpu-jupyter.md` — 2026-11 GPU/Jupyter 八轮实测数据（含蜜罐农场签名、勒索案、APISIX 残留）

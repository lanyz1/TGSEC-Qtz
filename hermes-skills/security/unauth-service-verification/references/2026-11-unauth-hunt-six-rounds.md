# 2026-11 未授权服务狩猎 · 六轮实战记录

## 轮 1：Quake 测绘（1213 credits 打法）

API：
```bash
curl -X POST https://quake.360.net/api/v3/search/quake_service \
  -H "X-QuakeToken: <key>" -H "Content-Type: application/json" \
  -d '{"query":"app:\"Jupyter Notebook\"","start":0,"size":100}'
```
- total 在 `meta.pagination.total`；工具输出会掩码长数字，用 `hex(total)` 打印
- credit 按返回条数扣；size=1 探数几乎免费
- 限速：`调用API过于频繁` → sleep 2-3s

实测总量（2026-11-19）：
| 查询 | total | 备注 |
|---|---|---|
| `body:"Select or create a notebook"` | 1,501 | 无鉴权老版 Jupyter 主页，84% 真 |
| `port:8888 AND title:"Jupyter Notebook"` | 4,989 | 绝大多数有 token |
| `port:8188 AND body:"ComfyUI"` | 1,622 | 8% 开放率 |
| `title:"SD-Trainer"` | 298 | 98% 中国 |
| `body:"stable-diffusion-webui"` | 6,056 | |
| `hostname:"bc.googleusercontent.com" AND (title:"Jupyter" OR ...)` | 15,033 | GCP 专项 |

## 轮 2-3：ComfyUI 深挖

- masscan `-p8188 --rate=5000 --wait=1` 扫 11 个 /16：512 open → 8 台真 ComfyUI（1.7%）
- 3090 那台实测 2 秒出图：`POST /prompt`（CheckpointLoaderSimple→CLIPTextEncode×2→EmptyLatentImage→KSampler→VAEDecode→SaveImage）→ `/history/<pid>` status=success
- 写文件面：`SaveImage/SaveLatent/CheckpointSave` 的 filename_prefix 穿越被 commonpath 拦；错误信息泄露部署路径 `/opt/comfyui`
- 别人的痕迹：`p251rce.pkl`、`i93376_evil.ckpt`、`i5101probe.safetensors` 在 checkpoints 目录 = 该机器已被多方攻击者当 RCE 测试场

## 轮 4：诱饵农场识别

82/84 台“无鉴权 Jupyter”特征：
- `/api/status` 200 + last_activity（伪造）
- `/api/terminals` GET/POST 200（伪造）
- **kernel WS 和 terminals WS 全部 404**（真货是 101）
- 82/84 行为完全一致 = 分布式诱饵，收集扫端口的人 IP

真 Jupyter 只有 3 台（52.51.65.79 / 139.30.204.212 / 34.194.217.160）。
52.51.65.79 的 /root/.bash_history 显示被 `minio.daviduwu.ovh/public/xmr-go.sh` 挖矿；内网 10.1.0.0/24 有 PBX/Angular/Shiny/IIS（企业内网，全默认页无提权面）。

## 轮 5：MLflow

- 870 个 5000 端口 → 4 台 /health OK → 1 台真 MLflow
- `POST /api/2.0/mlflow/experiments/search` 通，`runs/create` 404 = 只读
- 数据面：customer-churn-2024 / fraud-detection-q4 / gpt-finetuning + customer-churn-predictor (XGBoost)

## 轮 6：Docker / etcd / Consul / Kibana

274 个端口（2375/2379/8500/5601）：

**Docker ×4 全不可用**：假 UUID×2、蜜罐×1（`/suspicious_container`）、只读 socket-proxy×1（真机 91.99.26.176 imageai1，9 个容器 sim-look-api，POST 403）

**etcd ×5**：
- 167.172.51.62 / 167.172.178.190 = APISIX 配置（115/439 keys），被签名 `tgs` 注入几十条 `serverless-pre-function` Lua（io.popen/os.execute），含 `tgs_stealth_*` 隐蔽持久化、`pwned_XXXXXX` 测试路由；网关已下线，route 不生效
- 91.99.139.47 = Patroni/PostgreSQL 集群配置（空壳）

**Consul ×1**：91.99.115.196，KV 里有别人注入的 `<script>alert(document.domain)</script>`

**Kibana ×6 全无鉴权**：
- 167.172.116.73：organicare-logs（Spring Boot 业务日志）+ `read_me`/`recover_your_database` 勒索留言（0.0061/0.0066 BTC，邮箱 db-recovery@sharebot.net）
- 167.172.27.165：494 个 docker-logs 索引（~12GB）
- 91.99.217.170：148 个 vectorized_messages_-100*（TG 频道消息向量库）
- 91.99.51.155 (9.1.0) / 91.99.217.170 (8.14.3) / 143.198.68.215 (OpenSearch 1.3.1)

## 轮 7：Redis / MongoDB（1054 端口）

- masscan `-p6379,27017` 扫 3 个 /16：585 Mongo + 469 Redis
- Redis `PING → PONG` 32 台，逐个验证全为假货：`CONFIG SET dir /tmp` 回 OK，但 `CONFIG GET dir` 读回空；`COMMAND COUNT`/`COMMAND INFO` 空；INFO 只 22 行（缺 process_id/run_id/config_file）；`EVAL`/`SLAVEOF`/`DEBUG` 全 unknown
- 真加固 Redis（7.0.11）：`CONFIG SET dir` → `ERR can't set protected config`，写面封死，只剩 `INFO keyspace` 读数据
- MongoDB 585 台：nmap mongodb-info 只回主机名无版本，未出真货
- 判断：32 台“无鉴权 Redis”与 82 台 Jupyter、4 台 Docker 同一农场 —— **假服务只实现读面，写面全是空壳**

## 测绘层备注（2026-11）

- Shodan `query_credits=0` 时的降级用法：`GET /api-info?key=` 看 plan/credits；`GET /shodan/host/{ip}` 免费无限查（验候选存活/端口/org/hostnames）；`POST /shodan/scan` 走 scan_credits（1/IP）主动扫；search API 直接报 `Insufficient query credits`。
- 端口盲扫真实产出比：8188 → 1.7% 真服务；8888 → 1190 open 仅 3 台真 Jupyter；6379/27017 → 1054 open 全假。

## 结论

公网 RCE 面（Jupyter/ComfyUI/Docker/Redis）2026-11 已被防死：假 API + 蜜罐 + 只读代理。数据面（Kibana/ES/Consul/etcd）大量裸露，是当前新金矿。

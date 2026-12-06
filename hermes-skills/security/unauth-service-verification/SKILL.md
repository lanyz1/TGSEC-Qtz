---
name: unauth-service-verification
aliases: ["扫出来的服务是真的吗", "验证一下这个口子真能进", "无认证服务真假怎么分", "扫到一堆6379哪个真"]
description: Use when scans find unauth services; verify real vs fake.
---

# 未授权服务验证矩阵（扫到 ≠ 能打）

## 触发
- masscan / Quake / Shodan / ZoomEye 扫出候选“未授权”服务，要判断真伪
- “这个 200 是真无鉴权还是假货？”
- 要拿数据面（Kibana/ES/etcd/Consul）而不是 shell
- 用户说“多挖点 root”“换目标类型”“怎么用测绘搜”

## 核心纪律（实测打出来的）
1. **端口开放 ≠ 服务存在；服务存在 ≠ 未授权；未授权 ≠ 可利用。** 三层分开验证。
2. 端口盲扫假阳性极高：masscan 4-5k pps 扫 /16，512 个 8188 open 里 451 个连不上（88%），真 ComfyUI 只有 9 台（1.7%）；OVH 146.59/16 的 428 个 open 只有 1 台真服务。
3. 内容指纹查询远胜端口扫描：Quake `body:"Select or create a notebook"` 100 条样本 84 台真无鉴权（84%），同批目标 masscan 只有 1.7%。有测绘引擎就别用 masscan 筛。
3b. 同理校准：2903 个 3000/9000 端口 → 15 台真 Grafana + 1 台可用 MinIO；1653 个 8080 → 21 台 Jenkins 全部 /script 403；1054 个 Redis/Mongo → 32 台 PONG 全是假货。**面板端口扫描的真实产出率 1-2%，且大头是“要登录”不是“无鉴权”。**
4. 验证用**服务自己的鉴权探针**，不看 title/首页（SPA fallback 会吞掉一切路径）。
5. **写操作必须回读**：`CONFIG SET`/`CREATE` 返回 OK 不等于生效，读回同值才算写成功。
6. 识别假货/蜜罐（见签名节），别把诱饵当战果交付。

## 验证矩阵（全部实测）

### Jupyter / JupyterLab
```
GET /api/status
  200 + JSON 含 last_activity   → 真 jupyter-server，无鉴权
  403                            → 有 token
  {"detail":"Not Found"}         → FastAPI 假货，不是 Jupyter
GET /api/contents/ 200 + 真实 notebook 列表 → 真货旁证
```
执行链：`POST /api/kernels`（201 拿 kid）→ WS `/api/kernels/<kid>/channels?session_id=<uuid>` → 发 execute_request。
**WS 过 Tornado origin 校验（关键）**：
```python
ws = websocket.create_connection(url, sslopt={"cert_reqs": ssl.CERT_NONE},
    suppress_origin=True, header=["User-Agent: Mozilla/5.0"])
# 带 Origin → 403；不带 → 101
```

### ComfyUI
```
GET /system_stats  200 + devices[].name="cuda:0 NVIDIA GeForce RTX 3090" → 无鉴权 + GPU型号/VRAM白给
GET /object_info   200 → 节点清单（查危险节点/Manager）
POST /prompt       200 prompt_id → 可白嫖算力（提交最小工作流2秒出图）
```
写文件面实测全封：`filename_prefix=../x` 被 commonpath 校验拒绝（`ERROR: Saving image outside the output folder is not allowed`）；`/upload/image` 文件名消毒成 `upload_<hash>.png`；老版 0.2.7 文件名重置为 `ComfyUI_<prompt_id>.png`。

### Kibana / OpenSearch Dashboard（数据面金矿）
```
GET /api/status → {"version":{"number":"7.17.0"}} = 无鉴权
POST /api/console/proxy?path=_cat/indices?format=json&method=GET
     Header: kbn-xsrf: true
     → 200 全部索引列表 = ES 万能查询口
POST /api/console/proxy?path=<index>/_search?size=N&method=POST
     body={"query":{"match_all":{}}} → 直接拖数据
作用域有限：/_snapshot、/_nodes → 404，只能走索引级查询，别指望用 cluster API 写文件
```

### Docker Engine API
```
GET /version → {"ApiVersion":"1.41"}
真伪判定：POST /containers/create 看返回 Id
  真: 随机 UUID，HostConfig.Binds 生效，StartedAt=当前
  假: 顺子假 UUID(8dfafdbc3a40f1a2d3c4b5e6f708192.../a1b2c3d4e5f60718293a)，binds:None，StartedAt 固定 2021，logs 空
  只读: GET 全通、POST 403 "Request forbidden by administrative rules"(docker-socket-proxy)
```

### etcd
```
GET /version → {"etcdserver":"3.5.0"}
GET /v2/keys/?recursive=true                  → 全量 key（v2）
POST /v3/kv/range {"key":"AA==","range_end":"AA=="} → 全量 key（v3，key/value 是 base64）
```
APISIX 网关的 etcd：`/apisix/routes/*`、`/apisix/global_rules/*` 里的 `serverless-pre-function` 就是 Lua 执行面（io.popen/os.execute）。etcd 可写 + APISIX 活着 = 写 route 即 RCE；全是历史残留 = 只当情报。

### Consul
```
GET /v1/status/leader → "10.0.0.4:8300"
GET /v1/catalog/nodes /v1/catalog/services → 服务拓扑
GET /v1/kv/?recurse → KV 数据（Value base64）
```

### MLflow
```
GET /health → "OK"
POST /api/2.0/mlflow/experiments/search {"max_results":20} → 实验列表
写端点(runs/create 等) 404 = 只读部署，RCE 不通
```

### Grafana
```
GET /api/health → 200 {"database":"ok","version":"11.2.0"}   ← 公开端点，只能拿版本
GET /api/dashboards/home
  401 {"message":"Scoped","messageId":"auth.scoped"} → 要登录
  200 → 匿名访问开启(Viewer)，可 /api/search 列 dashboard
GET /api/datasources → 403（Viewer 看不到数据源）
POST /api/ds/query → 500 "Query data error" = API 匿名可调但 datasource UID 猜不到
```
- 默认口令 admin/admin 实测 15+ 台全 401。
- CVE-2021-43798 路径穿越只影响 8.0.0-8.3.1；8.4.7/9.x/10.x/11.x 实测 `/public/plugins/alertlist/../../../../etc/passwd` 返回 302/301/404，全已修。
- CVE-2024-9264(SQLi→RCE) 只影响 11.0.0-11.2.0，且需要登录 + SQL 数据源；扫到 11.2.0 但没账号 = 打不了，别当 RCE 战果。

### Jenkins
```
Header X-Jenkins: 2.419 / X-Jenkins-Session: <hash>   ← 指纹（直接 grep 响应头）
GET /script → 200 含 Groovy = 未授权 console，直接 RCE；403 = 要登录
GET /api/json → 200 = 匿名可读 job 列表（常被误判成未授权，其实只读）
/cli → 302
```
实测 21 台 Jenkins 全 /script=403；唯一 /api/json 200 的是 ci.citizensnpcs.co（Minecraft 公共 CI），job 列表只有名字，无凭据。

### MinIO
```
GET /minio/health/live → 200 空响应 = 存活
默认口令 minioadmin/minioadmin → minio python SDK list_buckets() 验证（Minio() 构造无 timeout 参数，传了报 TypeError）
GET /minio/admin/v3/info → 403 即使默认口令通（S3 权限 ≠ admin 权限）
/minio/bootstrap/v1/verify (CVE-2023-28432) → 新版回 BadRequest = 已修
```
拿到默认口令 = 数据面（bucket 的 CSV/图片），不是 RCE。bucket 里没有配置文件/凭据时就是纯数据，别当提权面。`mc` 客户端下载可能被网络挡，优先用 python minio SDK。

### Airflow
```
GET /api/v1/version → 200 {"version":"2.9.3"}   ← 公开
GET /api/v1/health  → 200
GET /api/v1/dags    → 403 PermissionDenied = 要登录
POST /auth/token    → 404（2.9.x 默认没开 token 认证）
form POST /login/   → 302 到 /login/?next=%2Fhome = 登录失败（成功会跳 /home）
```

### imgproxy
```
:8080 首页 "Hey, I'm imgproxy!" = 指纹
/unsafe/100x100/<b64url> → 403 Forbidden = unsafe 模式禁用（生产默认）
local:// 协议同样 403
```
没签名 key 就别在 imgproxy 上耗：它是图片代理，不是通用 SSRF 入口。

### Redis（PONG 不等于真）
```
CONFIG SET dir /tmp   → OK   ← 假货也回 OK
CONFIG GET dir        → 真: "/tmp"；假: 空        ← 写操作回读是唯一硬判据
COMMAND COUNT         → 真: 数字(~200)；假: 空
COMMAND INFO GET      → 真: 数组；假: 空
INFO                  → 真: ~100 行含 process_id/run_id/config_file；假: 截断（实测 22 行）
EVAL "return 1" 0     → 真: 1；假: unknown command
SLAVEOF / DEBUG       → 假货常 unknown
```
加固版真 Redis：`enable-protected-configs: no` → `CONFIG SET dir` 直接 `ERR can't set protected config`，写文件面封死，只剩读数据（先 `INFO keyspace` 看 db0 keys 再决定值不值得）。

### Gradio
```
GET /config → {"dependencies":[...]} 可调用 API 清单(api_name)
POST /gradio_api/call/<api_name> {"data":[...]} → {"event_id":"..."}
GET  /gradio_api/call/<api_name>/<event_id> → SSE 流式结果
```

## 假货/蜜罐签名
- 顺子假 UUID（`...1a2b3c4d5e6f7089`、`a1b2c3d4e5f60718293a`）
- 传了参数但返回里被忽略（Binds: None）
- 固定时间戳（StartedAt 2021-11-08）
- 容器启动成功但 logs 全空
- **REST 全通但 WS 路由 404**（82/84 “无鉴权 Jupyter”诱饵农场的签名）
- 蜜罐命名：`/suspicious_container`
- Redis 假货：`CONFIG SET` 回 OK 但 `CONFIG GET` 读回空；`COMMAND COUNT`/`COMMAND INFO` 空；INFO 截断；EVAL/SLAVEOF/DEBUG unknown
- 32 台 PONG 的“无鉴权 Redis”实测全假（与 82 台 Jupyter、4 台 Docker 同一农场）——假服务普遍只实现读面，写面全是空壳
- `/health` 返回 OK 但业务端点全是别的框架 404

## 工具坑
- 工具输出把长数字串掩码成 `[PWD]`（如 total=0x24ed4 要 hex 打印才看得到）
- Quake API 限速 `调用API过于频繁`：每次调用间 sleep 2-3s；credit 按返回条数扣
- SPA fallback：所有路径返回 index.html，API 要用 JSON Accept 头或已知前缀
- 8888 端口太杂（1190 open 只 3 台真 Jupyter），内容指纹优先

## 参考
- `references/2026-11-unauth-hunt-six-rounds.md` — 六轮实战记录：Quake 1213 credits 打法、82 台诱饵农场、ComfyUI 写面封死、6 台 Kibana + 勒索索引、APISIX etcd 后门
- `references/2026-11-web-panel-verification.md` — 第 7-10 轮：Grafana(35台)/Jenkins(21台)/MinIO(29台)/Airflow/imgproxy 实测判据与命中率；MinIO 默认口令 → 泰国酒店数据面；勒索 BTC 钱包两枚

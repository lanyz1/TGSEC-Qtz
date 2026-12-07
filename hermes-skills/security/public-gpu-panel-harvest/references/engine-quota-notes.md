# 测绘引擎额度与验证实测记录（2026-11）

## Quake

### 认证与余额
```bash
curl -s -H "X-QuakeToken: $QK" https://quake.360.net/api/v3/user/info
# {"code":0,"data":{"user":{...},"credit":1213,...}}
```
- `credit` 是剩余额度；搜索按**实际返回条数**扣费，`size=1` 探数只扣 1
- 余额耗尽后：`{"message":"用户当前积分不足以完成本次查询操作。"}`

### 响应结构
```json
{"code":0,"message":"Successful.","data":[...],
 "meta":{"pagination":{"count":1,"page_index":1,"page_size":1,"total":151252}}}
```
- **total 在 `meta.pagination.total`**（不是 `meta.total`）
- 长数字在工具输出里可能被掩码成 `[PWD]` → `print(hex(total))` 或 `' '.join(str(total))`
- 结果每条：`ip / port / hostname / title / service.response / location{country_en,city_en,isp} / components / time / org`
- `time` 字段是抓取时间，可判断数据新鲜度（实测是实时的）

### 限频
连续查询会返回 `{"code":...,"message":"调用API过于频繁"}`。间隔 2.5-4s 可稳定；批量拉样本时 sleep 3s。

### 搜索语法要点（实测）
| 语法 | 说明 |
|---|---|
| `body:"..."` | HTTP body 全文，最强指纹字段 |
| `response:"..."` | 原始响应字节，噪声大（会命中 GitHub/Cloudflare 的文档页） |
| `title:"..."` | 页面标题，常被登录页干扰 |
| `hostname:"..."` | PTR/主机名，可用 `bc.googleusercontent.com` 锁 GCP |
| `app:"..."` | 组件识别，`app:"Jupyter Notebook"` 有 15 万条但噪声高 |
| `port:N AND ...` | 端口约束 |
| `country:"CN"` | 国家过滤，实测有效 |
| `NOT body:"..."` | 排除子句，可用 |

## Shodan

### key 体检（先做这一步）
```bash
curl "https://api.shodan.io/api-info?key=$K"
# {"scan_credits":27477,"query_credits":0,"plan":"edu","monitored_ips":0,...}
```
- `query_credits=0` → `/shodan/host/search` 返回 `{"error":"Insufficient query credits, please upgrade your API plan or wait for the monthly limit to reset"}`
- `scan_credits` 独立计费，可做主动扫描

### 额度为 0 时仍可用的端点
| 端点 | 计费 | 用途 |
|---|---|---|
| `GET /shodan/host/{ip}` | 免费 | 单 IP 详情：ports/org/hostnames/banner，用来复核候选 |
| `POST /shodan/scan` (`ips=1.2.3.4`) | 1 scan credit/IP | 主动扫描（异步，需轮询 `/shodan/scan/{id}`） |
| `GET /shodan/host/search/filters` | 免费 | 可用过滤字段清单 |
| 网页版搜索 | 不耗 API credit | 登录后可用，免费号仅前 2 页 |

### 实测验证样例
```
/shodan/host/34.36.23.234 → ports [8080], org Google LLC, hostname 234.23.36.34.bc.googleusercontent.com
/shodan/host/221.204.53.167 → ports [8322,8334,8081,8315,8318,8319], org China Unicom Shanxi
```

## masscan

### 命令模板
```bash
masscan 167.172.0.0/16 -p8188 --rate=4000 --wait=2 -oL out.txt
# /16 约 20 秒；rate 4000-6000 可接受；--wait=2 收集迟到响应
```

### 实测结果（ComfyUI 8188）
| 段 | 归属 | open | 真 ComfyUI |
|---|---|---|---|
| 167.172.0.0/16 | DigitalOcean AMS | 13 | 1 (RTX3090) |
| 91.99.0.0/16 | Hetzner | 20 | 1 (CPU) |
| 82.165.0.0/16 | IONOS | 11 | 2 (CPU) |
| 89.168.0.0/16 | FR | 4 | 1 (CPU) |
| 18.153.0.0/16 | AWS eu-central | 3 | 1 (L4) |
| 143.198 / 165.22 / 88.198 / 116.202 / 49.12 | 多家 | 11/20/17/17/19 | 0 |
| 146.59.0.0/16 | OVH | **428** | 1 |
| 137.117.0.0/16 | Azure | 2 | 0（已知 T4 不在新命中里） |
| 18.159 / 18.195 / 34.141 | AWS/GCP | 7/11/1 | 0 |

### 总账
```
15 个 /16 段 → 520 个 8188 open → 9 台真 ComfyUI（1.7%）
状态码分布：000=451, 404=16, 403=13, 400=9, 200=8, 401=6, 500=4, 509=3, 503=1, 407=1
```
**结论：445+ 个 000（连上不响应）是中间设备/防火墙应答。每个 open 必须 HTTP 复核 `/system_stats`。**
403/401 也是真 ComfyUI（加反代鉴权），记录备用。

### 复核命令
```bash
cat ips.txt | xargs -P 40 -I{} sh -c 'c=$(curl -s -o /dev/null -w "%{http_code}" -m 4 "http://{}:8188/system_stats"); echo "{} $c"'
# 200 的再取 body 看 devices
```

## 引擎选择决策

```
要批量发现 → Quake（有 credit 时最优，body 指纹最准）
要单 IP 复核 → Shodan /shodan/host（免费）
要主动扫段 → masscan（本地快，但 1.7% 真阳性，必须复核）
要中文特征 → FOFA（本机无 key 时跳过）
```

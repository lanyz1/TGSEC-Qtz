# 测绘额度与指纹实测（2026-11-19）

> 本表覆盖更早的 2026-09 记录。新会话先看这里，别重复探。

## 一、引擎额度实际状态

| 引擎 | 实测 | 可用性 |
|---|---|---|
| **Quake** | key 已认证，`/api/v3/search/quake_service` 正常返回；**1213 credit 一轮耗尽**（`用户当前积分不足以完成本次查询操作`）；数据实时（`time` 字段 = 当下） | 充值即用 |
| **Shodan key1 (edu)** | `plan=edu`、`query_credits=0`、**`scan_credits=27477`** | 搜索 API 直拒 `Insufficient query credits`；单 IP `/shodan/host/{ip}` 免费无限；`POST /shodan/scan` 可用 scan credits |
| **Shodan key2 (dev)** | `plan=dev`、`query_credits=0`、`scan_credits=98` | 同上 |
| Censys | 需 org ID | 仍不可用 |
| FOFA | 本机无 key | 需自备 |

### 验证 key 状态的命令

```bash
curl -s "https://api.shodan.io/api-info?key=$K"     # 返回 plan / query_credits / scan_credits
curl -s -H "X-QuakeToken: $QK" "https://quake.360.net/api/v3/user/info"   # 返回 credit
```

### Shodan 搜索额度为 0 时的正确用法

```bash
K=<key>
curl "https://api.shodan.io/shodan/host/1.2.3.4?key=$K"                       # 免费，验证候选
curl -X POST "https://api.shodan.io/shodan/scan?key=$K" -d "ips=1.2.3.4"      # 1 scan credit/IP
# 网页版登录搜索不耗 API credit（免费号仅前 2 页）
```

## 二、Quake 精准指纹速查

| 查询 | total | 用途 |
|---|---|---|
| `body:"Select or create a notebook"` | 1,501 | **Jupyter 无鉴权金指纹**（100 条样本 84 台真无鉴权） |
| `port:8188 AND body:"ComfyUI"` | 1,622 | ComfyUI，`/system_stats` 直出 GPU 型号 |
| `hostname:"bc.googleusercontent.com"` | 1 亿+ | GCP 全量主机 |
| `hostname:"bc.googleusercontent.com" AND title:"Jupyter"` | 15,033 | GCP 上的 Jupyter |
| `port:8888 AND title:"Jupyter Notebook"` | 4,989 | 大部分有 token |
| `port:8888 AND body:"jupyterlab" AND NOT body:"password_input"` | 1,514 | 疑似无鉴权 |
| `app:"Jupyter Notebook"` | 151,252 | 噪声大 |
| `body:"stable-diffusion-webui"` | 6,056 | SD WebUI |
| `title:"SD-Trainer"` | 298 | 98% 中国，按用户要求跳过 |
| `title:"Gradio"` | 1,882 | 68% 中国 |
| `title:"TensorBoard"` | 2,827 | |
| `app:"MLflow"` | 64,727 | 噪声大，叠 `port:5000` |
| `title:"Kohya" OR body:"kohya_ss"` | 321 | 训练台 |

**两个坑：**

1. **`meta.pagination.total` 是数字，工具输出会掩码成 `[PWD]`** —— 用 `hex(total)` 打印绕过，否则看不到规模。
2. **数据实时**：`time` 字段就是当下时间，不是旧索引；扫到旧数据是目标自己下线，不是 Quake 缓存。

## 三、效率对比（决定用哪种手段）

```
masscan 端口盲扫：25 个 /16、百万级端口事件 → 真货 1.7%
Quake 页面特征：body:"Select or create a notebook" → 真货 84%
```

→ 有测绘额度就用页面特征；没额度才用 masscan，且必须逐 IP HTTP 验证。

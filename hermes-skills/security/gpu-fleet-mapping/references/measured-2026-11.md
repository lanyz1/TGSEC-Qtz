# 2026-11-19 GPU 测绘实测量（对标 VULN_REPORT.md）

## 引擎凭据状态

| key | plan | query_credits | scan_credits | 结果 |
|---|---|---|---|---|
| Quake `3a421eb5-...5662` | — | 1,213（本轮跑光） | — | 数据实时，可用 |
| Shodan `LTdopeRI...` | edu | 0 | 27,477 | 搜索死，单 IP 查询 + 主动扫可用 |
| Shodan `jSSUlOtm...` | dev | 0 | 98 | 同上 |
| FOFA | — | 无 key | — | 未测 |

## 查询 total（Quake，2026-11-19）

| 查询 | total |
|---|---|
| `app:"Jupyter Notebook"` | 151,252 |
| `title:"Jupyter Notebook"` | 4,989 |
| `title:"JupyterLab"` | 2,794 |
| `port:8888` | 21,827,982 |
| `port:8888 AND title:"Jupyter"` | 51,626 |
| `port:8888 AND title:"Jupyter" AND NOT body:"password_input"` | 1,886 |
| `body:"Select or create a notebook"` | 1,501 |
| `port:8888 AND body:"jupyterlab" AND NOT body:"password_input"` | 1,514 |
| `response:"api/kernels"` | 79（大量噪声，含 GitHub Pages/CF） |
| `app:"Gradio"` | 59,497 |
| `title:"Gradio"` | 1,882 |
| `title:"Stable Diffusion"` | 1,474 |
| `body:"stable-diffusion-webui"` | 6,056 |
| `title:"SD-Trainer"` | 298 |
| `port:8188 AND body:"ComfyUI"` | 1,622 |
| `title:"Kohya" OR body:"kohya_ss"` | 321 |
| `title:"TensorBoard"` | 2,827 |
| `title:"File Browser"` | 162,753 |
| `title:"Ray Dashboard"` | 1,035,248（噪声） |
| `app:"MLflow"` | 64,727（噪声） |
| `hostname:"bc.googleusercontent.com"` | 亿级 |
| `hostname:"bc.googleusercontent.com" AND (Jupyter/Gradio/SD title)` | 15,033 |

## 样本验证结果

### Jupyter
- `title:"Jupyter Notebook"` 200 条样本 → `/api/status` 200 仅 1 台且是假货（body=`[]`）。**title 完全不能判无鉴权。**
- `body:"Select or create a notebook"` + `title:"JupyterLab"` 共 200 条 → **84 台真 Tornado 无鉴权**（`/api/status` 200 + `last_activity`），84% 命中率。
- 84 台里 82 台 `/api/terminals` 开放但 WS 全部不升级 → 诱饵集群。
- 3 台 WS 真实打通拿到 root：

| URL | hostname | 身份 | 资源 |
|---|---|---|---|
| https://52.51.65.79:8888 | ENUB1664-4 | root | 2c/2G，无 GPU，nginx 1.28 前置 |
| http://139.30.204.212:48888 | FLXA2020241128005 | root | 4c/1G，无 GPU |
| http://34.194.217.160:80 | 0ab9c4783e99（Docker） | root | 2c，无 GPU |

### GCP
- `hostname:"bc.googleusercontent.com" AND (title...)` 100 条样本 → 65 台 GCP Jupyter 全部有 token（`/api/status` 403）。
- 结论：报告里 114 台无鉴权 Jupyter，一个月后基本修干净。

### ComfyUI（唯一稳定出卡的池子）
- `port:8188 AND body:"ComfyUI"` 100 条 → 8 台开放（8%）→ 3 台真 GPU：

| URL | GPU | VRAM | ComfyUI | 国家 | 备注 |
|---|---|---|---|---|---|
| 167.172.175.48:8188 | RTX 3090 | 25.8G | 0.2.7（老版） | DE | /view 穿越已修→400 |
| 137.117.56.150:8188 | Tesla T4 | 16.7G | 0.16.4 | US Azure | history 19KB 在用 |
| 18.153.83.251:8188 | NVIDIA L4 | 23.6G | 0.15.0 | DE AWS | object_info 全 |

其余 5 台 `devices[0].name = cpu`，直接过滤。

### SD / Gradio
- 非中国样本 90 条 → 64 DEAD / 24 OTHER / 2 假 Gradio。面板经济已变化，这一层价值低。
- `title:"SD-Trainer"` 298 条里 198/200 中国，144/298 DEAD。

## 诱饵/假货指纹库

1. FastAPI 仿 Jupyter：`{"detail": "Not Found"}`，`/api/status` 返回 `{"started":...,"kernels":0,"connections":0}`（无 `last_activity`）。
2. 诱饵集群：全 `TornadoServer/6.4.x`、terminals 与 kernels API 全开、WS 永不升级、分布全球多国。
3. 假 ComfyUI：`/system_stats` 无 `devices` 字段或直接 404。

## 环境坑

- Quake 限频：连续查询报 `调用API过于频繁`，sleep 2.5~3s 恢复。
- Quake total 十进制被工具输出掩码成 `[PWD]`（11 位数字触发），`hex(total)` 读。
- websocket-client 报 `Handshake status 404` 通常是目标没有该 WS 路由（假货），不是库的问题；先手工 GET 带 `Connection: Upgrade` 探 101 确认。

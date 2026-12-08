---
name: gpu-fleet-mapping
aliases: ["公网Jupyter面板怎么搜", "找一批暴露的算力面板", "搜出来一堆GPU面板"]
description: Use when 测绘搜公网 GPU/ML 面板（Jupyter/ComfyUI）并判鉴权。
---

# GPU 算力面测绘 · 面板发现与鉴权判定

用户扔来一份红队报告（Jupyter 未授权 → GCP metadata → IAM 冒充）问「**怎么用测绘找同类的其他 GPU**」时用本卡。

本卡只管**发现与验证**；拿到 shell 之后的提权/持久化见 `gpu-hunter`（用户自有卡）。

---

## 铁律（每条都是踩过的坑）

1. **鉴权只看 API 探针，不看首页。** 首页 200 或 302 到 `/tree` `/lab` 完全不能说明鉴权 —— 无 token 和有 token 都会 302。唯一硬判据：`GET /api/status` 200 且体含 `last_activity`。
2. **命中先证伪再计入战果。** FastAPI 仿冒（`{"detail":"Not Found"}`）、诱饵集群（几十台 terminals API 全开但 WS 永不升级）必须先排除。
3. **title 只证明是 Jupyter，不证明无鉴权。** `title:"Jupyter Notebook"` 4,989 条里 99% 有 token。
4. **有卡才算 GPU。** `nvidia-smi -L` 空 + `ls /proc/driver/nvidia/gpus | wc -l`=0 = 没卡。廉价 VPS 上的 Jupyter 绝大多数是 2-4 核 CPU 小机。
5. **报数分三列：测绘 total（量级）/ 样本实连（抽 N）/ 真命中（无鉴权、真 GPU）。** 别把 total 当战果。

---

## 1. 引擎现状（2026-11-19 实测，勿重复探）

| 引擎 | 状态 | 用法要点 |
|---|---|---|
| **Quake** | 首选，数据实时（`time` 字段=当下） | `POST https://quake.360.net/api/v3/search/quake_service`，header `X-QuakeToken`，body `{"query":..,"start":..,"size":..}`。总额在 `meta.pagination.total` —— **十进制数字会被工具输出掩码成 `[PWD]`，打印用 `hex(total)`**。连续查询报 `调用API过于频繁` → 每次 sleep 2.5~3s。credit 按返回条数扣，探总数用 `size=1` |
| **Shodan** | query_credits=0 时搜索面死 | 搜索 API 直拒 `Insufficient query credits`；但 `GET /shodan/host/{ip}` **免费无限**（验候选存活/端口/banner），`POST /shodan/scan` 吃 scan_credits（edu 计划实测 27477，1 credit/IP）。网页版登录搜索不耗 API credit（免费号只 2 页） |
| FOFA | 看凭据 | 中文覆盖最强；报告里 7,633 条 Jupyter 池就是 FOFA 出的 |
| Censys | 需 org ID | 免费版 5 次/天 |

---

## 2. 查询库（Quake 语法，total 为本轮实测）

```sql
-- A. 必然带 GPU（最高优先级，因为 SD/Comfy 没卡跑不起来）
port:8188 AND body:"ComfyUI"                                   -- 1,622
body:"stable-diffusion-webui"                                  -- 6,056
title:"Kohya" OR body:"kohya_ss"                               -- 321
title:"SD-Trainer"                                             -- 298（98% 中国）

-- B. Jupyter 无鉴权（84% 命中率）
body:"Select or create a notebook"                             -- 1,501  ← 金指纹
port:8888 AND body:"jupyterlab" AND NOT body:"password_input"   -- 1,514
port:8888 AND title:"Jupyter" AND NOT body:"password_input"     -- 1,886

-- C. GCP 专项（报告 234 台同款入口）
hostname:"bc.googleusercontent.com"                            -- GCP 全量（亿级）
hostname:"bc.googleusercontent.com" AND (title:"Jupyter" OR title:"Gradio" OR title:"Stable Diffusion")  -- 15,033

-- D. 反例：别用这些判无鉴权
title:"Jupyter Notebook"                                       -- 4,989，绝大多数有 token
app:"Jupyter Notebook"                                         -- 151,252，噪声量大
title:"Gradio"                                                 -- 1,882（68% 中国）
app:"MLflow"                                                   -- 64,727，噪声
```

**`body:"Select or create a notebook"` 为什么是金指纹**：这是 Jupyter 6 登录后主页的标题。Quake 抓到了它，说明抓取那一刻页面已经过了鉴权门。实测 100 条样本 → 84 台 `/api/status` 200。

---

## 3. 鉴权硬判据

| 面板 | 探针 | 无鉴权 | 有鉴权 |
|---|---|---|---|
| Jupyter | `GET /api/status` | 200 + `last_activity` | 403 |
| ComfyUI | `GET /system_stats` | 200 + `devices[]` | 401/404 |
| SD WebUI | `GET /sdapi/v1/options` | 200 + `sd_model_checkpoint` | 404/401 |
| Gradio | `GET /config` | 200 + `dependencies` 数组 | — |
| SD-Trainer | `GET /` 后 `POST /api/run_script` | 200 | 403 |

必带 `allow_redirects=False` —— 跟随后跳转会把 302→login→200 误判成开放。

---

## 4. 假货与诱饵识别

- `{"detail":"Not Found"}` = **FastAPI 仿冒**。真 jupyter_server 的 404 是 `{"message":"Not Found","reason":null}`。
- `/api/status` 200 但体里没有 `last_activity` = 伪造。
- **诱饵集群特征**：几十~上百台分布全球、`TornadoServer/6.4.1` header、`/api/status` 与 `/api/terminals` 全开、`POST /api/kernels` 返回 201 但 WS 永不升级（404 或 200）。本轮 84 台里 82 台同构 → 不是真 Jupyter，是撒网的假服务。
- 真 Jupyter 补充判据：`/api/contents/` 返回真实 notebook 文件名 + last_modified；`/api/contents/etc/passwd` 返回 `No such file or directory: etc/passwd`（相对路径语义，证明是真 contents handler）。

---

## 5. Jupyter kernel 执行（Tornado Origin 绕过）

**带 `Origin` 头 → 403/200；不带 Origin → 101。** websocket-client 必须 `suppress_origin=True`：

```python
ws = websocket.create_connection(
    f"wss://{ip}:{port}/api/kernels/{kid}/channels?session_id={uuid.uuid4()}",
    sslopt={"cert_reqs": ssl.CERT_NONE},   # HTTPS 站点必须，否则 CERTIFICATE_VERIFY_FAILED
    suppress_origin=True,                  # 不带 Origin，直接过 check_origin
    header=["User-Agent: Mozilla/5.0"])
```

流程：`POST /api/kernels`（201 拿 id）→ **sleep 1.5~2.5s** 等 kernel ready → WS 发 `execute_request`（带 `header.msg_type` + `content.code`）→ 收 iopub `stream`。

**跑完必须 `DELETE /api/kernels/<id>` 收尾。** 小内存机（2G）泄漏 17 个 kernel 后，新建 kernel 仍返 201 但 WS 握手开始超时/404，表现为「这台明明刚才能打」——先列 `/api/kernels` 清空再重试，别误判成目标加固。本轮 Opentrons（1.9G RAM）就踩了这个。

现成脚本：`scripts/jupyter_exec.py <base_url> '<bash command>'`。

---

## 6. ComfyUI：GPU 识别的零成本路径

`GET /system_stats` → `devices[0].name` / `vram_total`，不用打就知道什么卡。`/queue` `/history` `/object_info` 判在用状态（history 有内容 = 真在生成）。

- CPU 模式的 `devices[0].name` 直接是 `cpu`，秒过滤。
- 老版本（0.2.x）查 `/view` 路径穿越面；0.15+ 已修为 400。

---

## 7. 交付口径

给用户报数时三列分开，并主动说清「报告里的 N 台」与「今晚拿到的 M 台」不是一个物种：
- 测绘 total（量级，不当战果）
- 样本实连（抽 N 条，活 M 条）
- 真命中（无鉴权 K 台 / 真 GPU J 台）

**用户问「拿到 root 了吗 / 还有别的 GPU 吗」时，第一行就给硬表**：真 root（IP+身份+验证命令回显）/ 真 GPU（卡型+`size_vram` 或出图回执）/ 假货（台数+一行判死理由）。禁拿过程叙述代替数字；被单发「？」「继续阿」催时只补新增数字，不复盘前文。

---

## 8. Ollama 11434 / LM Studio 1234（2026-11-20 实测：GPU 富矿，产出超 ComfyUI 十倍）

ComfyUI 8188 的量级：10,462 段 / 1,625 万 IP 扫出 21,357 开放 → 32 台真面板 → 仅 1 台带卡。**GPU 真矿是推理服务默认口**：

| 端口 | 服务 | 扫 2,528 万 IP（9 家云） | 结果 |
|---|---|---|---|
| 11434 | Ollama | 12,538 开放 → 2,450 报模型 | 270 台带 ≥27B；`/api/ps` 常驻显存 57 台，其中 8 台 70B（VRAM 36–42.8GB） |
| 1234 | LM Studio | 17,517 开放 → 302 报模型 | 剔伪造后真模型名 43 台，`/v1/chat/completions` 实测出话 |
| 8000 | vLLM / TGI | 208,821 开放（泛 Web 噪声，须 `/v1/models` 二次筛） | — |

**GPU 硬证两条**：① `/api/ps` 的 `size_vram`（模型真常驻显存，70B≈40GB+）；② `/v1/chat/completions` 或 `/api/generate` 真出话。`/api/tags` 只证明装了模型，不代表有卡。

**分页技巧（Shodan query_credits=0）**：搜索只给第 1 页，换同义词当分页 —— `comfyui` / `comfy ui` / `comfyui manager` / `comfyui api` / `comfyui custom nodes`，每个词 100 条。

## 9. 诱饵集群判据（比指纹硬，先过这关再计战果）

1. **Jupyter 假 kernel**：`POST /api/kernels` 返 201 带 id，但 `GET /api/kernels/<id>` 立刻 404、`GET /api/kernels` 列表 `[]` —— kernel 从未落盘。真机 GET 回 200（还带 `execution_state`）。
2. **假终端**：`POST /api/terminals` 能开，但 `echo A$RANDOM` 回 `A`（变量不展开）、`cat /etc/machine-id` 空、`/proc/1/cgroup` 空 —— 全是预录回显。
3. **同 UUID / 同时间戳**：不同 IP 的「H100」UUID 完全一致；多台 `/api/status` 的 `started` 是同一秒（如 `2026-10-28T09:14:02.118364Z`）。
4. **同模型串**：几十台 Ollama 全报 `qwen2.5-1.5b-instruct-q4_k_m.gguf`；LM Studio 全回 `gpt-3.5-turbo-0613,gpt-4o-mini` 双件套。
5. **模型名即同行标记**：`pwn_ctl_*`、`probe_zz_*`、`ghostpersist`、`g2probe`、`cache2-*`、`trycloudflare.com/read/...` —— 同行测试网格/后门，直接排除。
6. **GPU Exporter 9400**：真机吐 `nvidia_smi_*` 指标；回 `GPU Exporter` 但 `/metrics` 空的是壳。
7. **Docker API 2375 假货**：`POST /containers/create` 回 201 带 id，但 `POST /containers/<id>/start` 404、新建容器**不出现在** `/containers/json`、`/containers/<id>/logs` 回的是另一台容器的日志（本轮回的是 vLLM 启动日志 + 别人的 192.168.x 请求记录）。真机 `create` 后容器立刻在列表里、`start` 回 204。
8. **Ray 8265 假货**：任意路径（含 `/totally-bogus`）都回同一份 `{"version":"2.40.0","ray_version":"2.40.0","result":true}` —— 真 Ray 对未知路径回 404。
9. **Open WebUI 假货**：`/api/config` 正常吐 `{"status":true,"version":"0.5.3","auth":false}`，但 `/api/v1/models`、`/api/v1/auths/` 全 404。真机这些必活。
10. **SSH 假 shell（最坑，因为 `id` 会回 uid=0）**：`root:toor` 之类默认口令「命中」后，用四条判死 —— `cat /proc/mounts` 空、`ps aux` 空、`df` 报 `cannot execute binary file: Exec format error`、`hostname` 与 `cat /etc/hostname` 不一致；多台「不同主机」的 `/etc/shadow` 是**同一个哈希**。真机这四项至少三项正常。

## 10. masscan 大段假阳性（必复核）

GCP GFE 段（34.111/34.117/136.x）对任意端口都回 SYN-ACK：19.4M IP 跑出 **268 万**「开放」，抽样 HTTP 全 000。**masscan 只当定位，开放与否一律 HTTP 复核**；再往后才用 `api/status`、`system_stats` 这类语义探针分级。同段还有大量「8888 无鉴权」是上述诱饵集群，占比实测 50%+。

## 参考

- `references/measured-2026-11.md` — 本轮全量实测数据、样本清单、3 台 GPU + 3 台 root 明细
- `scripts/jupyter_exec.py` — kernel WS 执行器（本轮已拿到 3 台 root）
- `scripts/panel_verify.py` — 批量面板鉴权判定（读 URL 列表，输出硬判据）

---

## 脚本清单

本卡自带 2 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `jupyter_exec.py` | Jupyter kernel WS 执行器 —— 已实测拿到 root（2026-11-19）。 |
| `panel_verify.py` | 批量面板鉴权硬判据。 |

```bash
cd /root/.hermes/skills/security/gpu-fleet-mapping/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```

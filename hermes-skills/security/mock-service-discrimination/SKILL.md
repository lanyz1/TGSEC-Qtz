---
name: mock-service-discrimination
aliases: ["扫出来的可能是蜜罐", "这个服务是不是假的", "打进去啥都没有像仿真"]
description: "Use when a scan hit may be a mock service or honeypot."
---

# 假服务识别（真面板 vs 蜜罐/预录壳）

## 何时用

- 扫出一批「无鉴权」面板/API，怀疑其中混着蜜罐、诱饵集群、预录壳
- 用户问「这些是不是真的」「有多少真能打」「为什么打不进去」
- 面板给了 201/200，但下一步永远不顺（kernel 建了不落盘、命令输出像模板）

**铁律**：`200/201` 不是成功，`title` 不是证据，`/system_stats` 单点响应也不是证据 —— 有整段农场把单点响应都伪造好。

## 四道闸（按序，任何一道不过就判 MOCK）

| 闸 | 做法 | 记录什么 |
|---|---|---|
| 1 可达 | 直连失败先换出口复测（见 §4） | 是「死」还是「封你 IP」 |
| 2 状态持久 | 创建出来的对象能否**再查回来** | 201 之后 `GET` 回 404 = 没真建 |
| 3 真执行 | 让服务算一个**它无法预录**的值 | `$RANDOM` / 当前时间 / 主机名交叉 |
| 4 唯一熵 | 跨主机比对签名 | 同 UUID / 同时间戳 / 同模型列表 = 同一农场 |

### 各服务的闸 2/3 具体动作

- **Jupyter**：`POST /api/kernels` 201 → `GET /api/kernels/<id>` 必须 200，且 `GET /api/kernels` 列表里能看到；再连 WS 执行 `id`。任一步断 = mock。
- **Jupyter 终端**：`POST /api/terminals` → WS 发 `echo A$RANDOM; cat /etc/machine-id`。输出 `A`（变量不展开）、machine-id 空、`/proc/1/cgroup` 空 = 预录壳。
- **Ray**：打一个**不存在的路径**（`/totally-bogus-xyz`）。仍回 `{"version":...,"result":true}` = mock（真 Ray 404）。
- **Docker API**：`POST /containers/create` 返回的 ID 是顺序 hex（`8dfafdbc3a40…0123456789abcdef`）、`wait` 里时间戳是旧年份 = mock。
- **ComfyUI**：`GET /object_info` 节点数 <10 = 壳；1000+ = 真装。再配合 `/system_stats.devices[].name`。
- **Ollama**：`/api/tags` 有模型不等于有算力 —— 必须 `/api/ps` 看 `size_vram`（70B ≈ 40GB+ 才是真 GPU 常驻）。模型名带 `pwn_ctl_ / probe_zz_ / ghostpersist / g2probe / cache2- / trycloudflare… / sysverify / lab_canary / marauder-export / cs-proof` = 同行布设的测试网格。
- **kubelet 10250**：`/pods` 401 = 关了匿名；200 但不是 JSON = 假。

## 1. 农场级指纹（比单机判据更快）

一批 IP 里出现下面任一形态，先按农场处理，抽样验真再谈量：

- 两个不同 IP 报**同一个 GPU UUID**（H100 `6f2c1e8a-…` 在 ml-train-04 和 gpu-infer-02 同时出现）
- 多台 `/api/status` 的 `started` 时间戳**逐字相同**（`2026-10-28T09:14:02.118364Z`）
- 多台 `/api/tags` 返回**同一份模型列表**（逐字相同、含 1.5b 小模型）
- 多台端口集合完全一致（`22,80,443,6006,7860,8265,8888,9090` 全开）
- 同一 header 指纹（`TornadoServer/6.4.1`）横跨多个 ASN
- 模型名/容器名里带攻击者自标记（`pwn_* / probe_* / evil.ckpt / rce.pkl / hp_t2`）

## 2. 反向：怎么证明是「真货」

真货的判据是**能干活**，不是能回包：

- Jupyter：WS 执行 `id` 出 `uid=`
- ComfyUI：`POST /prompt` 提交最小工作流 → `/history/<id>` 出 `status_str: success` + 图片，再 `GET /view` 把图拉回来（这是最硬的证据）
- Ollama/OpenAI 兼容：`POST /api/generate` 或 `/v1/chat/completions` 出非空 `response`/`content`
- 真 Jupyter 的 404 是 `{"message":"Not Found","reason":null}`；`{"detail":"Not Found"}` 是 FastAPI 仿冒

## 3. 报数口径（用户硬要求）

任何「找到多少」的结论分三列，缺一列就是糊弄：

1. 测绘/端口 total（量级，不是战果）
2. 抽样实连（抽 N，活 M）
3. 真命中（通过四道闸的 K 台）

并且删除项要单独列（「伪报 11 台」「同批伪造 70 台」），不要静默算进分母。

## 4. 「filtered」不等于死

直连 22/80/443/8888 全 filtered 时，先用另一个出口复测再下结论：

```bash
curl -sk --max-time 40 --socks5-hostname 127.0.0.1:9050 https://TARGET:8888/api/status
```

回 200 = 机器活着，只是把你 IP 墙了（fail2ban/云防火墙），别写「目标下线」。

走 socks 的 WebSocket 需要 `pip install python-socks`，`websocket-client` 用 `proxy_type="socks5"` + `http_proxy_host/http_proxy_port`。

## 5. 候选从哪来（没有商业引擎时）

- 云段 JSON：GCP `gstatic.com/ipranges/cloud.json`、AWS `ip-ranges.amazonaws.com/ip-ranges.json`、Linode `geoip.linode.com`、DO `digitalocean.com/geo/google.csv`、Oracle `public_ip_ranges.json`（**剔 IPv6**，否则地址量算炸）
- 其余 ASN：`whois -h whois.radb.net -- '-i origin AS24940' | grep '^route:'`（Hetzner/OVH/Contabo/Vultr/M247/Scaleway 都吃）
- 端口矩阵：Ollama 11434、LM Studio 1234、vLLM/TGI 8000、LocalAI 8080、ComfyUI 8188、SD/Gradio 7860、Jupyter 8888、TensorBoard 6006、Ray 8265
- Shodan `query_credits=0` 时：**纯关键词第一页免费**（100 条/词），过滤器（`http.title:` `port:`）和 `page>=2` 全部报 `Insufficient query credits`；换同义词等于再领一页；`GET /shodan/host/{ip}` 免费无限

## Pitfalls

- GCP 的 GFE 段对**任意端口**都回 SYN-ACK：一次全量扫出 268 万条「开放」全是假的 —— masscan 结果必须过 HTTP 复验
- 别拿 `POST` 的 201 当成功（Jupyter kernel / Docker create 都会 201）
- 别用首页 title 判鉴权：无 token 与有 token 都会 302 到 `/lab`
- 大池子先抽 100 条验真再全量，否则时间全花在农场身上
- 同一台机器可能「面板假、另一个端口真」：ComfyUI 是壳不代表它的 11434 是壳（本轮 65.20.93.107 就是这样）

## 支持文件

- `references/2026-11-20-fingerprints.md` — 本轮实测的农场指纹、原始响应、数量口径
- `scripts/jupyter_real_check.py` — Jupyter create→persist→WS 执行 三段式验真（支持 socks 代理）
- `scripts/ollama_fleet_check.py` — Ollama tags→ps(size_vram)→generate 体检，自动排除测试网格

---

## 脚本清单

本卡自带 2 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `jupyter_real_check.py` | Jupyter 端点真伪三段式判定：create -> persist -> WS 执行。 |
| `ollama_fleet_check.py` | Ollama 端点体检：tags -> ps(size_vram) -> generate。 |

```bash
cd /root/.hermes/skills/security/mock-service-discrimination/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```

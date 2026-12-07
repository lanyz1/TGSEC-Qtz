# 2026-11-20 实测指纹集（假服务识别）

场景：从 VULN_REPORT（GCP GPU 舰队 234 台）出发，在无 FOFA key、Quake credit=0 的条件下自己扫公网找 GPU 面板。

## 1. 假 Jupyter 农场（50/50 全假）

来源：DO/Linode/Oracle 段 20,510 个 8888 开放，`/api/status` 命中 50 台。

```
POST /api/kernels            -> 201 {"id":"<uuid>","name":"python3",...}
GET  /api/kernels/<id>       -> 404 {"message":"Not Found","reason":null}
GET  /api/kernels            -> []            # 根本没建
WS   /api/kernels/<id>/...   -> 404 或握手 200 但不升级
```

特点：`/api/status` 正常返回 `last_activity`，`/api/contents` 也有内容，单看前两步会误判。

## 2. 假「GPU 主机」（终端预录）

```
134.199.226.2:8888  自称 ml-train-04   uid=1000(ubuntu),27(sudo)
209.97.170.121:8888 自称 gpu-infer-02  uid=1000(ubuntu),27(sudo)
两台 nvidia-smi -L 完全相同：GPU 0: NVIDIA H100 80GB HBM3 (UUID: GPU-6f2c1e8a-3a90-4b1d-9e3c-7a51d2c80f40)
```

决定性判据（在同一个终端里）：

```
echo A$RANDOM        ->  A            # 变量不展开
cat /etc/machine-id  ->  (空)
cat /proc/1/cgroup   ->  (空)
sudo -n id           ->  uid=1000(ubuntu)   # 该出 uid=0 的位置照抄原行
```

## 3. 假 Ray / 假 Docker / 假 kubelet

- Ray：任何路径（含 `/totally-bogus-xyz123`）都回 `{"version": "2.40.0", "ray_version": "2.40.0", "result": true}`，server `aiohttp/3.9.5`
- Docker：`POST /containers/create` 回 `Id: 8dfafdbc3a40f1a2d3c4b5e6f708192a3b4c5d6e7f8091a2b3c4d5e6f7089a1b`（顺序 hex），`wait` 里 `Created: 2021-11-08T09:14:02Z`
- kubelet：`/pods` 回 200 但不是 JSON；真 kubelet 匿名关是 401

## 4. Ollama 测试网格

2,450 台报模型，其中几百台模型名就是标记：

```
pwn_ctl_130_61_19_174_e6c7ec40:latest
probe_zz_baeyb:latest / probe-nonexistent:latest
ghostpersist:latest
g2probe:latest
cache2-23396-368:latest
fascinating-effectiveness-federal-computer.trycloudflare.com/read/x5fa0676:b1
lab_canary_w1_51_68_39_234_102436:latest
cs-proof-batch-135.181.83.203-11434:latest
marauder-export-5_9_108_4-1793470827:latest
```

另一类伪造是**大批主机返回逐字相同的模型列表**（`qwen2.5-1.5b-instruct-q4_k_m.gguf` 出现在 70+ 个不同 IP 的 OpenAI 兼容端口上）。

## 5. 真货样本（四道闸全过）

ComfyUI（`/prompt` 提交 SDXL 64×64 1 step）：

```
139.84.209.191:8188  A16 14.6GB  v0.44.0  1058 节点
POST /prompt -> prompt_id; /history -> status_str=success + tgs_00001_.png; /view 拉回 7.5KB PNG
```

Ollama（`/api/generate` 出话 + `/api/ps` 看 size_vram）：

```
139.84.227.145  llama3.3:70b  size_vram=42.8GB
104.64.45.129   llama3.1:70b  size=41.6GB 已加载
139.162.131.147 deepseek-r1:70b 39.3GB
```

## 6. 本轮的量化口径

```
小厂云 9.03M IP ×3 端口  -> 103,613 开放(含假)
  8188 21,357 -> 32 台真 ComfyUI -> 14 台报卡 -> 4 台真能跑图
  8888 20,510 -> 50 台“无鉴权” -> 50 台全假
11434 25.3M IP -> 12,538 开放 -> 2,450 报模型 -> 270 大模型候选 -> 57 台 /api/ps 有常驻显存
```

结论：**端口开放数没有任何参考价值**，能过四道闸的才是资产。

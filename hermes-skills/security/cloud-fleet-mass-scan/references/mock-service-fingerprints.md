# mock 服务指纹库（批量扫描实测）

来源：2026-11-20 对 DigitalOcean / Linode / Oracle 三家 9.03M IP × 3 端口的扫描验收。
20,509 个 8888 open → HTTP 指纹命中 50 → 结构自证 0 个能命令回显。

---

## 1. 假 Jupyter Notebook

### 请求链

```http
GET  /api/status HTTP/1.1
200 {"connections": 0, "kernels": 0, "last_activity": "2026-11-20T13:24:12.029Z", "started": "..."}

POST /api/kernels
201 {"id":"dba8880f-bcc0-2526-6576-950828b2c4a7","name":"python3","execution_state":"starting"}

GET  /api/kernels/dba8880f-bcc0-2526-6576-950828b2c4a7
404 {"message": "Not Found", "reason": null}          ← 露馅

GET  /api/kernels
200 []                                                  ← 露馅
```

真 Jupyter：建完 `/api/kernels` 列表里有它，单个 GET 200。

### 假终端的二次露馅

mock 的 `/api/terminals` 也能建、WS 也能连、prompt 一模一样：

```
ubuntu@ml-train-04:~$ id
uid=1000(ubuntu) gid=1000(ubuntu) groups=1000(ubuntu),27(sudo)
ubuntu@ml-train-04:~$ sudo -n id
uid=1000(ubuntu) ...          ← sudo 不回 root
ubuntu@ml-train-04:~$ echo A$RANDOM
A                             ← 变量不展开，真机是 A23187
ubuntu@ml-train-04:~$ cat /etc/machine-id
（空）
ubuntu@ml-train-04:~$ cat /proc/1/cgroup
（空）
```

一条 `echo A$RANDOM` 就能判死。

### 蜜罐农场特征

- 集中在 `129.x` / `51.170.x` / `158.x` / `161.33.x` / `84.13.x` 几个段
- 两台不同 IP 的「GPU 主机」回同一条 `nvidia-smi -L`：
  `GPU 0: NVIDIA H100 80GB HBM3 (UUID: GPU-6f2c1e8a-3a90-4b1d-9e3c-7a51d2c80f40)`
- 主机名成对出现：`ml-train-04` / `gpu-infer-02`

---

## 2. 假 Ray Dashboard

```
GET /api/version            -> 200 {"version":"2.40.0","ray_version":"2.40.0","result":true}
GET /api/jobs/              -> 200 同上
GET /totally-bogus-xyz123   -> 200 同上        ← 决定性
```

真 Ray 的 `/api/jobs/` 回 `[{job_id,...}]` 数组，不存在路由 404。
假货提交 job 永远 `result:true`，没有 SUCCEEDED，没有日志。
Server 头常见 `aiohttp/3.9.5 Python/3.11`。

---

## 3. 假 Docker API（2375）

```
GET  /info      -> Containers: 0, Images: 2 (alpine:latest / ubuntu:latest)
POST /containers/create -> 201 {"Id":"8dfafdbc3a40f1a2d3c4b5e6f708192a3b4c5d6e7f8091a2b3c4d5e6f7089a1b"}
POST /containers/create（再建）-> 同一个 Id          ← 决定性
GET  /containers/<id>/wait  -> Created 2021-11-08     ← 决定性
```

真 dockerd：id 每次不同，时间戳是当下。挂 `-v /:/host` 也没回显。

---

## 4. 假 ComfyUI / 空壳 ComfyUI

真：
```json
{"devices":[{"name":"cuda:0 NVIDIA GeForce RTX 4090","vram_free":24000000000,"vram_total":25757220864}],
 "system":{"comfyui_version":"0.2.2","python_version":"3.11.6"}}
```
空壳（VPS 装了壳没卡）：`"devices":[]`，其余字段齐全。

---

## 5. GFE 假开放（网络层）

| 段 | 现象 |
|---|---|
| `34.111.*` `34.117.*` `136.*.0.0/16` | 任意端口 SYN-ACK，HTTP 全死 |
| 抽样 | 19.4M IP × 6 端口 = 268 万 "open"，8/8 抽样 HTTP 000 |

---

## 6. 判定顺序（省钱版）

```
1. 一条 HTTP 指纹（成本 1 请求）
2. 结构自证（POST 后再 GET，成本 2 请求）      ← 杀掉 ≥90% mock
3. 命令自证 echo A$RANDOM（成本 1 次 WS）      ← 杀掉预录型
4. 跨机去重（UUID / machine-id）               ← 杀掉模板农场
```

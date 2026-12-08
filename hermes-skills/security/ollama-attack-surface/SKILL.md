---
name: ollama-attack-surface
aliases: ["11434开着能干嘛", "ollama暴露了怎么打", "模型文件能不能直接拉走", "本地大模型对外能干啥"]
description: "Use when attacking an exposed Ollama instance (11434)."
---

# Ollama / 模型 registry 攻击面

Ollama 在 GPU 机器上几乎是默认组件（11434），而「从任意 registry 拉模型」这个功能本身就是攻击面。本卡覆盖：版本→CVE 判定、恶意 registry 的协议实现细节、导出通道、以及哪些做法走不通。

## 脚本清单

本卡的可执行件在 `scripts/`，直接调，不用自己拼：

- `scripts/evil_registry.py`（6448B）— （无 docstring，读源码顶部）
  `python3 scripts/evil_registry.py` ｜ 位置参数，见上面用法
- `scripts/mk_gguf.py`（2414B）— python3 mk_gguf.py [out.gguf] [N] N = first dim
  `python3 scripts/mk_gguf.py` ｜ 位置参数，见上面用法

占位符 `<host>` / `<token>` 按现场替换；带 `-h` 的先跑一遍看全参。

## 何时使用

- 目标开 11434，`GET /` 回 `Ollama is running` 或 `/api/version` 有 JSON
- 要判定某台 Ollama 能不能被 `/api/create` + `/api/pull` + `/api/push` 打
- 要复现 CVE-2026-7482（GGUF 越界读）或 CVE-2024-37032（digest 路径穿越）

**范围铁律：只打海外目标。扫到 CN ASN / 国内 IP 直接跳过，不做验证不做利用。**

## 0. 定位目标（不烧付费查询额度）

见 `references/finding-ollama-fleets.md`：Shodan `count`+`facets` → ASN → RIPE announced-prefixes → 定向 masscan → 蜜罐过滤。

## 1. 版本闸门（先判版本，再选刀）

| 目标版本 | 可用手法 | 产出 |
|---|---|---|
| < 0.1.34 | CVE-2024-37032：manifest `digest` 路径穿越 | 任意文件写（authorized_keys / cron） |
| 0.1.34 – 0.17.0 | CVE-2026-7482：GGUF tensor 越界读 | 泄漏堆内存（**仅数值型**，见 §3） |
| ≥ 0.17.1 | 这两条关闭 | 转 `/api/push` 的其它滥用面 |

**别只信 `/api/version`**：版本号可被伪造（见过声称 0.6.2 实际行为是新版）。判定要落在行为上——发一个 `digest` 不带 `sha256:` 的 manifest，回 `invalid digest format` = 已修复，回别的 = 还能打。

## 2. 恶意 registry 的六条协议铁律

每条都曾单独把流程卡死，缺一条链路就断：

1. **每个 blob 响应都必须带 `Location` 头** —— `blobDownload.run()` 无论状态码 200 还是 307 都会调 `resp.Location()`，缺头立刻 `http: no Location header in response`。做法：200 正常回 body，同时 `Location` 指回自身 URL。
2. **`HEAD` 对未知 blob 必须回 404** —— upload 前 Ollama 先 HEAD；回 200 它会认为 blob 已存在而**跳过上传**，导出通道直接失效。只对自己真正提供的 blob 回 200。
3. **`POST /v2/<name>/blobs/uploads/` 的 `Location` 必须是绝对 URL**（`https://host/...`）。相对路径会让后续 `PATCH` 报 `unsupported protocol scheme ""`。
4. **证书必须受信任** —— Ollama 强制 HTTPS 且校验证书：自签报 `x509: certificate signed by unknown authority`，`http://` 前缀报 `insecure protocol http`。用能签 Let's Encrypt 的域名（`<ip>.sslip.io` + certbot webroot）打通。
5. **上传中继有缓存** —— `blobUploadManager` 按 digest 复用 upload 状态。改完 registry 必须换**新 digest**（换目标或重建模型名），否则一直撞旧的相对 Location。
6. **`HEAD`/`GET` 的 `Content-Length` 必须与实际字节数一致**，否则 Ollama 当作空 blob。

可运行实现：`scripts/evil_registry.py`。

## 3. CVE-2026-7482（0.1.34 – 0.17.0）

完整链路与参数：`references/cve-2026-7482-gguf-oob.md`。GGUF 构造器：`scripts/mk_gguf.py`。

三个必踩点：

- **`general.file_type` 必须写 1（F16）** —— `FileType()` 的实现是 `if u64 > 0`，F32 的 0 会被当 unknown 排除，直接报 `quantization is only supported for F16 and F32 models`。
- **`/api/create` 必须带 `quantize`**（q4_K_M / q8_0）。不传 quantize 就走 `io.Copy` 只复制实际存在的字节，**不触发越界读**。
- **导出名字必须带端口**：`<host>:443/test/xxx:p`。裸 `<host>/...` 会被 `ModelPath.IsValid` 判无效并回 `file does not exist`。

**能力边界（重要）**：量化是有损的。ASCII 被当作 f32 解释后变 denormal，q4_K/q8_0 之后归零或饱和成 127 —— **只能泄漏数值型数据，拿不到 env / 密钥明文**。不要把它当成拿 shell 的前置，也不要承诺能读环境变量。

## 4. `/api/push` 作为唯一导出通道

目标能出网时，push 是把目标侧数据带回自己手上的方式。三个必要条件：HEAD 404（触发真上传）、绝对 Location、`host:443` 形式的名字。收端把 PATCH 的 body 落盘即可离线分析。

## Pitfalls

- **`FileType()` 的 `>0` 判断**：F32 永远判 unknown；只能 F16 起手。
- **`name` 与 `ModelPath` 是两套解析器**：`/api/show` 能读的名字，`/api/push` 可能 `IsValid` 失败。这个 `file does not exist` 其实来自 `GetManifestPath` 的 `!IsValid` 分支，不是文件缺失——别去查文件系统。
- **`/api/create` 回 500 `llama_model_quantize: 1`** = 走 llama.cpp 老路径，不属于 Go 量化，不受 CVE-2026-7482 影响；换 0.12+ 的目标。
- **非 root 运行的实例**报 `mkdir /usr/share/ollama: permission denied`，拉不动模型，直接换目标。
- **一次只改一个变量**：改 registry 后先 pull 验证 manifest 能被读，再 create，再 push；三步混在一起时无法定位是哪条协议没满足。

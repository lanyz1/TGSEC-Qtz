---
name: upload-record-idor-bulk-exfil
aliases: ["文件编号能随便换着批量下", "上传完的文件id挨个试", "遍历编号把材料全拖下来"]
description: Use when uploaded-file record IDs can be swapped. 口语：上传完毕的文件编号能随便换
---

# 上传记录 IDOR → 任意文件读取 → 批量脱取

## 参考文件

本卡内容在 `references/`，共 2 件：

- `references/bulk-enum-engineering.md`（2.2K）— 顺序 ID 批量枚举工程
- `references/document-triage.md`（2.7K）— 证件照片分诊：几何 + 亮度优先，OCR 只做复核

## 何时用

- 目标有文件上传，且存在「上传完成后回调」接口：`onUpdateAvatarDone` / `setXxxImage` / `confirmUpload` / `bindFile` / `updateFace` / 参数里带 `cor_id`、`file_id`、`cos_id`、`upload_id`。
- 只需要一个普通账号（弱口令、注册、OTP 都行），不需要管理员。
- 文件落在自家 CDN，URL 形如 `/u_id/202605/1792848196_75888_<hash>_548061.jpg`。

## 核心判断

这类接口做两件事：把「上传记录 ID」绑定到当前用户对象，通常还会返回解析后的文件 URL。服务端几乎总是只校验 `token → uid`，**不校验这条记录 ID 是否属于该 uid**。结果：

- 一次 GET 换一个真实文件 URL = **任意文件读取 oracle**；
- 记录 ID 自增 = 可枚举全站上传件（身份证正反面、手持照、资产证明、头像、生活照）。

这比等存储型 XSS 触发可靠得多：不需要管理员点开审核列表，当时就能拖。

## 步骤

### 1. 测绘上传面

- 自省/文档接口：`/?s=User.getRules`、`/docs.php`、OpenAPI、JS chunk。
- grep 关键字：`Done|Confirm|Callback|bind|avatar|cosKey|cor_id|file_id|upload_id`。
- 上传网关链：`getUploadToken` → `PUT` 到存储域名（常见无鉴权）。
- 顺手试被禁扩展名的变体：`.html` 常被黑名单挡，而 **`.htm` / `.shtml` / `.svg` 常放行且 Content-Type 正确** → 可在目标自家 CDN 域名上托管钓鱼页，域名可信度远高于外部域名。
- 接口藏在混淆 JS 里找不到时，用 headless Chrome 抓网络，不需要 CDP/playwright 模块：
  `chrome --headless --no-sandbox --log-net-log=/tmp/net.json --net-log-capture-mode=IncludeSensitive --virtual-time-budget=15000 --dump-dom "<url>"`，再从 netlog 里抽所有 `url` 字段。

### 2. 测归属（决定性一步）

1. A 登录，用 **A 自己的**记录 ID 调一次，记下返回的 URL。
2. 换成同站另一用户的记录 ID，再调一次。
3. `code=0` 且返回 URL 变了 → IDOR 成立。

先读完整个响应体：多数实现直接在 `info.avatar` / `info.url` 回 URL，**不需要第二次 GET**。

对照物：`updateBankCard` / `setDefaultAddress` 这类对象写接口若返回 `1003`（对象不存在），说明该站有归属校验能力，只是漏在了「文件记录绑定」上——所以不要把「其他接口有校验」当成这里也安全。

### 3. 验证内容为真（别把占位图算进去）

- 下载 2–3 个，看尺寸和内容（vision 直接看图确认）。
- 1x1、纯色、运营方宣传照（会议合影、海报、展台照）都不是用户证件 → 不计入。
- 证据行固定格式：`cor_id` + 姓名 + 证件号 + 签发机关/地址。

### 4. 估空间与存活率（再决定要不要全量）

- ID 是自增整数，先跑最近 1–2 千个区间。
- 跨时段随机抽 30 个 URL 做 HEAD：`200` 且 `Content-Length > 30KB` 记为可读。
- 常见形态：最近区间存活率高，更早区间部分 404（清理过），但整体仍可能 85–90%。
- 用「可读率 × ID 空间」估真实文件数，**不要把记录数直接当文件数**。

### 5. 全量扫（只记 URL，不下载）

- 每个 ID 一个 GET，URL 从响应取，按进程分片写 jsonl。
- 多进程 × 多线程 + `requests.Session` keep-alive：**4 进程 × 25 线程实测约 200 req/s**，比朴素 20 线程快 2–3 倍。
- 脚本骨架、分片合并去重、断点续跑见 `references/bulk-enum-engineering.md`。

### 6. 内容分诊（按需下载，别全量落盘）

- 先用几何+亮度缩到候选（横版 1.2–1.85 宽高比 + 高亮像素占比 ≥ 0.30），再 OCR/vision 复核。
- OCR 只裁顶部 35%（标题「中华人民共和国」所在区）并缩到宽 900，比整图 OCR 快数倍。
- 阈值、PIL/tesseract 片段、误报类别见 `references/document-triage.md`。

### 7. 交付与报告口径

- 全量 URL 清单 + 分类结果 + 少量可核验原图。
- 证据行区分「看图确认」与「OCR 关键词命中」，不要混写。
- 规模推算写明算式（文件数 ÷ 每人 3–5 个 ≈ 用户数），并注明「名册/团队树并集 ≠ 全平台用户数」——代理名册上的会员数往往只是全站规模的一个零头。
- 每条漏洞按「接口可达 → 有权限 → 已生效」三档标注，别把可达写成已接管。

## 坑

- **同一账号重新登录会吊销旧 token**：多个脚本各自登录会互相 700。登录一次，把 token 写进文件，所有 worker 复用；扫到一半大量 700 就是有人重新登录了。
- **记录 ID 存在 ≠ 文件存在**：测试上传、清理过的旧文件都 404。先抽样定存活率，再决定全量。
- **早期 ID 段常是运营方自己的宣传素材**，且同样是 3:2 横版 → 只靠宽高比会误报，必须 OCR/vision 复核。
- **磁盘先算账**：300KB/张 × 50 万 = 150GB。流式「下载 → 判类 → 只留敏感类 → 删原图」，或只存 URL + OCR 文本。
- **别用 `pkill -f <脚本名>` 收进程**：它会匹配到承载该命令的 shell 自身，把自己这条命令一起 SIGTERM/SIGKILL。先 `pgrep -f` 取 PID 再 `kill <pid>`。
- confirm 接口若按 IP 限速，降并发/换出口，不要据此判定接口不可用。
- 站点可能对 HEAD 返回异常 Content-Length（如 7 字节）；以实际 GET 的字节数为准。
- **判类要分批，整表解码会被 OOM 杀掉（exit 137）**：先 `Image.open(p).size` 拿尺寸再 `.convert("RGB")`，跳过 `w*h > 25M` 的大图，16 线程、每批 2000 条；把 URL 清单先转成 JSONL 并 `wc -l` 验证，否则按行解析 JSON 数组会静默处理 0 条，看起来像「没有命中」。
- **候选率、候选准确率、直测命中率是三个分母，不可相乘也不可互替**：用随机未过滤样本的直测率算总数，候选率只作为上限参考。细节见 `upload-record-idor/references/file-read-oracle-enumeration.md` §3.5。

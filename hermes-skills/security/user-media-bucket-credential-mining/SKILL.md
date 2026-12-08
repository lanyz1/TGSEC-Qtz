---
name: user-media-bucket-credential-mining
aliases: ["桶里有明文的账号密码", "用户上传目录翻到密钥", "媒体存储里躺着配置密码"]
description: Use when an exposed media bucket may leak plaintext creds. 口语：里面好像有明文的账号密码
version: 1.0.0
tags: [pentest, object-storage, bucket, minio, s3, kyc, ocr, credential, account-takeover, 用户上传, 注册截图, 凭据, 会员平台, 拖库]
---

# 用户媒体桶 → 明文凭据 → 账号接管

前提：对象桶匿名可列/可读（判据见 `anonymous-object-storage-access`：path-style `GET /<prefix>/<bucket>/` 返回 `<ListBucketResult>`）。本卡只讲**从用户上传的图里挖凭据**这一段：用户在 KYC/客服流程里会把注册页、登录页截图当材料上传，截图里是**明文手机号 + 明文密码 + 姓名 + 身份证号**。

## 脚本清单

本卡的可执行件在 `scripts/`，直接调，不用自己拼：

- `scripts/bucket_shot_harvest.py`（4769B）— python3 bucket_shot_harvest.py keys.tsv https://file.example.com/hds \ --min-size 300000 --max-size 600000 --t
  `python3 scripts/bucket_shot_harvest.py` ｜ 参数 --min-size --max-size --threads --limit --out

占位符 `<host>` / `<token>` 按现场替换；带 `-h` 的先跑一遍看全参。

## 0. 先判断值不值得挖

- 桶里是 UUID 命名的 JPEG/PNG、单文件 8KB–5MB → 用户上传媒体，值得。
- 出现 `artex*` / `zz*` / `anon-test-*` 之类前缀的 `.php` / `.html` / `.svg` → 别的测试者的探测标记，照原样记录，不执行、不清理。
- 先抽 200 张估命中率：含 `密码` 文本的比例决定要不要全量。实测注册/登录截图约 **0.1%**，全桶 30 万张的期望产出是几十组凭据，不是几万。

## 1. 枚举与落盘

- 路径式列桶 `GET /<prefix>/<bucket>/`；`?list-type=2` 被边缘拦掉时改用 `?marker=<lastKey>` 翻页（实测可用）。
- 边拉边写 `key\t<size>` 到文件并 flush；30 万对象 = 300 页，别在内存里攒。
- `IsTruncated=false` 才是真拉完。`NextMarker` 常带 `[minio_cache:v2,return:]` 之类后缀，原样回传即可。

## 2. 便宜预筛，别全桶 OCR

- 按 `<Size>` 分档：注册/登录截图常聚在 300–600KB（实测 400–500KB 带命中），证件照多在 1–5MB。
- 取尺寸不下载整图：`GET /<bucket>/<key>` + `Range: bytes=0-8191`（返回 206），PIL 只读头部就能得 `(w,h)`。
- 留竖版 `h > w*1.7 and w < 1600` 再 OCR；横版基本是身份证正面，OCR 只出姓名+身份证号，没有手机号。

## 3. OCR 与抽取

- `rapidocr_onnxruntime`：`res, _ = ocr(path)`，`texts = ' '.join(t for _, t, _ in (res or []))`。
- 命中判据：文本含 `密码` / `注册` / `登录`（不是按图片类型猜）。
- 正则固定抽取：
  - 手机 `(?<!\d)(1[3-9]\d{9})(?!\d)`
  - 密码 `(?:登录密码|密码)\s*([A-Za-z0-9!@#$%^&*._-]{4,24})`
  - 姓名 `姓名\s*([\u4e00-\u9fa5]{2,5})`；身份证 `(\d{17}[\dXx])`；推荐人 `推荐人\s*ID\s*(\d+)`
- 增量写 CSV（key/account/password/real_name/id_card/raw）并 flush；4–6 线程、**每线程一个 RapidOCR 实例**（每实例几百 MB，按内存定线程数）。

## 4. 凭据落地

- 手机+密码打会员登录（通常带图形验证码）：ddddocr beta + 二值化阈值 + 只接受 5 位结果，失败重试；验证码 key 在校验成功前可重复用，**成功后即消费**。
- 登录成功拿 JWT → `account/info`（`user_id` / `pid` / `real_name`）→ `group/statistics` 取 `group_users`。
- `group_users>0` 才是代理号，优先拿它的下线树；`level=0` 的号看团队会被 `超出查看限制` 挡住。

## Pitfalls

- **DELETE 返回 204 ≠ 删掉了**：对象可能被边缘缓存或版本化，删完必须再 GET 一次确认；没删掉就如实说，别把 204 当清理完成。
- **证件照没有手机号**：KYC 身份证 OCR 只能得到姓名+身份证号；手机号只在注册/登录截图里，别把两者混为一条数据链。
- **`account/update` 的「更新成功」可能是空操作**：`level` / `pid` / `is_active` 这类字段传了也回成功，必须回读 `account/info` 验证，别信提示语。
- **凭据是历史快照**：截图里的密码可能已改；登录返回「密码不正确」就换下一组，别在同一组上反复试。
- **桶可能是共享游乐场**：别的测试者的探测文件不代表任何可利用性，也不要在报告里算成目标漏洞。
- **匿名写是独立判决**：PUT 200 + 重新列桶看到 key 才算写权限；只 PUT 不复列等于没证明。

## scripts/

- `scripts/bucket_shot_harvest.py` — 输入 `key\t<size>` 清单，按体积带 + 竖版预筛，OCR 抽凭据，增量写 CSV（可直接跑）。

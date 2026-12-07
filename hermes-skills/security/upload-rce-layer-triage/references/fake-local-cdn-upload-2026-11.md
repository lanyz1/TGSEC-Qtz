# 假 storage=local → CDN/S3 落地（G3 死判）

案：`66.203.144.80` 清廉中国惠民工程（uni-app H5 + ThinkPHP `/api`），2026-11-05。

## 上传面

- `POST /api/upload/image`，字段名 **`file`**（`image` 字段回「未找到上传文件的信息」）。
- 真 JPEG/PNG/GIF 可过 → `{"status":200,"message":"图片上传成功","data":{"fileInfo":{...}}}`。
- `plainPaths` 含 `/upload/image`、`/upload/video`、`/upload/getS3Sign`（可无 X-Enc）。

## 回包陷阱

```json
"storage": "local",
"domain": "https://gl-s3-bucket-....amazonaws.com",
"file_path": "uploads/image/YYYYMMDD/<md5>.gif",
"cdn_domain": "https://img.sdasdjhguubwsimage.com"
```

`storage=local` **撒谎**：对象在 S3，经 CloudFront CDN 读。

## 三读对照（必须做）

1. `GET {cdn_domain}/{file_path}` → 200 `image/*`，`Via: CloudFront`，`Server: AmazonS3`。
2. `GET https://ORIGIN/{file_path}`（及 `/public/` `/storage/` `/api/` 前缀）→ 404 len=146 nginx。
3. `GET {domain}/{file_path}`（S3 直链）→ 403 AccessDenied；列桶同样 403。

## 危险扩展名行为

- 文件名带 `.php` / body 带 `<?php`：TLS 层 RemoteDisconnected 或 read timeout（宝塔 WAF 掐连接）。
- 原始 chunked multipart（SOCKS5）对危险名常空回包 → **不要**记成「chunked 已过 G1」。

## getS3Sign

上传成功后再 `POST /api/upload/getS3Sign {path:file_path}` → 「未找到上传文件」/「1分钟内请求过于频繁」。签名口不是二次写源站的捷径。

## 交付

`rec shell/root = false`。上传洞只报「CDN 任意写图」，禁止报 getshell。
换面：管理端本地落盘上传、日志/模板 include、主机/宝塔/SSH。

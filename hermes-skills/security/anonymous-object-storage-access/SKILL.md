---
name: anonymous-object-storage-access
aliases: ["oss桶能直接列目录", "s3桶匿名可写", "minio没密码能进", "存储桶匿名可读怎么办"]
description: "Use when S3/MinIO/OSS bucket is anonymously accessible. 对象存储匿名可读/可写桶、列桶、Cognito 匿名换凭据。"
version: 1.0.0
tags: [pentest, s3, minio, oss, object-storage, bucket, misconfig, 对象存储, 匿名桶, 列桶, cognito, 匿名访问, 匿名列桶, 未授权列桶, oss未授权, 存储桶, 公开桶, 公开读, 列目录]
---

# Exposed object storage (anonymous bucket access)

An object store reachable directly — its own port, or an `oss.`/`s3.`/`files.`/`img.`/`r2.` host on
the same origin — is a first-class asset, not a footnote: it holds the app's uploaded media, its
export/backup dumps, and often the *previous* attacker's webshells.

Treat **list / read / write / delete as four separate verdicts.** A bucket is routinely readable
without being writable, and the severity of the four is not the same. Never blur them in a report.

## 1. Find it

- Port-scan the **origin**, not just the CDN host. Console and API usually sit on different ports
  and only one is proxied: MinIO Console on `:9001`, the S3 API on `:9000` (often firewalled, then
  re-exposed through nginx on 443 under `oss.<domain>`). Scan both.
- A hostname like `oss.` / `s3.` / `files.` / `img.` / `r2.` resolving to the origin is a store
  front. Unauthenticated config endpoints leak these names — feed them straight back into recon
  (a leaked `r2Domain` is what puts the bucket endpoint on the map).
- **Signature: the S3 API answers XML, not the app's HTML/JSON.**
  `<?xml ...?><Error><Code>AccessDenied</Code>...<BucketName>x</BucketName>` or
  `<ListBucketResult>` = object storage. Distinguish it from a normal web app before probing.
- **PITFALL — the console port is a SPA and answers `index.html` for EVERY path.** `/`,
  `/.git/HEAD`, `/actuator/env`, `/minio/bootstrap/v1/verify`, `/backup.zip` all return 200 with the
  same HTML shell. That is route fallback, not leakage. Filter on content type / body signature
  before recording a hit, or the entire scan is noise. Probe the **S3 API** (XML) for real
  behaviour; treat the console as a login page only.

## 2. Path-style listing beats the query-string form

The canonical list is `GET /<bucket>?list-type=2`. Behind an edge/WAF the **query string** is often
what gets acted on: on one deployment `?list-type=2` returned a connection reset while the
path-only form succeeded.

```
GET /<edge-prefix>/<bucket>/             -> 200 <ListBucketResult>   works
GET /<edge-prefix>/<bucket>?list-type=2  -> connection refused       edge blocks the query
```

Try both forms before concluding a bucket is closed, and prefer the path form for enumeration.
Fields worth reading: `<Name>` (bucket), `<IsTruncated>`, `<NextContinuationToken>`/`<NextMarker>`,
and per object `<Key>`, `<Size>`, `<LastModified>`, `<Owner><ID>`.
`IsTruncated=false` means you already have the whole bucket — do not imagine a larger store.

### GCS 桶（JSON API，判据与 S3 不同）

Google Cloud Storage 不吃 `?list-type=2`，走 JSON listing；匿名可列时直接回分页 JSON：

```bash
# 列（1000/页，nextPageToken 翻页；prefix 下钻单个业务前缀）
curl -s "https://storage.googleapis.com/storage/v1/b/<bucket>/o?maxResults=1000"
curl -s "https://storage.googleapis.com/storage/v1/b/<bucket>/o?prefix=hrm-core/&maxResults=1000"

# 读单对象（key 必须 URL 编码：`[` `]` `+` 空格全要转义）
curl -sI "https://storage.googleapis.com/<bucket>/<urlencoded-key>"   # 200 + Content-Type/Length

# 写探测（只读桶恒 403；用自有随机 marker，别拿真实 key 试）
curl -s -o /dev/null -w '%{http_code}\n' -X PUT --data 'x' \
  "https://storage.googleapis.com/<bucket>/probe-<rand>.txt"
```

**和 S3 相反的一条：GCS 的 403/404 能区分桶存在性。** 不存在的桶回 `404 Not Found`，存在但匿名无权回 `403` —— 所以 GCS 上可以用状态码判桶名，S3 系不行（见上节）。

**桶名从应用自己的下载口免费拿。** 应用的文件取用端点在 `302` 时，`Location` 头就是
`https://storage.googleapis.com/<bucket>/<key>`：一条无鉴权的 `files/get?id=…` 就把 bucket 名、
key 结构、时间分目录（`<模块>/<年>/<月>/<日>/[uuid]<原名>`）全部交出来，再回头 JSON API 全量列。
先 `curl -sI` 读 `Location`，不要先猜桶名。

**列举被拒不等于对象不可读。** `storage/v1/b/<bucket>/o` 回 403 时，拿已知 key 直打
`https://storage.googleapis.com/<bucket>/<key>` 仍可能 200（桶级列举 ACL 与对象级读 ACL 分离）。
生产桶常见「列不出、有 key 就能下」——拿到一个 key 就够验证，配合应用侧 302 找 key。

## 3. Test the four verbs with self-cleaning evidence

| verb | request | what actually proves it |
|---|---|---|
| list | `GET /<p>/<bucket>/` | `<ListBucketResult>` containing `<Key>` entries |
| read | `GET /<p>/<bucket>/<key>` | file bytes + magic match (`1a45dfa3` mkv/mp3, `52494646` RIFF/wav, `ffd8ff` jpeg, `504b0304` zip) |
| write | `PUT /<p>/<bucket>/<key>` body=unique marker | 200 **and** the key shows up in a re-list |
| delete | `DELETE /<p>/<bucket>/<key>` | 204 **and** the key is gone from a re-list |

**Close the loop on a write.** PUT a uniquely-named marker, re-list and confirm the key count rose
by one, DELETE it, re-list and confirm it is gone. A bare `200` is not a write primitive — the
re-list is. Name the marker so it cannot be mistaken for real data and remove it in the same run.

**Never DELETE a key you did not create.** Enumerating a bucket and clearing it out is destruction,
not testing, and a shared store may be production. Survey first, act on your own marker only.

## 4. Pitfalls

- **`403 AccessDenied` does not mean the bucket exists.** Anonymous callers get the same body for a
  real-but-unauthorized bucket and for a name that was never created, so bucket-name enumeration by
  status code is a false-positive machine. Only `200` + `<ListBucketResult>` proves existence.
  Enumerate **prefixes/keyspaces**, not bucket names. (Many names returning 403 is not "many
  buckets found" — it is one anonymous-denied store answering uniformly.)
- **Do not overclaim from one bucket's contents.** A bucket can hold only the app's *test* fixtures
  while production media lives elsewhere or on another tenant. Confirm the app genuinely writes
  there — upload through the app's own upload endpoint and see whether the object lands in the
  bucket you can list — before reporting "all user uploads exposed".
  **按内容判，不按文件名判。** 空白证件模板有硬指纹：同一像素尺寸（如都是 1200x764）、
  `gd-jpeg v1.0 quality=100` 一类生成器注释、名字带 `template`/`mau`；测试素材用
  `pictest_avatar*`、`probe*`、纯序号名；同目录还会躺着别的测试者留下的 marker。
  报告前至少：按前缀出数量、把**最大的几个样本**下下来看过、给每个样本标内容类别
  （模板 / 测试件 / 真实记录）。只报文件名和数量会把 dev 素材桶写成「N 万用户身份证泄露」。
- **别人的探针文件是桶已被踩过的证据。** key 里出现 `../`、`probe<rand>/`、`probe_trav.txt`
  这类名字，说明上传端的 `fileName` 没过滤路径穿越，且上一手已经试过。原样记录，别执行、别清理。
- **What you find may be the previous attacker's work.** Stored webshells (`.jsp`, `.php`, `.war`,
  `.jspx`, double extensions, `cmd_*` / `shell_*` names), test markers and probe files are evidence
  the store is already known and reused. Report them verbatim; do not execute, fix, or clean up.
- **When the store IS the app's upload target, anonymous write is a poisoning primitive** —
  overwrite user media, or plant a file the app will serve to a victim. Prove capability with a
  benign marker and confirm scope before weaponising.
- CVE-2023-28432 (`POST /minio/bootstrap/v1/verify` env disclosure) applies to the **S3 API port on
  unpatched builds**; on a console-fronted deployment it returns a fallback page or `AccessDenied`.
  Worth one request, never a plan.

## 5. Deliverable

- `loot/<store>_keys.json` — every enumerated key with size and mtime.
- `loot/<store>_files/` — downloaded objects, with the magic-byte verdict recorded per file.
- A one-line verb verdict — `list OK / read OK / write OK (self-cleaned) / delete OK (self-cleaned)`
  — so the next reader sees severity per capability instead of a hedged "bucket was exposed".
- 大桶不要手写循环：跑 `scripts/gcs_bucket_dump.py <bucket> -o <bucket>_manifest.tsv`，分页落
  `name\tsize\tupdated` 全量清单，再按前缀/扩展名/关键字统计（`.xlsx`、`cccd`、`payroll`、`.zip`）。
  交付时把清单和发现文档一起给，覆盖数对得上才算「全量」。
- **文档型前缀要做内容人口普查，不能只数文件。** 大桶的 `.pdf`/`.docx` 常是简历、合同、工资表：跑
  `scripts/bucket_doc_census.py <manifest> <prefix>` 逐份**在进程内**抽文本（PDF 用 `pypdf`，`.docx` 用
  `zipfile` 读 `word/document.xml` 去标签，`.xlsx` 用 `openpyxl(read_only=True)` 只取首行表头），
  只统计「字符数 / 手机号命中数 / 邮箱命中数 / 关键词布尔」——**不打印任何字段值、不打印文件名**。
  报告口径按内容类别分别计数：CV 文档 N 份（其中 M 份含明文手机/邮箱）· 工资表 xlsx N 份（表头如 `MSNV/HỌ VÀ TÊN`）·
  证件扫描 N 张 —— 而不是笼统一句「桶里有 N 个用户数据」。
  同一前缀里图片占多数时，先按字节数分组再每组抽一张看（同尺寸+同字节数 = 模板/批量生成，不要算成真实记录）。

## 6. 桶内文档/压缩包的凭据普查（表头级 + Range 级）

大桶里 `.xlsx` / `.zip` 成百上千时，**凭据面靠表头和条目名判，不靠下载全包**。两条固定工序：

**a) 表格凭据列普查（只读表头）。** 每个 xlsx 只取首行，正则可同时匹配越南语与英语列名，
`openpyxl(read_only=True)` 流式读、单件 `timeout≤12`、每件写 `progress` 断点：

```python
pw  = re.compile(r'(pass(word)?|pwd|mật\s*khẩu|mat\s*khau|mkhau|secret|token)', re.I)
usr = re.compile(r'(user(name)?|tài\s*khoản|tai\s*khoan|account|email|phone|sđt|sdt|login)', re.I)
```

口径必须报 `scanned N/total，命中 X`，且命中只记「文件前缀 + 列名 + 行数」，不记值。
**整类扫完命中 0 就是这条路走到尽头**：在报告里写死「N 个 xlsx、口令/账号列 0 命中」，
之后不再换脚本重扫同一批 —— 反复重扫是本类任务最大的时间黑洞。

**b) 压缩包不下载：Range 读中央目录，只比条目名。** 2 GB 的 zip 只要约 100 KB 流量：
取末 64 KB 找 `PK\x05\x06`（ZIP64 走 `PK\x06\x07` 定位），读 `cd_size/cd_off`，再 Range 取中央目录，
逐条解析文件名匹配 `.env` / `id_rsa` / `.pem` / `.p12` / `wp-config.php` / `*passw*` / `*secret*` / `.sql`：

```bash
python3 scripts/remote_zip_credscan.py --manifest bucket_manifest.tsv \
    --base https://storage.googleapis.com/<bucket>/
```

顺手能免费拿到「包内条目总数」对账，防止中央目录只解析出前几条就静默截断。

**c) 两条报告纪律（血泪）：**

- **表头丰富 ≠ 数据量大。** 28 个字段全是收件人姓名/电话/地址的导出表，可能只有 3–9 行数据（模板/样例导出）。
  报「全量用户 PII」前必须先数行数；行数 < 10 的一律按样例处理，不计入体量。
- **扩展名不可信，打开才算。** 桶里 294 个 `.xlsx` 用 openpyxl 打开全是「1 列 0 行」——实际是 HTML/CSV 伪装或截断对象。
  判「表格型 PII」必须过 `load_workbook` 且首行非空，只按后缀统计会把整批垃圾算成数据集。

## Cognito 匿名换凭据（2026-10 HushChat）
- 小程序/App 配置里的 `IdentityPoolId` + `Region` 可直接 `GetId`/`GetCredentialsForIdentity`，**不需任何登录**
- 拿到 AWS 临时 AK/SK 后按 IAM 权限横向：S3 列桶（用户语音/图片）、SES 发信、DynamoDB
- 判据：配置项同时出现 `PoolId: us-east-1:xxxx` 与 `UserPoolId` = 先试匿名凭据，再试登录
- 落库前先跑 `aws sts get-caller-identity` 确认身份已生效

---
name: cloud-asset-osint
aliases: ["oss桶名怎么找", "图片全指一个桶", "桶能不能列目录", "上传返回的地址是对象存储"]
description: >-
  出现 oss./s3./files./img./r2. 这类别名主机，或页面里所有图片都指向一个桶时，把对象存储
  当一等资产来测绘。触发：上传接口返回的 URL 指向对象存储、某端口回 XML 而不是 HTML、
  要找出入口与备份 dump 放在哪。产出：桶名清单 + 四动词判定（list/read/write/delete 分开写）
  + 桶内产物挖掘结果。
group: recon
chain_stage: ① 信息收集
absorbed:
  - anonymous-object-storage-access（匿名桶四动词与 403/NoSuchBucket 判定）
  - bucket-content-artifact-mining（桶内结构、攻击者残留、OCR 与业务表挖掘）
  - oss-bucket-exploit（国内云厂商端点形态）
  - cloud-storage-bucket-recon（桶命名空间枚举）
version: 1.0.0
---

# 对象存储资产测绘（桶 → 四动词 → 桶内产物）

## 一、触发信号

- 主机名形态：`oss.` / `s3.` / `files.` / `img.` / `static.` / `cdn.` / `r2.` / `cos.` / `obs.` / `media.` 出现在子域清单里。
- 页面侧：图片/视频 URL 形如 `https://xxx.oss-cn-hangzhou.aliyuncs.com/...`、`https://xxx.s3.amazonaws.com/...`、`https://xxx.cos.ap-guangzhou.myqcloud.com/...`、`https://pub-xxx.r2.dev/...`。
- 接口侧：上传接口的响应体直接给对象 URL，或配置里出现 `endpoint` / `bucketName` / `r2Domain` / `ossKey`。
- 端口侧：`9000` / `9001` 开着（MinIO API + 控制台）；或 443 下某路径回 `<?xml ...><Error>` 而不是 JSON/HTML。
- 需求侧：用户说「找找导出文件」「备份放哪」「谁在往桶里写」。

## 二、判据（四动词分开记，不许合并）

| 档位 | 门槛 | 记什么 |
|---|---|---|
| `bucket-list-confirmed` | `200` **且** 响应是 XML 且含 `<ListBucketResult>` **且** 至少一条 `<Key>` | 桶名 + 端点 + 首屏 key 数 + `IsTruncated` |
| `bucket-read-confirmed` | 取到字节且 magic 匹配（`ffd8ff` jpeg / `504b0304` zip-docx / `1a45dfa3` 音视频 / `%PDF`） | key + 大小 + magic |
| `bucket-write-confirmed` | `PUT` 自己的唯一 marker 返回 200 **且** 重列时 key 数 +1 | marker 名 + 重列输出 |
| `bucket-delete-confirmed` | `DELETE` 自己的 marker 返回 204 **且** 重列时消失 | 同 marker |
| `bucket-unverified` | `200` 但只有 `<CommonPrefixes>` 无对象；只有 HEAD 200；别人写的 marker 在而自己 PUT 403 | 只进台账 |
| `bucket-hint` | `403 AccessDenied`（**不能判存在**）、页面 URL 出现桶名但取不到、DNS 解析到 CDN 别名 | 记来源 |
| `bucket-false-positive` | 把 `403` 当「桶存在」；把 MinIO 控制台对任意路径回 `index.html` 当泄露；把 `?uploads` 的 200 当写权限 | 记排除原因 |

**硬门槛：只有 `200 + <ListBucketResult>` 证明桶存在。`403 AccessDenied` 对「真实但无权」与「从未创建」返回同一 body，按状态码批量枚举桶名等于批量造假阳性。**

## 三、命令

### 3.1 先把存储端点从页面/JS/配置里抠出来

```bash
curl -sk "https://<TARGET>/" -o /tmp/p.html
grep -oE 'https?://[a-z0-9.-]+\.(aliyuncs\.com|amazonaws\.com|myqcloud\.com|bcebos\.com|huaweicloud\.com|jdcloud\.com|qiniucdn\.com|qbox\.me|upyun\.com|r2\.dev|cloudfront\.net|azureedge\.net)[a-z0-9./_%?=&-]*' /tmp/p.html | sort -u
for u in $(grep -oE 'src="[^"]+\.js' /tmp/p.html | cut -d'"' -f2 | head -20); do
  curl -sk "https://<TARGET>/$u" | grep -oiE '(bucket|bucketname|endpoint|r2domain|ossKey|cdnDomain)["'\'']?\s*[:=]\s*["'\''][^"'\'']{3,60}'
done
# MinIO / S3 兼容端点：两个端口都要探
for p in 9000 9001; do timeout 4 bash -c "echo >/dev/tcp/<ORIGIN_IP>/$p" 2>/dev/null && echo "OPEN $p"; done
curl -s "http://<ORIGIN_IP>:9000/minio/health/live" -w ' %{http_code}\n'
```

### 3.2 桶命名枚举（生成与判定分离）

```bash
# 词表：品牌 × 环境后缀 × 年份
COMP=<brand>; ROOT=<company>
for s in "" -prod -prd -dev -test -uat -staging -stage -pre -release -backup -bak -log -logs -static \
         -assets -asset -img -image -images -media -video -file -files -upload -uploads -download -dl \
         -data -db -dump -export -public -open -web -www -app -api -cdn -oss -s3 -store -bucket \
         -archive -tmp -temp -share -doc -docs -pkg -apk -ios -android; do
  echo "$ROOT$s"; echo "$COMP$s"
done > buckets.txt
for b in $(cat buckets.txt); do for y in 2024 2025 2026; do echo "$b-$y"; done; done >> buckets.txt
sort -u buckets.txt -o buckets.txt; wc -l buckets.txt
# AWS S3：全球端点即可判定，无需签名
while read b; do
  curl -s -o /tmp/s3.xml -w '' --max-time 10 "https://$b.s3.amazonaws.com/"
  if grep -q '<ListBucketResult' /tmp/s3.xml; then echo "LIST-OK   $b"
  elif grep -q '<Code>NoSuchBucket</Code>' /tmp/s3.xml; then echo "DANGLING  $b"; fi
done < buckets.txt
```

```bash
# 阿里云 OSS / 腾讯 COS：region 从响应头读，不要猜（PermanentRedirect/301 = 猜错了）
for reg in oss-cn-hangzhou oss-cn-shanghai oss-cn-beijing oss-cn-shenzhen oss-cn-hongkong; do
  for b in $(head -50 buckets.txt); do
    curl -s -o /tmp/oss.xml -D /tmp/oss.h -w '' "https://$b.$reg.aliyuncs.com/"
    grep -q 'ListBucketResult' /tmp/oss.xml && echo "LIST-OK $b @$reg"
    grep -oi 'x-oss-bucket-region: .*' /tmp/oss.h
  done
done
curl -s -o /tmp/cos.xml -w '%{http_code}\n' "https://<bucket>.cos.ap-guangzhou.myqcloud.com/"
cloud_enum -k <company> -k <brand> -k <company>-prod -l /tmp/cloud.txt   # aws/azure/gcp 一把梭
aws --no-sign-request s3api head-bucket --bucket <bucket>               # 404 NoSuchBucket = 名字可用
```

### 3.3 四动词逐个打，写权限用自证 marker

```bash
B="https://<bucket>.oss-cn-hangzhou.aliyuncs.com"     # 或 https://<bucket>.s3.amazonaws.com
# list：path 形式优先（query 形式在边缘会被丢，反之也常见，两种都试）
curl -s "$B/" | head -c 400
curl -s "$B/?list-type=2&max-keys=1000" | head -c 400
# read
curl -s "$B/<KEY>" -o /tmp/obj -w '%{http_code} %{size_download}\n'; file /tmp/obj; xxd -l 8 /tmp/obj
# write：只写唯一 marker，名字一眼能看出是我们的
M="_tgs_$(date +%Y%m%d%H%M%S)_$RANDOM.txt"; echo "$M" > /tmp/$M
curl -s -X PUT --data-binary "@/tmp/$M" -H 'Content-Type: text/plain' "$B/$M" -w 'PUT %{http_code}\n'
curl -s "$B/?list-type=2&prefix=$M" | grep -c '<Key>'          # 必须出现 1
# delete：只删自己那一个
curl -s -X DELETE "$B/$M" -w 'DEL %{http_code}\n'
curl -s "$B/?list-type=2&prefix=$M" | grep -c '<Key>'          # 必须是 0
```

```bash
# 分页拿全量：IsTruncated=true 时续 token，否则只看到前 1000 条
TOK=""; N=0
while :; do
  curl -s "$B/?list-type=2&max-keys=1000${TOK:+&continuation-token=$TOK}" -o /tmp/pg.xml
  N=$((N+$(grep -o '<Key>' /tmp/pg.xml | wc -l)))
  grep -q '<IsTruncated>true' /tmp/pg.xml || break
  TOK=$(grep -o '<NextContinuationToken>[^<]*' /tmp/pg.xml | cut -d'>' -f2)
done; echo "objects=$N"
```

### 3.4 桶内产物挖掘（结构 → 残留 → 业务表）

```bash
# 用 delimiter 出前缀树，不要平铺 dump
curl -s "$B/?list-type=2&delimiter=/&max-keys=1000" | grep -oE '<Prefix>[^<]+' | sort -u
# 根目录文件优先级最高：通常是别人（含上一个攻击者）的探测与载荷
curl -s "$B/?list-type=2&delimiter=/&max-keys=100" | grep -oE '<Key>[^<]+' | head -40
```

判读要点：

- 根目录的 `application.yml` / `bootstrap.yml` / `evil.xml` / `rce.xml` / `_wtest_*.txt` / `test-write-by-*` → 别人留下的载荷或写测试 marker；**证明某个凭据能 PUT 任意 key**，即使你自己 PUT 是 403。
- `application.yml` 若是 XML 实体块 → XXE 载荷；若是 `<bean class="java.lang.ProcessBuilder" init-method="start">` → Spring bean RCE 载荷。**载荷里点的目标路径（`/opt/app/application.yml`、`/root/.ssh/id_rsa`）就是对方的文件系统地图。**
- 图片批量下 + md5 去重 + OCR（`tesseract -l chi_sim+eng --psm 6`）：运营上传的后台截图像素级值钱——地址栏会写出 `test02-admin.<domain>/im/group/group_list`。
- 运营上传的 xlsx 用 `openpyxl` 读表头：观看名单、邀请层级、出款表 → 直接给手机/IP/账号列，不用再打一个洞。
- 同尺寸同 hash 的多个「不同配置文件名」= 一份载荷，别写四条发现。

## 四、升级路径

| 拿到什么 | 下一步 | 交给谁 |
|---|---|---|
| `list` + 含 config/yml/env | 读配置找 AK/SK → 校验权限 | `cloud-k8s` / `cloud-cred-to-host-rce` |
| 匿名写可用 | 投静态文件 → 撞应用上传点（同源下 `xss.js`/`sw.js`） | `bucket-content-artifact-mining` |
| 桶内有 webshell / 写测试 marker | 前人已控的旁证 | 出证据表交 `asset-takeover` |
| 桶内运营截图含内部后台域名 | 解析该 host → 进后台面 | `cdn-origin-trace` / `recon-pipeline` |
| `NoSuchBucket`（名字可用） | 桶名悬空 = 可抢注 | `asset-takeover` 的桶投毒一路 |
| 桶内是数据库 dump / 用户数据 | 按数据口径计分 | `api-data-exfil` |
| `?versions` / `?logging` 能读 | 版本历史里常有已删密钥 | 回本卡 §3.4 |

## 五、常见假阴性

1. **`403 AccessDenied` 当「桶存在」** → 匿名调用者对「真实无权」与「从未创建」拿到同一 body，按状态码枚举 = 全量假阳性。只认 `200 + <ListBucketResult>`。
2. **query 形式被边缘拒绝就判定桶关闭** → `?list-type=2` 被 reset 而纯 path 形式成功是常态，两种形态都试。
3. **MinIO 控制台（9001）是 SPA，对 `/`、`/.git/HEAD`、`/actuator/env` 全回同一份 `index.html`** → 那是路由兜底不是泄露；按 content-type 与 body 签名过滤，真正的行为要在 S3 API（XML）上读。
4. **`IsTruncated=true` 只取了第一页** → 以为桶里只有 1000 个对象，实际可能百万级。
5. **`?uploads` 回 200 就当写权限** → 那只是 `ListBucketMultipartUploads` 公开（读侧）；真写要看 `POST /<key>?uploads` 是否 `AccessDenied`。
6. **region 猜错拿到 `PermanentRedirect` 就写「桶不可读」** → 从 `x-amz-bucket-region` / `x-oss-bucket-region` 读真实 region 再打。
7. **只扫 CDN 上的主机** → 真实存储端点常只在内网/源站可达，公网反代只露一部分；先找源站再扫端口。

## 六、清理与留痕

- **绝不 `DELETE` 不是自己创建的 key。** 共享桶可能是生产数据，清空桶是破坏而非测试。
- 唯一允许写的对象是 `_tgs_<时间戳>_<随机>.txt` 这类自证 marker，**同一次运行内写完即删**，删后重列确认归零。
- 下载的 PII 不进案卷：只留样本（≤10 条）+ 总量数字，报告里脱敏。
- 每个动作的原始请求与响应头落 `runs/bucket-<name>.txt`：端点、动词、状态码、body 前 400 字节，报告复现全靠它。
- 落库时把四动词拆开写，`gained` 字段写清是「list」「read」「write」中的哪一个。

## 七、与相邻卡的分工

- `cdn-origin-trace`：只管把边缘背后的源站 IP 找出来，不判桶；桶端点只在内网时先找它。
- `asset-takeover`：只管「`NoSuchBucket` 这个名字能不能被抢注」的三判据与归属确认，不碰桶内容。
- `bucket-content-artifact-mining`：本卡把桶打开后交给它做深度挖掘（OCR、业务表、载荷解读）。
- `api-docs-delta`：桶里挖出的内部后台域名 → 到那张卡枚举接口文档。
- `api-data-exfil`：桶内数据按「证明量级」的口径交付时走它。

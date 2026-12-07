# 子域舰队 → 桶/应用四态分类（白标族实战）

来源：2026-10 三北白标族（`*.ywhbet.cn`）。crt.sh 拉出 47 个子域，其中 20+ 个 `*api` 品牌实例、若干 `*tp`/`*htmlal`/`*s3kvdz`/`*apkal` 静态分发域、`*html` 打包控制台。

## 1. 命名即角色

| 子域形态 | 角色 | 打点 |
|---|---|---|
| `*api.<apex>` | 品牌 API 实例（一品牌一套库） | `/v1/*`，跨实例同 token 差分 |
| `*tp.` `*htmlal.` `*s3kvdz.` `*apkal.` | 对象存储 / 静态站 / COS 源站 | `GET /` 四态定性 |
| `*html.` / `*app.` | 打包/分发控制台 | `/api/admin` 家族 |
| `*jd.` `*m.` | 短链 / H5 域名 | 只做品牌归属 |

## 2. `GET https://<sub>/` 四态判读

| 报文（前 4KB 内） | 结论 | 动作 |
|---|---|---|
| `<ListBucketResult>` | **桶公开可列** | `?prefix=&max-keys=1000` 翻页 |
| `<Code>NoSuchKey</Code>`（任意路径都回） | 桶存在、对象层匿名可读 | 拼确定性 key 直下 |
| `<Code>AccessDenied</Code>` | 桶存在、List 拒 | 只测对象 key |
| `404 page not found` / HTML | 不是桶 | 转应用面 |

对照：腾讯 COS 源站域名回 `NoSuchKey`，同桶的 `cos-website` 端点回 200 兜底 HTML，两者要分开看。

## 3. 翻页

```
GET https://<sub>/?max-keys=1000&marker=<NextMarker>
```

- 续页游标 = `<IsTruncated>true</IsTruncated>` + `<NextMarker>`；`<KeyCount>` 很多实现不返回，别依赖。
- 9 万 key ≈ 90 页；单线程 ~5 页/s 足够，多线程会撞云侧限流。
- `scripts/bucket_fleet_probe.py --keys` 可直接 dump。

## 4. 坑（实测）

- **并发写文件的坑**：后台 lister 还在 append keys 文件时，下载脚本按行同时读 → 读到半截 key（`.web` 来自 `.webp`，`.jp` 来自 `.jpg`），随后全 404，误判「对象被删」。要么等 lister 落完，要么直接从一次稳定列表响应取 key。
- **抽样用 contact sheet**：20 张拼一张图一次看，比逐张 vision 快一个量级。
- **公开可列 ≠ 有 PII**：本族 9 万 key 抽样全是宣传海报、默认头像、APK，还有别的攻击者探针（`PWNED_by_APT_*`、`x.php`、`php_test.php`）。桶可匿名写会吸引这些垃圾，别当自己命中。
- **桶可写不等 Runnable**：对象存储不执行 PHP/JSP，别写成 RCE。
- key 形态 `<前缀>/app/<YYYYMMDD>/<32hex>.<ext>` 时，日期段可枚举、hex 段不可猜；按日期分桶抽样即代表性样本。

## 5. 与其他面的衔接

同一个桶域可能同时是品牌前端图的 CDN：拿到 key 目录后，回头对品牌 HTML 里的图片路径做前缀匹配，能确认哪个品牌在用这个桶，把「桶 → 品牌」归因补上。

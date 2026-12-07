# 自建 MinIO 凭据判定实战（navbox / 2026-10-26）

场景：目标素材面 `db-oss.<域>` / `tx-oss.<域>` 挂在阿里云 ESA + 网宿 CDN 后面，
从公开配置接口只拿到 `oss.base.url`，没有任何凭据。

## 1. 指纹判定链路（实际顺序）

| 步 | 动作 | 结果 |
|---|---|---|
| 1 | 桶名 × 阿里云 **19 个 region** 全扫 | 全 `NoSuchBucket` ⇒ **不是阿里 OSS** |
| 2 | 看错误体 | `<BucketName>navbox</BucketName>`，桶名不用猜 |
| 3 | 看响应头 | `X-Amz-Id-2: dd9025bab4ad...` ⇒ **MinIO 默认部署 ID** |
| 4 | 任意 key 匿名 GET | 200 + 842 KB 真实对象 ⇒ 读公开 |
| 5 | 桶根 + 14 个前缀 PUT | 全 `403 AccessDenied`，错误体 `Resource: /navbox/` ⇒ 写私有 |

结论：**自建 MinIO，读公开写私有**。第 1 步是关键分叉——不做地域全扫就会
把它当「某家云的私有桶」放弃，而实际上云厂商根本不认这个桶。

## 2. AK 存在性对照实验（本卡核心的可复用读数）

全部用合法 SigV4（boto3，`signature_version='s3v4'`，`addressing_style='path'`），故意用错 SK：

```
minioadmin      -> SignatureDoesNotMatch     ★ 唯一落在这一格
minioadmi       -> InvalidAccessKeyId
minioadminX     -> InvalidAccessKeyId
<随机 10 位>     -> InvalidAccessKeyId
rootuser        -> InvalidAccessKeyId
navboxadmin     -> InvalidAccessKeyId
admin / root / minio / navbox -> InvalidAccessKeyId
```

⇒ **`minioadmin` 确认是唯一真实存在的 AccessKey**，且部署后没改名。
这一步把「未知面」变成「已知用户名 + 未知密码」，是后续投入决策的唯一依据。

**反面教训**：只发一次 `minioadmin` 拿到 `SignatureDoesNotMatch` 就下结论不够 ——
复核时无法排除「这个部署对任意 AK 都回同一个码」；必须带变体对照组。

## 3. 定向口令 14 组（全灭，按纪律停手）

组合维度：`minioadmin`+年份/`!`/`@123`、`minio`+`admin`、桶名变体、`Admin@123`、
`minioadmin123`、公司缩写+年份。**14 组封顶即停**，不铺通用字典（root 账号对通用表命中率极低）。

结果：全部仍是 `SignatureDoesNotMatch`（说明 AK 一直活着，只是密码不对）。

## 4. 管理面不可达的实证

- `POST /minio/bootstrap/v1/verify`（CVE-2023-28432）走 CDN → 错误体回显
  `at '/navbox/minio/bootstrap/v1/verify'` ⇒ **CDN 把 `/` 硬重写成 `/navbox/`**。
- 试 11 种穿越编码（`../`、`%2e%2e`、`..%2f`、`%252e%2e`、`..;/`、`//`）→ 全被归一化。
- 结论：**路径前缀被重写的部署上，MinIO 管理面物理不可达**，该 CVE 直接划掉。
- 另：子域枚举 `minio.` / `console.` 全零解析，无独立运维面。

## 5. 写权限的边界（报告口径示例）

即使拿到桶写权限，实测确认：

- ✅ 可覆写 `/image/YYYYMMDD/<hash>.gif.enc` 全部素材 → 全站 H5 广告位与落地跳转**视觉层**可控
- ❌ **换不了安装包**：IPA/APK 由超级签平台（`f.<第三方>:8001`）下发，桶里根本没有
- ❌ **进不了后台**：admin 登录是独立链，桶写权限拿不到 token

⇒ 报告里写「可覆写素材（视觉层）」+ 紧跟着「不含安装包，不含后台」，
绝不写成「可劫持站点」。

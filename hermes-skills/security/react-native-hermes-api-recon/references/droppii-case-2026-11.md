# droppii.com 实录（2026-11）

越南 dropshipping 平台（Dandelion Vietnam，~13 万卖家、15 万单/月）。API 在 `api.droppii.com`，仅越南 IP 可达。

## 资产面
- crt.sh + certspotter → 105 个子域。certspotter 更快更稳：
  `https://api.certspotter.com/v1/issuances?domain=<d>&include_subdomains=true&expand=dns_names`
- 无法解析的子域（ops/erp/elastic/starrocks/neo4j…）= 内网 DNS，不计入攻击面。

## 包
- `com.droppii.business`（卖家）/ `com.droppii.customer`（买家），均 Hermes v96。
- 直链：`d.apkpure.net/b/APK/<pkg>?version=latest` → 302 `data.winudf.com`。

## 契约（Web 端 Next.js 抽）
- 卖家后台 `biz.droppii.vn`、商城 `droppii.vn`。
- `baseUrl = https://api.droppii.com`；`Authorization: Bearer`；localStorage：`droppii-token` / `droppii-refresh-token` / `droppii-user-id`。
- 登录：`POST /identity-service/v1/identity/get-token` body `{username,password}`；错凭据 HTTP 200 + `{statusCode:202,message:"Tên tài khoản hoặc mật khẩu không chính xác"}`。
- 注册：`POST /identity-service/v1/app/sign-up/otp` body `{dialCode,identify,type:"SIGN_UP"}` → `POST /identity-service/v1/app/sign-up` body `{phone,otp,password}`；错码 `205`。
- 忘记密码：`POST /identity-service/v1/identity/forgot-password {username}` → 号码不存在 `206`。
- 284 条端点，微服务：identity / order / marketing / product / chat / uploader / tracking / user / promotion / search / realtime。
- 无 token GET 矩阵：232×401、11×404、8×405、4×200、3×500、2×302。公开面只有 `product-service/v1/public/industries`、`marketing-service/v2/app/marketing/install-app/metadata`、`user-service/v1/public/user/sponsor`（存在性 oracle）。

## 网关
- 4.144.34.116 所有 Host/path 全 403（146B nginx），TLS = k8s ingress 假证书 → source-range 白名单。
- 越南住宅代理后同路径 401（无 UA 仍 403）；476 个代理里 28 个可用。

## 未授权 SAS
```
GET /uploader-service/v1/uploader/permanently/<blobName>
→ 302 https://droppii.blob.core.windows.net/droppii-production/<blobName>?sp=r&sr=b&sig=...
```
任意 blob 名都签，但 `test.jpg`、数字、时间戳全 404（blob 不存在）；带 `/` 路由 404、`..%2f` 400。没有名清单就无法转数据。

## 卡点
- 订单/快递在 `/order-service/v1/app/orders`（Bearer）。
- 公开订单 `/order-service/v1/public/orders/{uuid}`：非法格式 500、未命中 404，不可枚举；无公开跟踪页。
- OTP：60/min/IP，无错误锁；6 位不可爆，4 位约 6 分钟量级。
- 内网工具：Grafana 11.6.1 / Argo CD 3.5.2（Azure SSO）/ Airflow（authentik forward-auth）/ Strapi / MLflow / ReportPortal，同一入口后。

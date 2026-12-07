# 前缀级 401 → 白名单反推 + 恒 500 停手指南（2026-10 实测）

> 场景：ESA 前置的 navbox/91tx 后台 `db.<domain>/api/admin/**`。
> 结果：后台**没进去**，但「进不去」被拆成了三个可复用判据。

## 1. 初始误判：以为要换 header

```
GET /api/admin/user/list → 200 {"code":401,"msg":"未能读取到有效 token"}
```

本能反应是换 header 名：`token` / `X-Token` / `Admin-Token` / `sa-token` / `Blade-Auth` /
`X-Access-Token` / `Authorization` / `X-Real-IP` / `X-Forwarded-For`，以及把 `token` 塞进加密 payload
—— **报错一字不变**。

⇒ 这说明**拦截器根本没读 header**（否则无效值会回不同文案）。整条路作废。

## 2. 关键一发：前缀外假路径

```
GET /api/admin/zzzz_nonexistent_9127 → 401 未能读取到有效 token
GET /api/zzzz_nonexistent_9127       → 400 + 0B（空体）
```

- `/api/admin/**` 是**前缀级、路由前**拦截 ⇒ 零存在性区分度
- **`400 + 0B` = 路径未映射**，这是本项目最干净的「不存在」信号

## 3. 白名单反推

```
GET  /api/common/login          → 401 当前会话未登录   (catch-all 前缀)
GET  /api/admin/auth/zzzz       → 401
POST /api/admin/auth/logout     → 401
GET  /api/admin/auth/login      → 400 + 0B     ← 只注册 POST
POST /api/admin/auth/login      → 500 服务暂时不可用  ← 穿过拦截器
```

⇒ 白名单 = `{POST /api/admin/auth/login}` 一条，**精确路径匹配**。
`GET` 的 400 是**方法未注册**，极易被误判成「端点不存在」而丢弃。

## 4. 第二层：恒 500 = 模块未部署

对 `POST /api/admin/auth/login` 喂 8 种形态：

| body | Content-Type | 结果 |
|---|---|---|
| form `q=<AES密文>` | form-urlencoded | 200 `code:500 服务暂时不可用` |
| form 仅密文（无 q 键） | form-urlencoded | 同上 |
| 空 body | form-urlencoded | 同上 |
| 纯垃圾 `zzzz` | form-urlencoded | 同上 |
| base64 密文 | text/plain | 同上 |
| 裸密文字节 | octet-stream | 同上 |
| `{username,password}` | **json** | **400** |
| 带引号 base64 串 | **json** | **400** |

判读：

1. **JSON 一律 400** ⇒ 应用层只接受非 JSON；JSON 探针的 400 **不含存在性信息**
2. **非 JSON 一律同句 500** ⇒ 异常在读到 body 前，与凭据/密钥/包络全无关
3. ⇒ **停手**，进 ⑤ 全阴性交接

## 5. 顺带排掉的口径（别重复投）

- **Host 头打源站**：拿目标 vhost 打同集群另三台裸 IP → 全 `530` 假 Cloudflare 页 ⇒ vhost 不匹配，不同源
- **上传口**：`GET .../upload/image` → 400（映射存在），但 POST multipart **全返 401 要会话**
- **会话载体**：响应不下发任何业务 Cookie（只有阿里云 ACW 的 `acw_tc` / `cdn_sec_tc`）⇒ 无会话可复用
- **前端存 token 的位置**：读 `localStorage` 键名（本例 `NAVBOX_DEVICE_ID`）—— 既确认归属，也确认**没有** token 键
- **OSS 归属**：`AccessDenied` XML 里带 `<BucketName>` = 平台内部代号，数据层铁证；
  ⚠ list 被拒**不代表对象不可读**，单个对象常常照样 `200`（实测 `.enc` 842KB 直接拉下）

## 6. 速查表

| 读数 | 判读 | 动作 |
|---|---|---|
| 前缀内假路径 401 | 前缀级路由前拦截 | 停枚举，改白名单反推 |
| 前缀外假路径 400+0B | 路径未映射 | 用 400 当干净 oracle |
| 某路径**非 401** | 在放行白名单 | **真实特权端点**，逐条验方法 |
| GET 400 / POST 有响应 | 只注册 POST | 换方法重打 |
| 三种 body 同句 500 | 模块未部署 | **停手换赛道** |
| JSON CT → 400 | 应用只收 form/raw | 统一改 form 编码 |

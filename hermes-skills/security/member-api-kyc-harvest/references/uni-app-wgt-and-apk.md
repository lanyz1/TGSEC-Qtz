# uni-app 会员 App：wgt 与 APK 提取

## 1. 先拿 wgt（前端全量，性价比最高）

`POST /api/index/appUpdate {}` → `data.download_url` 常是 `https://<cdn>/app/v<ver>.wgt`（zip，几十 MB）。

```
curl -L <wgt> -o app.wgt && unzip -q app.wgt -d ext
```

- `ext/app-service.js` 是**整个前端**：所有 `/api/...` 路径、`baseUrlData`（防封轮换域列表）、`apiKey`、`dunKey`、版本号都在这里。
- `ext/manifest.json`：uni-app appid（`__UNI__xxxx`）、版本、`nativePlugins`（如 `dunClinkApiForUni`）。
- 抽 API：`re.findall(r'"(/[a-zA-Z0-9_]+/[a-zA-Z0-9_/]+)"', s)`，过滤页面路由（`/pages/...`）只留接口。
- 抽密钥：`apiKey="..."`、`dunKey="..."`、`AKIA[0-9A-Z]{16}`、`LTAI...`、`appid`。

## 2. 再拿 APK（只在需要原生插件/渠道信息时）

下载页常是 `/ffapk/<app_no>`，返回一段 JS：`location.href = decodeURIComponent('%2Fffapk%2Fdown%3Fip%3D...%26app_no%3D...%26time%3D...%26sign%3D...')`。

- 立刻跟随：`https://<host>/ffapk/down?ip=<你的IP>&app_no=<x>&time=<ms>&sign=<md5>`；**签名带时间戳，链接几分钟就过期**，过期回「应用已过期」。
- 响应头几字节是 `PK` 即 APK。

结构（uni-app/DCloud 壳）：
- `assets/apps/__UNI__*/www/` = 内嵌 wgt（通常与线上下载的一致）。
- `assets/dcloud_uniplugins.json` = 原生插件列表；`assets/supplierconfig.json` = 渠道 appid（vivo/小米等）。
- `assets/data/dcloud_control.xml` = DCloud appid + license。
- 78 个 `classes*.dex` + `lib/arm64-v8a/*.so`：dex 里通常只有 DCloud 自己的域名，原生库无明文服务地址。

## 3. 预期与止损

- 客户端是**薄壳**：管理后台 URL、数据库凭据、AWS/阿里云 AK 基本不会出现在里面。花 20 分钟确认 wgt 与线上一致、grep 完密钥就可以停。
- `baseUrlData` 里的兄弟域（同模板的其他盘）多为 wildcard-only 或已死：先 `getent hosts <apex>` 和随机子域，apex 不解析就别按「活平台」做计划。
- 同一个模板会复用同一 `apiKey`（如 `SAKv...`）和 `shareStoreKey`（如 `jingyi-userNpm`）；这些是模板家族指纹，不是本目标的 DB 钥匙。

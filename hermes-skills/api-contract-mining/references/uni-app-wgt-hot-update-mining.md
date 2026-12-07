# uni-app 热更新包（.wgt）挖新实例

## 为什么值得挖

APK 里的 `assets/apps/__UNI__*/www/app-service.js` 只是**装机版本**。uni-app 的 `.wgt` 热更包是同一套前端的新构建，常常指向尚未出现在 APK 里的新 API 基址/新域名。实测：从 APK 下载 CDN 的同一分发目录里拿到 `xfwj.wgt`，解包后 `API_BASE_URL` 指向一台全新 `IP:端口`（APK 里完全没有），配套新域名当时还是 NXDOMAIN。

## 取包

1. APK 下载域先解析 CNAME：`dig +short <sub>.<domain> CNAME`。回 `*.cloudfront.net` 说明是对象存储分发，不是普通虚拟主机，可以按对象名补扫。
2. 对分发补扫对象名（不要只试 `backup.zip`）：`<app>.wgt`、`app.wgt`、`hot.wgt`、`update.wgt`、`<app>220.wgt`、`www.zip`、`dist.zip`。热更包通常与 APK 同桶且公开；`Content-Type: application/x-www-form-urlencoded` 也照收。
3. 服务端设置里通常有当前线上包：`get_setting` 的 `hot_file` / `app_hot_update` 字段直接给 URL（本例是另一个 44MB 的 `xfwj220.wgt`）。两者都下，做版本对比。

## 解包与提取

```bash
unzip -o xfwj.wgt -d wgt
ls wgt/app-service.js wgt/manifest.json wgt/app-config-service.js
grep -aoE 'API_BASE_URL[^,}]{0,120}' wgt/app-service.js
grep -aoE 'https?://[A-Za-z0-9._:/-]+' wgt/app-service.js | sort -u \
  | grep -vE 'w3\.org|github|uviewui|cloudfront|amazonaws|myqcloud'
```

- `manifest.json` 给版本号/`code`，与 APK 版本对比判断新旧。
- 端点差集：两版各自 `grep -oE '/api/[A-Za-z0-9_/.-]+' | sort -u`，再 `comm -23`。完全一致=没有新面，别硬编故事。
- `app-config-service.js` 的 `__uniConfig.pages` 能看新模块；模块名不等于接口存在，必须回源站实测。

## 新实例判定与处置

- 新基址是裸 `IP:端口` 时先做 connect 探测。**80 端口回国内 ISP「域名未备案」不代表服务没起**，应用可能在非标端口（本例 31221）。
- 非标端口若直连、国内 HTTP 代理、国内 SOCKS5 全不通，说明只放行特定来源（运营商/白名单）。挂一个定时监视器（如每 5 分钟 connect 一次，通了立即拉 `get_setting`），不要反复手打。
- 新域名 NXDOMAIN 不代表没用：可能只在特定 DNS/地区解析，或尚未启用。记录并监视，别当结论。

## 坑

- `.wgt` 解包后没有 `app-service.js` 时先 `unzip -l` 看结构，别直接判「包是空的」。
- 几十 MB 的大 wgt 解包后的 `app-service.js` 可能与 APK 字节级一致；先比长度/hash 再比端点，省时间。
- 热更包里的新 API 域名如果尚未解析，不要把它写成「新入口已确认」；写成「候选基址，端口待放行」。

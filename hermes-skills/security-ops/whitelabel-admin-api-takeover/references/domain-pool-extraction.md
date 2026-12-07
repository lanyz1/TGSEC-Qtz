# 从客户端产物抽域名 / 边缘池

## 1. uni-app 热更包（`.wgt`）

```bash
curl -s -o app.wgt https://<update-host>/<ver>.wgt
python3 -c "import zipfile;zipfile.ZipFile('app.wgt').extractall('wgt_x')"
grep -rhoE 'https?://[a-zA-Z0-9._/-]+' wgt_x/*.js | sort -u
grep -rhoE '.{40}(domain|api|config)\.json.{80}' wgt_x/app-service.js
```

常见产物：`*-domain.json`（API 线路池）、`*-api.json`、`*-config.json`。
APK 同理：`strings -n 8 app.apk | grep -oE 'https?://[a-zA-Z0-9._-]+'`。

**先挑最小的 APK 看**：<2MB 的 WebView 壳常直接硬编码 `<brand>.json` 的桶地址并动态加载站点——`strings -n 6 app.apk | grep -iE 's3|oss|aliyuncs|amazonaws|\.json'` 一发入魂。

**加固壳识别**：APK 里 `classes.dex` / `classes2.dex` 是**目录**（名字乱码），真 dex 藏在里面，`strings | grep 'L<包名>/'` 搜不到任何目标类 = 加固（jiagu 系）。静态反编译会崩且拿不到业务类，别在上面烧时间，直接转真机内存 dump。

## 2. 公开对象存储里的配置（桶根 403 ≠ 对象不可读）

```bash
# 地区约束报错会直接告诉你 region
curl -s https://<bucket>.s3.amazonaws.com/
# 直取已知 key
curl -s https://<bucket>.s3.<region>.amazonaws.com/<key>
curl -s https://<bucket>.oss-cn-<region>.aliyuncs.com/<key>
```

- `IllegalLocationConstraintException` 里带 `The <region> location constraint is incompatible` → 桶在那个 region，换 region 端点重试。
- `AccessDenied` 只说明不可列举；**配置类对象常被单独设 public-read**，按已知 key 直接取。
- 顺带枚举同前缀 key：`<brand>-domain.json`、`<brand>.json`、`<brand>-api.json`、`<brand>-config.json`、`<brand>-version.json`。

## 3. 会员端 SPA 推导 API 主机

```bash
grep -oE '\$\{[^}]*\}/api|//api\.\$\{[^}]*\}' assets/api-*.js
```

`${location.protocol}//api.${host}` 这类拼接 → 每个前端域名都有一个 `api.<域名>`。
前端被 CDN 403 时，换代理或换池里另一条线路取 SPA。

## 4. 客服话术（最快，且拿到的是活线路）

用会员号进在线客服，问「网页版链接 / APP 下载链接 / 邀请码」。客服常一次给全：网页版域名、APP 下载站、专用 IM 下载页，外加直连 `IP:port` 兜底。

## 5. 判定是否同一后端

```bash
curl -s https://<edge>/api/admin/public-config          # 多数这类后台未鉴权
curl -s https://<edge>/api/auth/userinfo -H "Authorization: Bearer <member-token>"
```

`public-config` 比 `site_name` / `app_version` / logo 路径；member token 返回相同 `id` 即同一库。同一库意味着锁、黑名单、账号状态全部共享——换域名只解决「IP 被封 / 方法被卡」，不解决口令。

**用 Host 头反推源站时，默认 vhost 会撒谎**：拿一个已知服务器 IP 配 `Host: api.<目标域>`，默认 vhost 会用自己的站点应答——返回的 public-config 可能是同机上另一套部署。必须校验 app_version / 站点资源指纹，别凭 200 认源站。

**CloudFront 前置的对象存储常被限到单路径**：分布只放行 `/app.apk` 这类固定 key 时，用它去取桶里其它 key（哪怕是 public-read 的配置）会 403——要取桶内容走桶自己的 S3/OSS 端点，不要走 CDN。

## 6. 坑

- 通配 DNS：`*.domain` 全解析到同一 CDN 时，子域爆破拿不到源站差异。
- 直连 `IP:port` 兜底线路可能自带反向代理，把客户端 IP 改写成它自己的出口段（一批 IP 轮换）；那条道被封时换你的出口 IP 无效。
- 同一份配置在 S3 与 OSS 两份冗余，一份取不到就换另一份。

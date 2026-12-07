# APK 中央配置 → 多站矩阵 → 管理机定位

## 0. 何时用

- 目标是一个 App 壳 + 多个品牌站（`xx1`/`xx3`/`xx4`…），H5/API 只暴露当前站；
- 需要回答：这套平台一共几套站？站点服务器在哪？后台在哪？
- 站点 API 全部同构，配置里 `web_url` 指向 `localhost:<port>`，但站点服务器上根本没有这个端口。

这是一条从「客户端包」推到「基础设施全图」的正向路径，比盲目扫站服务器快一个量级。

## 1. APK 静态：先找中央配置入口

```bash
grep -aE 'CENTERDOMAINS|SITECODE|decryptCenterData|AES_SECRET_KEY|BuildConfig' all_dex_strings.txt
jadx -d out dex/classes*.dex   # 加密 dex 会卡住时拆开单独反编译
```

- `CENTERDOMAINS` 是中央域数组；`SITECODE` 是当前站码；
- `decryptCenterData()` / `BuildConfig` 里通常有**固定 key + 固定 IV** 的 AES/GCM 解密；把它抄成 20 行 Python 解密器；
- 解密结果里直接带：站点 API 的 `IP:port`、站点域名、客服域、支付/通知域。

固定 key/IV 解不开时，先确认密文是否 base64url、IV 是 12 字节还是 16 字节；不要直接下「加密不可破」的结论。

## 2. 中央 API 的站点码枚举

```
GET https://<central>/?code=xxN
```

| 响应 | 读法 |
|---|---|
| `{"status":false,"data":{"column":"code"...}}` | 缺 code 参数 |
| `{"status":false,"data":[],"message":"站点不存在"}` | 该 code 无效 |
| 加密 data（base64url） | **该 code 有效**，解出来就是站点配置 |

跑 `xx0..xx20`，再补 `admin/manage/system/config/db/test/dev` 等词。**有效但解不开的 code 也是新站线索**，记成「站点存在、配置未解」，不要当成不存在。

## 3. 一把 key 不是全族通用

- 同一个 App 的固定 key/IV 可能只解「中央配置包」；`?code=` 的响应可能按站派生 key/IV。
- 现象：同一密文前缀、换 host 后 `MAC check failed`。
- 判读：**MAC fail = key/IV 不对，不是站点不存在**。不要花时间跑 IV/CBC/ECB 矩阵，转向 §4/§5 用域名、CT、端口拿站点 IP。

## 4. `web_url=localhost:<port>` 的正确读法

- 这不是站点服务器上的端口，而是**运营方管理机本机**的 admin SPA；
- 站点服务器全端口扫描找不到该端口是正常的，不要写成「后台不可达」；
- 管理机通常单独一台云主机，只开 SSH；admin SPA 由运营方 SSH 隧道访问。

## 5. 用 CT 找管理机

```bash
curl -s 'https://crt.sh/?q=%25.<service-domain>&output=json'
```

重点看这些命名：

- `gl.<domain>`（管理）——常指向一台云 VM，全端口只开 22；
- `manage.` / `admin.` / `dl.` / `wgt.` / `r2-xxN.`。

验证管理机：

```bash
nmap -Pn -p- --min-rate 3000 --open <ip>
ssh -o StrictHostKeyChecking=no -o PreferredAuthentications=none -o PubkeyAuthentication=no <user>@<ip> 2>&1 | head -3
timeout 8 bash -c 'exec 3<>/dev/tcp/<ip>/22; head -1 <&3'
```

- `Authentications that can continue: publickey` = 密码认证关闭，纯 key；
- 结论写法：**「后台管理机已定位；入口是 SSH 隧道后的 localhost:<port>；当前缺 SSH 私钥或后台账号」**——不要写成「后台已拿下」。

## 6. H5 chunk 的调用点 → 精确参数

页面 chunk 里常见 `(0,d.Ri)({level:e})`：`Ri` 是 API 模块导出的函数名，不是 URL。到主包/API 模块 chunk 搜 `Ri` 的定义，拿真实路径和参数；响应字段从同页模板里的 `realname/phone/level` 反推。详见 `references/spa-chunk-graph-and-alias-mining.md` §7。

## 7. 判读纪律

- 解析 BOM、过滤 SPA 兜底 200：按 SKILL.md 铁律 6–7，不要逐端点重学。
- 先证明「数据在哪台机/哪个库」，再谈拖库；管理机定位 ≠ 数据库到手。
- 报告分三档写：**接口可达 / 有权限拿到数据 / 已实际取到数据**。不要把「找到后台入口」升级成「已控制后台」。

## 8. APK 签名证书：开发者地理与厂商身份

```bash
for f in $(unzip -l app.apk | grep -oE 'META-INF/[^ ]+\.(RSA|DSA|EC)'); do
  unzip -p app.apk "$f" | openssl pkcs7 -inform DER -print_certs -text -noout \
    | grep -E 'Subject:|Issuer:|Not Before|Serial'
done
```

- Subject 的 `C/ST/L` 给开发者地理（如 `C=中国, ST=江苏, L=南京`），`O/OU/CN` 给公司/团队；Not Before 看过期时间与证书年龄。
- `O=OU=CN=np` 这类占位证书 = 复用的模板 keystore，只能取地理，不能当公司名。
- 同一应用族的不同包可能由不同主体签名：会员端是运营方/外包，IM 壳可能是成品供应商（如印度厂商签的 TG 壳）。按包分别记，不要归成一个主体。
- 拿证书 SHA-256 指纹反查同签名的其他 App，是找同一开发者其他盘口/产品的正路：`keytool -printcert -jarfile app.apk` 取指纹，再到 APK 数据集/应用商店比对。
- 加密/乱序过的 APK：zip 条目名被改写成 `AndroidManifest.xml/<乱码>` 这类结构时，不要 `jadx app.apk`，直接解出 `classes*.dex` 后 `jadx -d out --no-res classes*.dex`。

## 9. Telegram 魔改壳指纹（诈骗 IM 常见）

看到这些就是 TG 客户端壳，不是自研 IM：

- `assets/*.attheme`（TG 主题）、`assets/emoji/v14_emoji*`、`libtmessages.*.so`、`libclientcore.so`；
- 包名常见 `com.<vendor>.messenger`（vendor 即壳商）。

静态配置在 `com.<vendor>.messenger.BuildVars`：

- `APP_ID` / `APP_HASH`：该壳在 Telegram 注册的 API 凭据；
- `dotDomain` / `dotHost` / `dotKey` / `dotIv`：**DoH（DNS over HTTPS）线路配置，不是 TG 数据中心**。不要报成「私服 TG 地址」；`ENABLE_NETWORK_DOT*` / `ENABLE_NETWORK_DNS` 同理；
- `ENABLE_NETWORK_BB_SHIELD` / `CB_SHIELD_*`：抗封盾 SDK 与 license key，本地代理常是 `127.0.x.x`；
- `WALLET_ENABLE` / `WALLET_RED_PACKET_ENABLE`：壳内钱包/红包；
- 线路引擎 `NetWorkManager` / `RouteCoordinator`：oss/ym/doh/dot/dns 五类线路，失败时远程拉 bootstrap。这类域名多为 GeoDNS 种子，**公共 DNS 查不到 A 记录 ≠ 域名死了**，是只给客户端 bootstrap 用。
- 判断私服还是官方 TG：看 DC 地址是否被改（`Datacenter` / `ConnectionsManager` / native）。仍用官方 DC（149.154.x / 91.108.x）= 连真 Telegram，DoH 只是翻墙；DC 全改 = 私服。

## 10. 热更新包（uni-app `.wgt`）→ 新 API 基址与迁移中的新基建

离线包 `assets/apps/__UNI__*/www/app-service.js` 只是**装机那一版**；运营方后续发版走热更新 `.wgt`，常常更新、且是明文。

1. **先从配置里拿 wgt 地址。** `get_setting` 的 JSON 嵌在 `data` 下（先 `json.load` 取 `d['data']`，再递归），一次把所有 URL 值列出来，host 地图免费到手：`hot_file`（当前 wgt）、`app_hot_update`、`image_domain`、`service_url` / `service_android_url`、`invite_url`、`zhibo_url`、`line_list[].url`、`android_url`。`service_android_url` / `invite_url` 常是新的分发链（另一台主机），按新目标单独测。
2. **APK 的分发域名 / CloudFront 原点通常也直接托管 wgt。** 对同一分发根做已知名 fuzz：`<apk名>.wgt`、`<apk名>220.wgt`、`<apk名>2.wgt`，外加 `backup.zip` / `www.zip` / `db.sql`。判定：200 + `Content-Type: application/x-www-form-urlencoded` + 首字节 `PK` 就是 wgt（CloudFront 不 list，但已知 key 直接 200，不需要列目录）。
3. **解包只看三个点**：
   ```bash
   unzip -o -q x.wgt -d wgt/
   cat wgt/manifest.json                      # 版本 / versionCode，判断新旧
   grep -aoE 'API_BASE_URL[^,}]{0,100}' wgt/app-service.js
   grep -aoE 'https?://[a-zA-Z0-9._:/-]+' wgt/app-service.js | sort -u
   ```
   `API_BASE_URL` 可能直接是**裸 IP:非标端口**——那就是迁移后的新 API 基址；老包指 CDN 域名、新包指新源站是常见形态。
4. **对比接口集合**：`grep -oE '/api/[A-Za-z0-9_/.-]+'` 与 APK 版做 `comm`。包更大不等于功能更多——两个包可能字节级同代码（同 118 个接口），只有差集才是新面。
5. **新基址不可达是常态，不要当成失败。** 国内新机常见：80 回 ISP「域名未备案」页（按域名拦，不是服务器挂）；非标端口只放行国内移动流量，境外直连 / 国内 HTTP 代理 / CN SOCKS5 全 502 或超时。处理：记下 IP:端口与域名，挂一个 5 分钟间隔的端口监视脚本，开放即自动拉 `/api/index/get_setting`；新域名在公共 DNS 与 114/223 各查一遍（GeoDNS 可能只对国内解析，NXDOMAIN ≠ 域名没注册）。

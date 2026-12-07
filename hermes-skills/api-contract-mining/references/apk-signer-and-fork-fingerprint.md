# APK 签名证书与客户端家族指纹（运营方 / 供应商定位）

## 1. 签名证书：最快的一行身份

```bash
for f in $(unzip -l app.apk | grep -oE 'META-INF/[^ ]+\.(RSA|DSA|EC)' | head -3); do
  unzip -p app.apk "$f" | openssl pkcs7 -inform DER -print_certs -text -noout
done
```

看 Subject/Issuer 的 `C/ST/L/O/OU/CN`、Not Before/After、Serial Number。

- `O=np, OU=np, CN=np` + 超长有效期（如 2021→3020）+ 中文省市：模板/复用 keystore，不能直接定位公司；但 `L=` 给出开发者城市，证书 SHA-256 可用于反查同签名 App。
- 真实公司名/国家（如 `C=IN, O=<vendor>`）：白标/成品壳供应商，直接给出供应链。
- 同一开发者的多个 App 常复用同一证书；证书是跨 App 归因最稳的锚点。
- 自签名证书的 Serial 与有效期也可作为「同一次打包批次」的辅助指纹。

## 2. Telegram 魔改客户端识别

命中任意两条即可判：

- `assets/*_attheme`（TG 主题格式）、`assets/emoji/v14_emoji*`、`assets/app/login_bg_video.mp4`
- `lib/arm64-v8a/libtmessages*.so`、`libclientcore.so`，包名 `com.<vendor>.messenger`
- 反编译后 `BuildVars.java`：`APP_ID` / `APP_HASH`、`COMPANY_TAG`、`ENABLE_SUPPORT_SIGN_UP_INVITE_CODE`、`WALLET_ENABLE`
- `dotDomain` / `dotHost` / `dotKey` / `dotIv`：这是 **DoH（DNS over HTTPS）** 配置，不是 TG 服务器地址
- `libDingRtc` / `libNetHTProtect` / `libhtpcrash`：钉钉 RTC + 加固/防调试

判定真 TG 还是私服：

- 反编译 `tgnet` / `Datacenter`，grep 官方 DC 段 `149.154.` / `91.108.`；存在即连**真 Telegram**（DoH 只是翻墙），群/频道在真 TG 上，运营方只是发了一个客户端。
- 官方 DC 被替换成自有 IP/域名才是私服；此时 APK 里的 DC 地址就是服务器入口。

运营含义：

- 真 TG 客户端：`APP_ID` 读不到别人消息；价值在**邀请码/默认群**——用邀请码注册的新号能看到运营方拉人的群，是社工入口。
- 私服：DC 地址 + `APP_ID/HASH` 可直接连服务器，优先看注册/登录接口与后台。

## 3. 客户端配置里的线路 / 上传域名

`BuildVars` 或远程 `getConfig` 里常见 `DOMAIN`（线路主域）、`OSS_URL`、`DNS_DOMAINS`、`UP_URL`、BB/CB shield 密钥。

- 线路域名多挂阿里云 GeoDNS，只对大陆解析；`dig @192.0.2.5` 仍无 A 就是死种子，不要反复扫。
- 上传域名（如 `up.<brand>.org`）常是后台专用、按来源 IP 白名单；伪造 Referer/Origin 无效，别在这上面耗。
- `getConfig` 里的 `popup_ad_background` 等字段可能直接写后台内网地址（`http://<panel-host>:8888/upload/...`），可作为后台端口/路径的确认证据。

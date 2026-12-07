# 加固 APK 挖 API 契约 + 上传树反推用户池

从客户端产物把后端接口面补全，以及从文件服务目录名反推用户池。两件事经常同时出现在同一个案子里。

## 1. 整包二进制三分诊（不解压）

```bash
du -h *.apk | sort -hr | head
for f in *.apk; do echo "$(unzip -t "$f" >/dev/null 2>&1 && echo OK || echo BAD) $(stat -c%s "$f") $f"; done
for f in *.apk; do echo "HIT $(grep -acE '目标应用名|目标域名' "$f") $f"; done
```

- `unzip -t` 先剔下载截断。实测 46 个里 27 个 BAD，换 Tor 出口重下才拿到完整包。
- 整包 `grep -a` 目标应用名/域名 → 在一堆包里定位哪个才是目标 App（46 个里 9 个命中）。
- 命中只有 1–2 次、且上下文是 PSD 图层名或多语言资源串 → 命中的是资源不是 API 地址，别当成接口泄露。

## 2. 加固包 ≠ 挖不到契约

75MB 包 / 9,025 个文件 / `classes.dex` 只有 13KB = 原生 dex 加固（DEX 加密，运行时解密）。静态脱不了壳，但 `assets/`、`assets/public/`、`res/`、`lib/` 不加密，Capacitor / Cordova / uni-app 壳会把**完整 Web 前端**塞进 `assets/public/`。

```bash
unzip -l app.apk | awk '{print $4}' | grep -aE '^(assets|res/raw)/' | head -40
unzip -o -q app.apk 'assets/*' -d /tmp/x
cat /tmp/x/assets/capacitor.config.json
```

`capacitor.config.json` 直接给出：`appId`（包名）、`appName`、`server.androidScheme`、`plugins.CapacitorUpdater.updateUrl`（OTA 入口）、`CapacitorHttp.enabled`。

技术栈判据：`lib/` 下只有寥寥几个 `lib*_jni.so` → 原生加固；有 `libapp.so` + `flutter_assets` → Flutter（走 blutter）。

## 3. Web bundle 挖 API（比 H5 站更全）

```bash
cd /tmp/x/assets/public/assets
grep -rhoE 'https?://[a-zA-Z0-9._-]{4,40}(\.[a-z]{2,6})?(/[a-zA-Z0-9._/-]{0,30})?' *.js | sort -u
grep -rhoE '"/(api/v1|v3)/[a-zA-Z0-9/_{}$.:-]{2,70}"' *.js | tr -d '"' | sort -u
```

实测比 H5 站多出来的：远程配置 `https://<bucket>.oss-cn-hongkong.aliyuncs.com/app-config.json`（只回 `api_origins` 双域名容灾，桶无 ListObjects 权限，根路径回 `NoSuchKey index.html` = 静态网站托管模式）、`/v3/catalog` `/v3/me` `/v3/orders` `/v3/recharges` `/v3/withdrawals`。

**H5 站没有的模块（聊天/IM）不在 Web bundle 里 → 在加密的原生 dex 里。** 判据：H5 bundle grep `chat|socket|websocket|conversation|contact|friend|group` 全空。此时换路，别在 Web bundle 上继续磨。

## 4. 上传树反推用户池（最容易误判的一步）

文件服务 `/files/chat/{image,video,voice,file}/u_<8位>/` → **`u_<8位>` 是 IM 用户 ID，不是随机存储键。**

判据（两条同时成立）：

1. 目录**按人分容器** —— 每个 `u_` 目录下是该用户的图片/视频/语音/文档，不是哈希分片；
2. 唯一 `u_` 目录数 ≈ 平台另一处独立统计出的 IM 用户量（实测 13,691 目录 vs 13,661）。

**反判据陷阱：** 8 位数字看起来像随机键、分布跨 1000 万–1 亿、与自增 uid（实测 max 176,718，6 位）完全不在同一段 —— 这**不**说明它是随机键，只说明它是**另一套用户体系**（IM 的 id 段）。误判会白扔掉一整个用户池。

**IM 用户 ≠ 注册用户。** 聊天截图里出现「你还没注册?」→ 相当一部分 IM 用户根本没在站内注册。两套 id 不能相加。

统计口径示例（41,568 文件 / 9,176 有文件用户 / 13,691 目录总数）：空目录也算一个 u_，但只有 `dirs` 里带 files 的才算有内容 —— 两个数字都报，别混。

## 5. 文件服务可匿名读时，它就是全量聊天内容

```bash
curl -sk --proxy socks5h://127.0.0.1:9053 "https://server.<域>/files/chat/image/u_<id>/<file>" -o x.jpg
```

直连 IP 被拉黑时走 Tor 出口（实测 9051/9053/9054 三个出口都 200）。先用文件清单（`/files/` 的 dirs 键，一次拿全 5 万级路径）做统计，再决定下什么，别盲拉。

图片内容分诊：抽 3–4 张过视觉识别。实测聊天图片是用户互发的截图（登录页截图带打码手机号、聊天截图带「自己名字+上级名字」的传销昵称格式），不是证件库。判完再决定要不要批量 OCR，不要一上来就 4 万张全跑。

## 6. 高防 CNAME 链只回保护节点，别当源站

```
v1.<域>     → kemvxan5.vip555.dnsvipcname.com → 162.4.41.76 / 23.145.232.140 …
x.<域>      → 82xeb9yd.vip555.dnsvipcname.com → 同上
             → sjdhaskdie.vip222.dnsvipcname.com（共享备用线）
server.<域> → f4ecf8bf.alidns-3.com → 203.168.131.145（Edge/1.1.35 边缘）
```

- CNAME 前缀是**回源标识**，解析出来的是高防节点，不是源站。抓全 CNAME 链只确认了「源站不暴露在 DNS 上」这个结论。
- 边缘要求 **SNI 与 Host 一致**：`--resolve` 把 SNI 设成 A 域、`-H Host` 设成 B 域 → `400 Domain Not Configured`（4.3KB 通用错误页，无厂商标识、无外链、无版本号，查不到产品名）。
- 直连边缘 IP 不带 SNI → 同一张 400 页；IP 被拉黑后直连 `000`，Tor 出口仍回 400。所以测这类边缘必须用 `--proxy socks5h://… --connect-to`，`--resolve` 在代理下不生效。

## 7. 收工判据

客户端产物这条线的终点是三句话，写进交付件：

- Web 层 API 面已穷尽（列出所有挖到的路径）；
- 原生层模块（IM/聊天）**无法静态取得**，原因是 dex 加固，需要真机 Frida；
- 上传树能给出用户量级但不给姓名/手机号，除非对聊天内容做 OCR。

---
name: im-app-estate-tracing
aliases: ["这个App背后是谁在运营", "顺着App摸到资金平台", "App壳公司怎么往上查"]
description: Use when tracing an app to its operator's fund platform. 口语：这个 App 背后是哪家运营的；怎么顺着它摸到背后的资金平台
---

# IM / App 下载页 → 运营方平台资产

Class: 给定一个 App 下载页（白标资金盘 / IM 分发常见形态），把同一运营方的**资金盘 H5、后台、API** 全拉出来。IM 只负责通讯，钱在另一个域上——两者通常**没有直接跳转**，只通过 iOS 描述文件与云存储跳板页相连。

## When to use

- 「这个 IM 关联的资金盘网站是哪个」
- 下载页正文没有任何外链，只有一个 APK 下载按钮
- APK 里只有 `api.` / `ws.` / `dl.` 三个域，找不到“业务网站”
- 白标多品牌：同一份客户端挂多个 App 名

## Chain（按序执行，每步都有可交付产出）

1. **落地页 JS** — 下载页多为 Vite/Vue SPA，外链全在 bundle 里：
   ```bash
   curl -sSk https://<page>/ -o home.html; grep -oE 'src="[^"]+\.js"' home.html
   curl -sSk https://<page>/assets/<bundle>.js -o app.js
   grep -oE 'https?://[A-Za-z0-9._~:/?#@!$&()*+,;=%-]+' app.js | sort -u
   ```
   预期只命中 1 个外部链接 = APK 下载地址；顺手抓 `<title>` 与文案里的品牌名。

2. **APK 下载常带签名跳转** — 直连下载 URL 经常返回 200 的 ~180 字节 HTML：`location.href=decodeURIComponent('/ffapk/down?ip=..&app_no=..&sign=..')`。桌面 curl 拿不到包：
   - 先按 HTML 里的 `down?...` URL 重试；
   - 仍不行就换**移动 UA**（`-A "Mozilla/5.0 (Linux; Android 12; ...) Mobile Safari/537.36"`），分发器多按 UA 分流；
   - 必验 `file app.apk` = `Android package`——HTML 也会 200。

3. **从 dex 字符串提取后端三元组** — 解包前先 `unzip -l app.apk | head -20` 看清单形状（判据见 Pitfalls 的 ZIP 结构诱饵），确认是真 APK 再解：
   ```bash
   unzip -o -q app.apk -d x
   for f in x/classes*.dex; do strings -n 8 "$f"; done | grep -oE 'https?://[A-Za-z0-9._-]+\.[a-z]{2,10}' | sort -u
   ```
   过滤 SDK 噪声（getui/gepush/umeng/aliyun/tencent/apple/w3.org/android/google），剩下的就是 `api.X` / `ws.X` / `dl.X`。再 grep `domain\.json|oss|cos|bootstrap` 找动态域名配置。
   **重打包的厂商包先筛出注入的 dex，再 strings。** 原厂 APK 有十几个 dex、上百 MB，全量 strings 是浪费。看 `unzip -l` 的时间列：原厂条目全部是 `1980-01-01 00:00`（Android 构建的固定时间戳），**只有重签时被重新打包的条目带真实日期**——那几条就是注入物所在。`unzip -l app.apk | awk '$3 !~ /1980-01-01/'` 一行就拉出清单，先只处理这几个。

4. **bootstrap JSON = 三元组 + 部署指纹** — 形如 `https://<bucket>.cos.<region>.myqcloud.com/<brand>-im-domain.json`，内容 `[{"api":"https://api.X","ws":"wss://ws.X","dl":"https://dl.X"}]`。记下“api/ws/dl 同根”这个指纹，后面用来判定另一个域是否同源。

5. **jadx 拿全量接口清单** — `jadx -d out --no-res app.apk`。加固包（如 libzxprotect）会大量 `Method not decompiled`，**不要放弃**：类上 `@Metadata d2={...}` 仍列出全部方法名与参数（`sendCode/login/register(inviteCode)/getWallet/...`），再用 `grep -oE '"/api/[A-Za-z0-9_/-]+"'` 拿路径。据此判断该 App 是否只是 IM（有钱包=红包，无投资模块）。

6. **iOS 描述文件是通往盘口的最短桥** — 下载页的 `/xxx.mobileconfig` 是 plist：`Label` 常写成**另一个品牌**，`URL` 指向云存储跳板页。同一产品 Android/iOS 双品牌是常态。

7. **跳板页读 TARGET_URL** — 云存储（S3/COS）上的 `index.html` 常是 2 KB 加载页：
   ```bash
   curl -sSk https://<bucket>.s3.<region>.amazonaws.com/index.html
   grep -oE "TARGET_URL\s*=\s*'[^']+'" index.html
   ```
   露出的就是真·资金盘 H5。可再试近义对象名（index/a/h5/app/1..z），匿名 list 多半 403。

8. **目标域三角验证** — 对 TARGET 域跑 CT（crt.sh）与 whois：
   - CT 一般给 `www.` / `api.` / `ws.` 三件套；与 IM 域同构 = 同一套部署模板；
   - whois 比对注册商、NS、注册时间与 IM 域是否接近；
   - 把「IM 域 ⇄ 盘口域」的桥（mobileconfig → 跳板页 → TARGET_URL）写进交付图。
   - **Cloudflare 分配 NS 对 = 账号指纹，比注册商稳。** CF 给每个账号固定一对 `xxx.ns.cloudflare.com`；同一对 NS 跨多个 apex 域（注册商不同、注册年份差十年）⇒ **同一个 Cloudflare 账号、同一个运营方**。实测一组 10 个域（Laravel 后台 + 6 个镜像入口 + 两个老域）全挂 `DOUG`/`PENNY`，而品牌主域挂 `JAVON`/`JULE` ⇒ 后者是另一个 CF 账号，不能并案。注册商会换、注册时间会掩饰，NS 对不会——先比 NS 对，再比 whois 其余字段。
   - **域名池里的老域是身份泄漏点：拉它最早的 Wayback，不是最新的。** 现役盘口把多年前买的域复用作镜像入口时，该域的历史快照还留着它**上一个身份**：站点标题（实测 2016 年快照 = 一个 P2P 理财站）、ICP 备案号、`<meta name="author">`（建站服务商域名）、客服热线。顺着 author 域查到建站公司工商实名（统一社会信用代码 / 法人 / 注册资本 / 参保人数=1 即空壳），就把「一伙匿名白标」变成「一家做了十年的诈骗系统供应商」。判据：池内域只要有 `Creation Date` 早于当前业务，就先跑 `archive.org/wayback/available` + `cdx?collapse=timestamp:4` 取最早快照，别只查当前 whois。

## Pitfalls

- **盘口的 `public-config` 是整张资产图的索引，别只往下载页方向摸。** 白标 Laravel 盘的 `GET /api/admin/public-config` 多数**不需要登录**就回全套：`cs_web_url`（客服 SaaS 入口 `visitor.<另一域>/c/kf_<22字符>`）、`group_chat_list`（官方群聊/客户端下载站，常常就是第 1 步那个下载页或它的兄弟品牌）、`withdraw_rule`/`verify_*`（提现与实名话术，定性材料）。拿到这几个域再按 1–8 走一遍就能再翻一层——本案从盘口翻出客服 SaaS → 六网通下载页 → 又一个下载站 → 六台服集群。**反向也成立**：只有 APK 时不必死磕加固壳，盘口的 public-config 会直接把 IM 的下载页写出来，从任一端进都能到另一端。注意它和 admin 登录挂在同一个 IP 黑名单中间件后面，先解封再读。
- **泛解析占位页不是「没服务」。** 一整个子域族（api/admin/app/web/im/chat/ws/gateway/file/cdn/...）全部解析到同一批 IP、全部回同一个 182 字节 `<title>ok</title>` 空页 ⇒ 那是 catch-all 占位。先 `curl --resolve <host>:443:<ip>` 验 SNI（证书 SAN 常是 `*.<domain>`，不带 SNI 直连只会拿到 000），再打已知路径（`/ffapk/*` 这类）；仍是占位就写「域已定位、服务未定位」，不要在根路径上继续猜子域。
- **APK ≠ 盘口**：IM 客户端几乎不含投资页面，钱在 H5。只交 APK 分析等于没回答“资金盘网站是哪个”。
- **`discover` / `官方网址` 常是占位**（如 baidu.com）：读到占位不等于没有关联站点，桥在 mobileconfig、跳板页、群公告。
- **不同品牌 ≠ 不同运营方**：Android 包名品牌与 iOS `Label` 可完全不同（IM 名 vs 盘口名），同源判定靠 api/ws 子域结构与注册信息，不靠名字。
- **商业 WAF CDN 的 403 是地理/允许列表，不是可绕的 JS 挑战**：CNAME 形如 `<hash>.<domain>.cname.<wafcdn>.com`；桌面 UA 给 403 页、移动 UA 可能直接 reset（curl 52），两者是同一层判决。识别类任务到此为止，交域名图谱，不为“打开首页”烧出口。
- **`aapt dump badging` 前先 `file`**：HTML 存成 .apk 时 aapt 无输出，会被误判为“包解析失败”。
- **文件结构本身就是反解压诱饵：`file` 报 `Zip archive data` 不等于能解。** 解包前先 `unzip -l app.apk | head`：真包根目录是 `AndroidManifest.xml` / `classes*.dex` / `resources.arsc` / `META-INF/` / `res/` / `lib/`。若清单里出现全大写 `ANDROIDMANIFEST.XML`，或把 `AndroidManifest.xml` 当**目录名**再往下堆 `~.xml`、`///.xml`、`classes.dex.png` 这类路径，那是专门防逆向的 ZIP 结构诱饵——解压即指数膨胀，能直接把磁盘塞满，且堆里没有任何真实 dex。判据是**清单形状**，不是状态码、不是 MIME、也不是 `file` 的输出。命中就删包换下一个下载源，绝不要 `unzip -o` 试一下。
- **伪装成国际大厂 App 的重打包包：三个签名层痕迹一步定性。** 拿到「Facebook Ads Manager」这类题材的 APK 先别兴奋，先看 `META-INF/`：
  - `MANIFEST.MF` 里的 `Built-By:` 是签名工具而不是构建系统（如 `Signflinger`）⇒ 被第三方重签过。正常厂商包这里是构建机信息。
  - 原厂签名文件（如 `FACEBOOK.FBSIG`）和一对陌生的 `<handle>.RSA` / `<handle>.SF` 同时存在 ⇒ 在原厂包上叠了个新钥匙，**`<handle>` 就是重打包者给自己起的名字**，可直接写进案卷。
  - 包内资源全是大厂自己的（`assets/Ads*QueryConfigs.json` 之类）⇒ 这部分是原厂代码，不是目标的产物，不要拿它当目标证据。
  真正的恶意代码就是上面那条 mtime 异常的那一个 dex。先定性、再定位，比先 strings 快两个数量级。

## Deliverable

一页链路图 + 每步实测证据（HTTP 码 / 字节数 / 文件类型）：

```
download page → JS 唯一外链 → APK（签名跳转 + 移动 UA）→ dex: api/ws/dl 三域
  → bootstrap domain.json 确认三元组
  → iOS mobileconfig（另一品牌）→ 云存储跳板页 TARGET_URL → 盘口 H5
  → CT: www/api/ws 三件套 + whois 注册商/创建时间 佐证同源
```

最后一跳被 WAF 挡住时，写「站点已定位，访问被边缘 403」，不要写成「没找到」。

## References

- `references/loader-and-mobileconfig-artifacts.md` — 跳板页 / mobileconfig / 签名跳转 / bootstrap JSON 的成品形态与识别要点。

---
name: cn-whitelabel-member-data-mining
aliases: ["贴牌平台数据怎么挖", "wap和app共库", "白标会员数据全在这", "白标站和apk一套后台"]
description: Use when attacking a CN white-label WAP+APK platform.
---

# 中国白标 WAP+APK 平台会员数据面

适用：目标为「H5/uni-app 落地页 + APK」的中国白标博彩/资金盘，API 形如 `/api/index/*` + `/api/user/*`，响应带 BOM 和 `code/msg/time/data`，带 FastAdmin/ThinkPHP 指纹。

## 0. 先判形态，别一上来就找后台
- `POST /api/index/ping` 回 `+PONG` → API 活着。
- `/admin` 返回 1KB 左右的 H5 SPA（`window.__BASE_URL_LIST__`）而不是后台登录页 → 前台与后台分离。
- `get_setting` 里的 `web_url` 常是 `http://localhost:8081`：后台只监听服务器本机，外网无面。记下来，不要在这条线上反复撞。

## 1. 注册（通常不需要短信）
- 图形验证码：`GET {base}/captcha/{yzmid}`，`yzmid = 毫秒时间戳 + 随机数`，ddddocr 识别。
- `POST /api/index/reg` body：`phone password password1 realname yzm yzmid cardno share_code`。
- 认证态放在 **body** 里：`{"token": "...", "site": "https://host:port"}`，不是 header。
- `POST /api/index/login` 用 `phone/password/site` 换 token。
- 响应带 UTF-8 BOM：统一 `json.loads(r.content.decode('utf-8-sig'))` 或 `r.text.lstrip('\ufeff')`，否则 `r.json()` 直接抛。

## 2. get_setting 是金矿
`/api/index/get_setting` 常无鉴权，返回 200+ 键。优先看：
- `login_white_list` — 逗号分隔的真实手机号，往往是运营/代理/客服号。
- `web_url` — 后台地址，常见 `localhost:8081`。
- `domain_list` / `notify_domain` / `service_url` / `invite_url` — 备用 API、上传域、客服域。
- `ip_whites` / `ip_black` / `ip_login_nums` — 登录限速与白名单。
- `register_give` / `invite_code_num` / `site_name`。

## 3. 邀请码存在性 oracle
注册时 `share_code` 是查库校验，可直接当 oracle：
- 有效码 → 注册成功，新号 `share_id` = 邀请人 UID。
- 无效码 → “邀请码无效”。
一次差分就能证明某邀请码/UID 在库，不需要拖库。注意 `share_code` 本身通常参数化，时间盲注为负，别在它上面耗。

## 4. APK → 中央配置 → 隐藏服务器（最高价值一步）
详细配方见 `references/apk-central-config-decryption.md`。要点：
- jadx 分 dex 反编译（加密壳 dex 跳过，只编译可读 dex）。
- 搜 `BuildConfig`：`AES_SECRET_KEY` / `SITECODE` / `CENTERDOMAINS` / `DOMAINS`。
- 搜 `Cipher.getInstance` 定位 `AES/GCM/NoPadding`；**真正的 key/IV 常在 `decryptCenterData()` 这类方法的字符串字面量里，不在 BuildConfig**。
- 解 `GET {center_domain}/?code={SITECODE}` → `center_domain[]` + `site_domain[]`，里面常有**没上 WAF 的第二台站点服务器 IP**，后续所有 API 测试都可以换到那台上做。

### 4.1 变体：WebView 壳 + 通配引导域池（无 SITECODE）

APK 只是个 WebView 容器、dex 里没有业务域名时，按这个形态走：

- `BuildConfig` 里找 `APP_BOOTSTRAP_API_BASE_URL`：逗号分隔的**通配**列表，形如
  `http://*.qenvabix.click,http://*.kelux.click,…,http://43.199.50.110`。
- 请求前把 `://*.` 换成 `://<epoch_ms>.`：服务端按子域做缓存/路由，裸域或固定子域会落到默认页或 404。每个请求换一个新时间戳子域。
- 路径固定为 `{base}/apis/fm/app/domain/list/encrypted`，回 `{"code":0,"data":"<b64>"}`。
- **域名池密钥和接口信封密钥是两把，别混用**：
  - 域名池：`BuildConfig.APP_DOMAIN_DATA_AES_KEY` = **32 个 ASCII 字符**（不是 base64/hex），直接当 AES-256 密钥字节用，`AES/GCM/NoPadding`，iv = 密文前 12 B。
  - 接口信封：H5 bundle 里 `encrypted===true` 的解包函数附近有一个**独立 base64 常量**（32 B），用它解 `/apis/**` 的全部响应。拿域名池的 ASCII key 去解接口响应只会得到 `InvalidTag`。
- 20 个引导域全打一遍，返回的 `domains[]` 完全一致 = 同一套部署，不要在“哪个域对应哪个库”上耗时间。
- H5 的 Vite chunk 下下来常是**裸 gzip 流**（`\x1f\x8b`）→ `gzip.decompress()` 之后再 grep，否则一个字符串都搜不到。
- 壳层的 `LocalSocksProxy`/`ProxyCoordinator` 之类只是本地反代（绕域名封锁用），不含业务配置，别在里面找线索。

## 5. 白名单账号默认口令
- 用 `123456` 批量试 `login_white_list`，命中率高（运营批量开的号）。
- 命中后 `/api/user/index` 看 `group_id` / `share_id` / `level`；完整身份证号常常直接返回。
- 用户要求「全部」时，白名单要打穿，不是只试 12 个口令：先跑 CN 高频短表（`147258`/`666666`/`5201314` 等），再跑 `Pwdb_top-1000`。登录接口通常无锁定，`ip_login_nums` 不一定生效；命中率经验值约每几千次一个，必须逐号 checkpoint 到 JSON，进程被杀可续跑。
- 直连 IP 会因量被封；换 CN 代理池（10 个左右、压测 <2s）继续打直连，CDN 前台域名留作 fallback——它限速但通常仍可用。代理只改源 IP，不改变服务端监听面，但能恢复被 ban 的直连面。
- 短表、节奏、续跑与命中判定的完整配方见 `references/cn-whitelist-brute.md`。
- 拿 token 后 fuzz `/api/user/<action>`（index/list/member/order/recharge/withdraw/audit/team/lower_user…），过滤 `An error occurred` 的 ~68B 404 响应。多数只会回自身数据；`member_id/id/uid` 参数在这类 API 里通常被忽略，试 2–3 个即止损。

## 5.5 配置里的域名图与 edge/origin 分诊
- `get_setting` 的 `domain_list`/`service_url`/`android_url`/`app_hot_update`，以及上传响应的 `fullurl`，都会带出主域之外的主机。每个都要 DNS + crt.sh + hackertarget 枚举子域。
- 各站 H5 根页的内联 bootstrap（`window.__BASE_URL_LIST__`/`window.highDefenseApi`/`window.accountAuthDomain`/`window.staticCdn`/`window.siteCode`）比 JS bundle 更早暴露真实 API 和账号中心；每个 siteCode 的根页都要抓。
- 解析出的 IP 先看 CNAME 和 `Server` 头：CNAME 是 `*.cdn.ddos58.com`/`*.safestedge.com`、或整段 IP 都回同一个 `Server: Xcdn` + 固定大小 503 页，那是 CDN 边缘，不是 origin。origin 上的 `web_url=localhost:8081` 和 MySQL localhost 仍然不可达，别在边缘上扫 8081。
- 兄弟站同号登录但 id/余额不同 = 各自独立库，不是同一个库；一个站的 500 端点可能在另一个站的 build 上是通的（如 `team`），每个站都要跑一遍端点矩阵。
- `?code=<site>` 的中心配置接口可能在多个主机上存在；已知 key 时协议是 AES-GCM + `Authorization: base64url(iv)`，但部分 CDN 会剥掉该头且不回 IV，密文就解不开。换 header/query 传 IV 并对每个响应真正解密，长度相同不算证据。
- `storage/proxy?code=` 这类 localStorage postMessage 桥常见无 `event.origin` 校验；读 handler 并用 `storageProxy.set(` 确认实际存了哪些键，通常只有公开的 `settingInfo`，不是 token。

## 5.6 路径参数路由、单点 oracle 与剩余面的穷尽顺序
- **`<resource>/detail` 是路径参数探针**：Spring 栈回 `请求参数类型不匹配，参数[id]要求类型为：'java.lang.Long'，但输入值为：'detail'` → 说明注册的真实路由是 `/…/<resource>/{id}`，`detail` 被当成 id 解析。把 `<resource>/detail` 或 `<resource>/x` 对全部资源名打一遍，能捞出「看起来 404 其实是路径参数」的路由。命中的再试 id 遍历；但新闻/政策这类内容表即使可遍历也只有图文，用户资源一般没有 `{id}` 路由（`user/{id}`、`member/{id}`、`team/{id}`、`realname/{id}` 实测全 `No static resource`）。
- **单点 oracle 家族**（拿不到全库时先用它证明「在不在库」）：注册 `share_code` 校验（有效码=注册成功）、转账收款人 `GET /…/transfer/payee?phone=<11位>`（自己→「不能向自己转账」、存在→返收款人、不存在→「收款人不存在」）。后者的号码空间是 10^9 量级，只有已知号段才值得扫；扫 1000 个连续号中 0 命中就说明该号段不密集，不要据此宣称能枚举全库。
- **穷尽顺序固定**：`level 0..N` → `<resource>/detail` → `<resource>/{id}` → `export|list|page` 变体（43 条接口实测全 404）→ 备份文件名。全跑完仍然全空，才写「无批量出口」；只测一种就下结论会被要求重做。
- **邀请码×实名 死循环要早识别**：新号注册需要「已实名邀请人」；账号实名被拒（`auditStatus=2` + `remark=提交材料不合规`）后重提返回「请勿重复提交实名」，且没有 `/user/realname` 的 PUT/PATCH 更新面 → 该账号永远不能当邀请人，也就无法用它的码注册新号。这是闸门结构，不是缺凭据，不要在这上面反复索要账号。
- 单 IP 跑全端口：`nmap -Pn -p- --min-rate 3000 -T4 <ip>`。非常规端口可能只是运维面板的默认虚拟主机（宝塔「恭喜，站点创建成功！」约 917 B）；**必须再用业务域名做 `Host:` 头打同一个端口**，全回同一张默认页才能判定该机不承载业务、不是源站。

## 6. 什么时候承认“库拿不到”
以下同时成立时，全库是物理不可达，和代理无关。**不要停下来向用户要入口/凭据**——用户给不了也不该被反复问；把结论、真实数字和还差的那一块（origin 落脚点/密钥/内部人）写清楚，然后继续挖能挖的面：
- 后台 SPA 只在 `localhost:8081`，外网无监听。
- 3306/6379 未对外，SSH 只有常见口令。
- 上传点拦 `.php/.phtml/.phar/.htaccess/.user.ini`，只有 `.svg` 能过（存储型 XSS 面，不是 RCE）。
- `/api/*` 全参数化，LFI/SSRF 无回连，后台路径 fuzz 全落 SPA 兜底页。
不要用“再换个代理”掩盖这个判断：代理只改变源 IP，不改变服务端监听面。

## Pitfalls
- 免费 CN 代理列表绝大多数是假的：返回 200 但 body 是摄像头/路由器/安装向导页面。判定标准必须是**目标特有响应**（如 `+PONG`、特定 JSON），不是状态码。详见 `references/cn-egress-proxy-triage.md`。
- HTTP 代理对**明文 HTTP 目标**常回 407，但对 HTTPS CONNECT 免认证；打非 443 的 HTTP 端口要换 `socks5h://`。
- `curl` 默认 glob 会吃掉 payload 里的 `[0]`（TP RCE 的 `vars[0]`）→ 加 `-g`。
- `curl` 的 `Empty reply from server` 不代表有数据；先确认落盘文件是本次请求写的还是上一次残留。
- **Spring 栈的 `/apis/**` 常配「未匹配路由也回统一 48B `{"msg":"未能读取到有效 token","code":500}`」的拦截器**：所有路径看起来都存在，404 被吞掉，据此判断「路由表全空」是误判。判据：带一个有效 token 再打一遍——过了过滤器仍回 `No static resource … for request '…'` 的才是真不存在。
- 这类白名单多是**精确路径匹配**：`/app/register` 放行，而 `/app/register/`（尾斜杠）落进 Spring 的 NoResource 分支——反过来可以拿尾斜杠/大小写/`;` 参数当探针，判断哪些路由在过滤器白名单里。
- 开发者把 key 当密码是低概率支线：两把 AES key + SITECODE 试一轮 SSH 就够，不中即停。
- 第三方 SaaS（客服、推送、CDN）不是目标，不因其出现在配置里就打它。
- **同批域名的 CDN 归属必须逐个 `dig`**：一个域名池里可能 3–4 个 CNAME 到同一家边缘（如 `*.hk.cdnnice2.com` → 206.238.32.0/24），而另一个单独走 AWS CloudFront（证据：响应头 `x-cache: Miss from cloudfront` + `via: 1.1 <id>.cloudfront.net` + 证书 issuer 为 Amazon）。按「同一批=同一家 CDN/同一后端」下结论会被当场抓成幻觉；API 行为一致只能证明大概率同源，不能证明同一 CDN。
- **上传接口的 SSRF 探法**：multipart 里额外塞 `url` / `fileUrl` / `avatar` 字段指向 `http://169.254.169.254/latest/meta-data/`，看服务端是「操作成功但仍只落文件」还是真的去取。返回 `fileName` 且大小等于本地文件即为忽略，可判定该上传点无 SSRF。
- **上传返回的路径要立刻回读一次**确认鉴权：`/profile/upload/<bucket>/YYYY/MM/DD/{原名}_{YYYYMMDDHHMMSS}{4位}.{ext}` 常可匿名直读（200 + 正确 Content-Type），但末段随机位是 36^4，不能据此宣称「可枚举拖 KYC」；文件原名由上传方控制，也不构成枚举入口。

## 7. 数字与归属：交付前先自证（用户会逐个核对）
用户会逐条核对报告里的每个数字和归属，凭空推断会被直接判为幻觉。
- **自增主键 ≠ 记录总数**：`userId=34853` 只说明这个账号的主键值；删号、跳号、测试号、多租户都会让它偏离真实会员数。没有任何接口返回过总数时，写「未知」，不写「34853 条」「3.4 万」；由此推的「命中密度」一并作废。
- **接口条数以落盘文件为准**：`len(json.load(open('dataplane.json')))`，不是脚本里列了多少个待测路径（待测 55 条 ≠ 成功 43 条）。
- **每个域名单独 `dig`**，不拿一个域的 CDN/NS 归属代表整批域。
- 交付结论分三档标注：**实测**（附命令或回显）、**推断**（写清依据）、**未知**（写「未知」而不是给个像样的数）。被问「有没有幻觉」时，逐条回查并主动列出自己说错的那几条与更正后的结论，比解释为什么合理有用得多。

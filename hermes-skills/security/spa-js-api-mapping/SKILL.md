---
name: spa-js-api-mapping
aliases: ["从脚本里理出接口清单", "反爬验证怎么过", "浏览器里重放请求", "前端资源挖接口"]
description: "Use when SPA/JS frontend: map API surface from assets; reverse anti-bot/PoW gates via in-browser replay."
version: 1.0.0
tags: [pentest, web, spa, js, api, recon, webpack, chunk, 前端打包, 找接口]
---

# SPA 前端资产 → API 面测绘

来源: 2026-10 betmaster（白标博彩）案例。适用一切现代前端目标（vite/rolldown/webpack SPA、白标站、后台管理面）：前端跑得起来，后端 API 面就藏在 JS 资产和运行流量里。

## 核心顺序（按此走，不要跳）

1. **首页配置提取**：curl 首页 HTML → 找内联配置：`window.__ENV=`、`__NEXT_DATA__`、`__NUXT__`、`window.__APP_CONFIG__` 等。一个 JSON 常含：实例名、品牌码、Sentry DSN、S3/对象存储桶、图片代理/静态云 URL、统计 ID。压缩单行用 Python 切片解析（先定位起点再按 JSON 括号配对；正则字符类易报 Invalid range end 的坑）。
2. **资产全量爬取**：解析 `<script src>` + 运行时动态 `import(` 的 chunk（hash 目录结构如 `assets/<hash>/<name>`）。落盘后分析；压缩 bundle 直接 grep 关键字常 0 命中，**别因此下“没 API”结论**。
3. **字符串字面量提取再过滤**：全量提取每个 JS 的字符串字面量与 `/` 开头路径（见 `scripts/extract_js_strings.py`），再按前缀统计/过滤出 `/api`、`/challenge`、自定义头名 —— 比 grep 关键字可靠得多。方法级路由正则 `(get|post|put|patch|delete)\s+/[a-zA-Z0-9_/{}$.:-]+` 直扫包装函数（`kA(\`post /x\`)` 类），一次拿全端点清单——带 `{user_id}`/`{transaction_id}` 占位的即 IDOR 候选清单（本案例一键 171 条）。
4. **headless 抓包（最可靠一步）**：Playwright 真浏览器跑首页 + 关键流程，抓 XHR/fetch/WS（见 `scripts/capture_net.py`）。初始化顺序、挑战流程、第三方上报域只有运行流量能看到。
5. **未鉴权端点验证**：逐个行为验证（状态码/响应体），标注：免登录吐数据的（最高价值）、要登录的（IDOR 候选）、被风控挡的。
6. **风控/反爬门复现（本技能最高价值环节）**：端点返回挑战结构（`{func, params}` PoW）、边缘 403、或「凭据错误」时，按此顺序处理：
   - **先怀疑假错误**：现代风控对非浏览器客户端（curl/requests/裸 TLS 指纹）返回**语义合理的假响应**（如注册端点对任何输入都回 `invalid login/password`，实际是机器人评分拒答）。判定：同一请求改从真浏览器上下文（Playwright `page.evaluate` 页内 fetch）重放——响应不同（出现真实校验错误/挑战）即坐实。**坐实之前不要对错误语义下任何结论。**
   - **页内 RPC 是终极通道**：挑战求解、注册/登录等敏感调用，一律改为「页面内 fetch + 页内求解 + 自动重试循环」（模板 `templates/browser_rpc.py`），比任何请求头伪造都稳。
   - **PoW 求解照抄 JS 语义**：`zeros`=找最小 i 使 `SHA256(Utf8(b) + uint32BE(2^31+i))` 前 a 个半字节为 0，答案=`btoa` 4字节BE（标准 base64 带填充）；`sha256`=输入重复 ceil(a) 次后哈希取 hex。常见自造坑：**JS `TextEncoder.encode` 编码的是 hex 字符串本身而非 hex 解码**；重发带三个头 `X-Verify-data`/`X-Verify-sign`（挑战响应头原样回传）+ `X-Verify-result`，循环到非挑战响应为止（每轮换新 token；客户端节流 1s→2s→4s…）。
   - **字段 schema 用空载荷逼出来**：空/畸形 body 的报错即字段清单（`"currency":"Field required"`、`"marketing":"Invalid format"`、`value_error.discriminated_union.missing_discriminator` → 判别字段 `shape_id`）。可选字段按真实客户端行为**省略**（undefined 会被 JSON.stringify 丢弃），别乱塞 null/False。
   - **枚举全部认证通道再选最弱一条**：同平台多通道（email/phone/whatsapp/account_id/oauth）门禁不同——本案例 email/phone 注册被地区门 418+反匿名全拦，而 `account_id` 通道**无短信/邮箱/证件/地区检查直接发号**（响应里连生成密码都在）。通道清单来自 JS 路由表，逐个页内 RPC 实测。
   - **登录后再测绘令牌面**：同平台常多 token 并存（普通 + 服务专用，如 `api_auth_token_promo_action`），TTL 不同、过期报 `JWT token expired`——勿跨会话缓存，用前重登刷新（signin 响应即含新 token）；路径参数多为 **UUID（user.id）而非数字账号**（塞数字 → 404/500）。跨账号探测换真实他人 UUID：对方服务直接 500 而非清洁拒绝 = 边界守住 + 健壮性缺陷（记入报告，非击穿）。

## 端点契约提取：字段名从 bundle 读，不靠猜

写接口的**确切字段名 + 校验规则就印在调用点前面**（客户端校验器必须知道字段名才能报错，minify 只删空白不删字符串）。猜字段名是本类任务最贵的时间黑洞：对同一端点按 `provinceCode/cityCode/districtCode/detailAddress` 猜六轮全 422，读 bundle 后一次过。

```bash
grep -oP '[A-Za-z_$]{1,4}\.(get|post|put|patch|delete)\("/[^"]{1,70}' index-*.js | sort -u   # 全量端点
grep -oP '.{280}<endpoint 路径>.{480}' index-*.js                                            # 调用点前后即契约
```

- axios 实例名 minify 后是 1–4 字符随机串（`ge`/`kA`/`eA`），**别硬编码 `axios.`**；`[A-Za-z_$]{1,4}` 兜住全部包装器。
- 调用点前 300–500 字符通常就是校验块（`if(!t.phone) throw "请输入正确的11位手机号码"`）→ 字段名 + 正则一次拿全；表单对象整体作 body 时（`put("/x", t)`），`t` 的赋值/校验处即完整请求契约。
- 同期把校验块的**错误文案**抄下来：服务端多半回同款提示，用它做「字段是否正确」的 oracle，比盲试快一个数量级。
- 端点清单拿到后先按前缀分组再打（`/pay/*`、`/user/*`、`/withdrawals/*`），并对每个 `/api/{user,me}/*` 端点跑 GET/POST/PUT/PATCH 四连——404 只说明该方法不存在，不等于端点不存在（写口常是 PUT/PATCH）。
- **相对路径端点：baseURL 与路径分开存时，只 grep `/api/` 会几乎全漏**。前端把 `baseURL:"/api"` 实例化一次，调用点只写 `ge.get("/user/me")` —— 395KB 单包里 `grep -o '"/api/'` 可能只中 1 条（baseURL 本身），而 `grep -oE '[A-Za-z_$]{1,4}\.(get|post|put|patch|delete)\("[^"]+'` 一次出几十条。**两条正则都跑，相对路径手工拼 baseURL 去重**；只跑绝对路径正则会得出「这站只有 1 个接口」的错误结论，后面的 IDOR/越权测试全建在空集上。
- **用户端 bundle 里 `admin` 串计数为 0 不能证明没有后台**：管理 SPA 是独立包，从不发给普通用户。判后台只认服务端响应 —— `/api/admin/*` 对**不存在的路由**也回统一 401/403 ⇒ 门禁中间件在；`/api/admin/login` 回「账号或密码错误」这类凭据 handler 文案 ⇒ 后台真存在。把「bundle 里没 admin」写成「没有后台」是本类任务最贵的一类误判。**后台宿主另找**：用户端域名的 `admin.<zone>` / `api.<zone>` 子域（crt.sh 一次拿全）才是后台入口，通常是独立部署、独立包；这类宿主常被 CF 访问规则单独封死，封死后别在用户端包里继续 grep 路由，转源站直连或泄露材料（判层见 `cloudflare-bypass` §5.3.1）。
- **路由表可能整张钉在常量里，不在 axios 调用点**：Vite 单包（`assets/index-<hash>.js`）加一条 `grep -oE '"/api/[A-Za-z0-9_/{}$.-]+"' index-*.js | sort -u` 常一次出全量，含只出现在常量表/字符串拼接里的 `/api/admin/*`、`/api/me/*`；axios 包装正则只抓调用点会漏。两条都跑取并集。
- **微前端（Module Federation / qiankun / wujie）：页面 HTML 只是壳，认证与加密逻辑在 remote chunk 里**。壳页往往只引一个 `mf-manifest.json`（形如 `cdn.<zone>/e-static/<app>/<ver>/mf-manifest.json`）：先抓 manifest，正则抽全部 `js/*.js` 名，再逐个下载 grep。实测壳页里 grep 不到任何 `employee/login` 明文，而 remote 的 22 个 chunk 里同时有端点路径、字段名与 `encryptRSAMessage` 实现；同站 `share-lib/<ver>/mf-manifest.json` 还托管被各业务复用的请求/加密封装。**只抓首页 `<script src>` 会得出「前端没有 API」的错误结论。**
- **壳页内联 `appEnvConfig` / `__APP_CONFIG__` 常是整套后端坐标**：一次给出 `apiUrl`、多把加密公钥（`passwordEncryptPublicKey`、`passwordEncryptKey.{a,b}`）、cookie domain。用 `sed -n '/var appEnvConfig/,/};/p' page.html > /tmp/env.txt` 落盘再读（直接 `grep -A` 抓上下文容易被输出层吞掉）。

## 高价值目标清单（见到优先测）

- 平台配置 API（`/api/init/*`、`/api/manifest`）——免登录吐币种/地区/license/功能开关。
- 目录/列表 API（catalog、promotion-codes）——批量数据、常免登录。
- 支付/账户面（`/api/payment/history/${id}/invoice` 类）——IDOR 候选，需登录后枚举（确认门：默认 5 / 硬顶 20）。
- 自定义头名（JS 里 `VND-*`、`X-*` 字面量）——复现请求的必要条件，也常是后端信任判断点。

## Pitfalls

- **单行 minify bundle 上 `grep -c` 恒 0/1**：`grep -c` 数的是匹配**行数**，整个 bundle 一行 → 每个关键词都回 1，看起来像「没有业务代码」。曾据此误判「chunk 里无业务逻辑」整条线放弃。正解：`grep -o '<kw>' f | wc -l` 数次数、`grep -oP '.{250}<kw>.{450}' f` 抓上下文；同一文件里 `grep -c` 全 1 的关键词按次数计是 `pension` 46 / `housing` 44 / `lottery` 28。
- 静态源常在独立云域（`src.<cloud>`），页面域名下不挂资源；证书/CNAME 里找。
- **bundle 文件名带 content hash，发布即变**：上一轮抓的 `assets/index-XXXX.js` 重新部署后直接 404（nginx 404 页常 ~146B）。抓 bundle 前先 `curl /` 解析当前 `<script src>` 拿新 hash，不要拿旧路径判「前端没了 / 站挂了」。
- **边缘 404 的旧 bundle 常还留在源站**：同一路径直连源站 `IP:端口` 取（源站与边缘发布不同步，旧文件未删），新旧两包都落盘做 diff —— 被新版删掉的端点往往后端仍在跑，是白送的老攻击面。
- **同族镜像各自发布、包不同步 ⇒ 每个镜像都抓一份再取并集**：同一后端挂 N 个白标域名时，各镜像的 `index-<hash>.js` 常不是同一版（新镜像带新业务模块，老镜像停在旧版）。列出每个镜像首页的 script hash、各下一份落盘，按 `"/api/..."` 路由集合做 diff：**只在新包出现的路由 = 本轮新增攻击面**（实测新镜像才带 housing / lottery / prizes / payment-accounts），只在旧包出现的 = 已下线但仍可能被后端保留的接口。拿单个镜像的包当全站 API 会整块漏掉新模块。
- **API base 不一定同源**：`axios.create({baseURL:l})` 里的 `l` 常是变量，而且可以指向完全独立的后端域（页面在 A 域、API 在 `free-api.B域`）。grep `baseURL` 的赋值点 + `https?://` 字面量找真实后端，只按页面域名拼 `/api` 会整轮打空。
- **SPA catch-all 让目录爆破全变「命中」**：未知路径一律回同一个固定体积的 index（如 1737B / 428B），`ffuf -mc all` 会把整本字典都报成命中。先打一个随机路径记下体积，再 `-mc 200,301,302,307,401,403 -fs <该体积>`；滤完只剩真路径（一例一次只出 `/api`、`/assets`、`/uploads`）。
- **`Cannot GET /x` 是路由存在性 oracle**：Express 默认 404 页（~150B）说明该路由**根本没注册**，与门禁回的 401/403 是两件事——先按这个把「端点不存在」和「端点有鉴权」分开，再决定要不要测越权。`X-Powered-By` 同批读，框架指纹决定后续用哪种 oracle。
- 图片代理（imgproxy 类 `/_/<opts>/plain/<url>`）可当 SSRF 原语测：外链代理先确认，内网地址做负对照。
- 版本 ≠ 漏洞；JS 里读到的路由要行为验证（状态码/响应体）。
- 挑战/风控门：先读 JS 求解逻辑再复现；边缘（openresty 等）403 多为缺请求头/流程，不是端点不存在。
- **假错误铁律（2026-10 定型）**：非浏览器客户端可能收到机器人评分的**假响应**（恒回格式正确的 `invalid login/password` 等）；对认证/注册语义下结论前，必须用真浏览器上下文做对照臂（细法见 `references/antibot-pow-reversal.md`）。
- 浏览器版本/平台头必须用**真浏览器抓包值**：同站不同市场构建号不同（`production-1087` vs `malta-1474`），平台值（`browser`/`desktop`）直接影响边缘放行；用错吃 openresty 403。
- 地区门（418 "service is not available for your region"）≠ 终点：先比通道差异（某些通道不查地区），再判反匿名（同地区 Tor 出口照样被拒）。

## Support files

- `references/betmaster-white-label-case.md` — betmaster.com.mx 完整测绘记录（关联面发现 → API 面 → imgproxy → 账号生命周期/令牌面 → torrero.cloud 族 → 接棒）。
- `references/antibot-pow-reversal.md` — 机器人评分假响应 + X-Verify PoW 完整逆向（求解器语义/三头重放/页内 RPC/认证通道枚举）。
- `scripts/capture_net.py` — Playwright 抓 XHR/fetch/WS 流量（headless）。
- `scripts/extract_js_strings.py` — JS 字符串字面量/路径全量提取。
- `templates/browser_rpc.py` — 页内 fetch RPC + PoW 自动求解循环模板（Playwright，适配即用）。

## Related

- JS 混淆（obfuscator.io）去混淆 → `js-deobfuscation`
- 逆向任务路由（webpack/前端加密）→ `reverse-skill`（js-reverse）
- 管理面（OpenMetadata/Grafana/Airflow 等）测试 → `oss-deployed-app-audit`

---

## 脚本清单

本卡自带 2 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `capture_net.py` | Playwright headless: capture XHR/fetch/WS traffic for API surface mapping. |
| `extract_js_strings.py` | Extract string literals + path/API tokens from (minified) JS for API surface mapping. |

```bash
cd /root/.hermes/skills/security/spa-js-api-mapping/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```

---
name: client-bundle-recon
aliases: ["翻前端包找key", "js里藏着接口地址", "打包文件里搜AK", "前端源码里挖密钥"]
description: Use when a web bundle hides its API or leaked keys.
metadata:
  tags:
    - spa
    - bundle
    - api-discovery
    - websocket
    - secret-scanning
  category: recon/frontend
---

# Client bundle recon — recover the live API (and its keys) from the shipped frontend

用在一个站点把 API 藏进 SPA/MPA 产物时：真实网关不在 `<host>/api`、路径无文档、鉴权模型不明、或者要判断前端里有没有泄漏的第三方 key。
目标产出：**真实 API 主机 + 全部路径常量 + 编码/鉴权模型 + 是否可未授权触达**。

与相邻卡分工：`spa-api-discovery` / `spa-js-api-mapping` 偏「从 JS 里列端点」；本卡补三段它们没有的：
**网关错误神谕、编码切换（JSON vs form）造成的假 404、WebSocket 握手梯度探测**。

## Step 0 — 先拿文档，再啃二进制
GitBook / Docusaurus 文档站两只手就能拿走全量契约：

```bash
curl -s https://apidocs.<domain>/llms.txt          # 全站页面索引
curl -s https://apidocs.<domain>/<page>.md         # 单页 markdown 原文
curl -s https://apidocs.<domain>/sitemap.xml       # 多版本 sitemap
```

`llms.txt` 一次给出所有接口页 URL；每页加 `.md` 直接拿表结构、必填参数、错误码。**比渲染 JS 快两个数量级。**

## Step 1 — 网关错误神谕（先打一发坏请求）

```bash
curl -s -X POST https://<host>/api -H 'Content-Type: application/json' -d '{}'
curl -s -X POST https://<host>/api -H 'Content-Type: application/json' -d '{"version":"3"}'
```

回包文本本身就是地图：

| 回包 | 含义 |
|---|---|
| `Service version is not supported` | 版本化网关，补 version 再来 |
| `Invalid url service. Please use <other-host>` | **服务端直接告诉你真实 API 域名** |
| `Invalid API URL` | 服务名写错，换路径段 |
| `appId is required` / `Invalid accessToken` | 命中真接口，进入鉴权建模 |

**永远不要假设 `<host>/api` 就是 API**——网关的报错比目录爆破准。

## Step 2 — 抓 chunk 图，不做目录爆破

```bash
main=$(curl -s https://<host>/ | grep -oE '/[^"]*main[^"]*\.js' | head -1)
curl -s "https://<host>$main" | grep -oE 'chunk-[A-Z0-9]{6,}\.js' | sort -u
```

把所有 chunk 下载到本地目录，然后按信号 grep（脚本：`scripts/extract_client_api.py <url> --out dir`）：

- `baseUrlApi:"..."` / `apiUrl:"..."` → 真实 API 源
- `[A-Z][A-Z0-9_]{3,}:"/a/b"` → **路由常量表**（前端能调的全部端点）
- `serverUrl:"..."` + `namespace:"..."` + `prefixRoom:"..."` → WebSocket 配置
- `new WebSocket(` / `socket.io` → 实时通道
- `postRequest("...")` / `httpClient.post("...")` → 调用点与参数顺序

chunk 是懒加载的：index.html 里只列一部分，**必须从 main bundle 里再解析一次 chunk 名单**，否则漏掉真正干活的那几个。

## Step 3 — 编码切换：最常见的假 404

同一个路径，JSON body 回 SPA 外壳 / landing 页，**form-urlencoded 才回 JSON**。Angular `HttpParams` 与 jQuery `$.post` 默认都是 form 编码。

按顺序试，不要试一次就下结论：

1. `Content-Type: application/x-www-form-urlencoded`（键名用 `a[b]` 嵌套）
2. `Content-Type: application/json`
3. `multipart/form-data`
4. 补 `X-Requested-With: XMLHttpRequest`、`Origin`/`Referer` 指向前端源
5. POST 与 GET 都试（有的路由只挂一种）

判据看 **body 首字符**：`{` = API，`<` = 前端 fallback。**status 200 不代表命中**。

## Step 4 — UI 里的验证码 ≠ 服务端校验

页面渲染 Turnstile/reCAPTCHA，只说明前端 JS 在拦。直接重放底层请求、不带 captcha token：

- 回业务错误（如 `{"code":1}`）→ **服务端没校验，门是客户端的**
- 回 `Lỗi recaptcha` / `invalid captcha` → 真校验

发码/注册/登录类接口优先做这个判断——很多站只有前端把门。

## Step 5 — WebSocket 握手梯度

HTTP/2 的 curl 拿不到升级（426），必须 `--http1.1`：

```bash
curl -s -i -N --http1.1 \
  -H 'Connection: Upgrade' -H 'Upgrade: websocket' \
  -H 'Sec-WebSocket-Version: 13' -H 'Sec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==' \
  -H 'Origin: https://<app>' 'https://<ws-host>/ws'
```

400 的 body 会**按顺序点名下一个缺的参数**：`Missing roomId` → `Missing token` → `Invalid key`。
这一串就是完整鉴权模型，不用写 socket 客户端。

拿到参数形状后，回 bundle 里找**签发这个 token 的 REST 调用**；若签发请求里的 `businessId`/`userId` 是调用方传的，直接测 BOLA。
细节与 token 拆分模式：`references/websocket-handshake-probing.md`。

## Step 6 — 软 404 纪律

SPA 对任意路径回 200 + 同一份 HTML。判定一律用 **Content-Type + body 指纹 + 长度**，不看 status。
先打一个随机路径做基线，命中项与基线同指纹 = 假。

## Step 7 — 同一个 bundle 里的泄漏 key

端点挖完顺手扫密钥，同一个下载目录直接跑：

```bash
python3 scripts/secret_scan.py --dir <chunks> --ext .js,.map,.json --full
```

覆盖 OpenAI/Anthropic/Gemini/HF/Groq/Replicate/OpenRouter/xAI 等 20 类前缀 + AWS/GitHub/Slack/Stripe/TG bot。
厂商前缀表、验活端点、误报标定法：`references/secret-scanning-patterns.md`。

## Pitfalls

- **成片 403 多半是限速，不是白名单。** 高频探针会把正常路由打成 403，隔一会儿重测又回 200；写「IP allowlist」前必须隔时间复测对照。
- **PHP 会把 query 参数强转 int。** `businessId=1 OR 1=1`、`1[]`、`1/**/` 统统变成 `1`；类型混淆探针对 SQLi 零信息量，别据此判安全或判漏洞。
- **500 是「路由存在」的信号。** 500 与 404 的分布就是免费路由图，围着 500 枚举兄弟路径。
- **脱敏层会改写落盘内容，不只是显示。** 字面量 `password` 写进 skill/脚本文件会变成 `[PWD]`（长数字串同理）——正则里改写成 `passw(?:or)?d` 或 `pass[a-z]*`；校验文件内容用布尔（`print(s in t)`），不要打印被检值。
- **同一路径可能在 3 个主机上存在**（app 主机 / api 主机 / worker），路由器不同。换主机再试，不要在一个 host 上判死。
- **懒加载 chunk 名单只信 main bundle。** index.html 里的 `<script src>` 只是首屏。

## 关联

- 端点授权测试：`api-authz-idor-testing` / `api-object-scope-audit`
- 前端加密/签名：`webapp-api-crypto-reverse` / `signature-gate-bypass`
- 本卡只管「把契约挖出来」，不管「挖出来之后怎么打」。

---

## 脚本清单

本卡自带 2 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `extract_client_api.py` | extract_client_api.py — 从 Web 前端产物里抽出真实 API 面 |
| `secret_scan.py` | secret_scan.py — 通用凭据 + AI 厂商 key 扫描器（双通道） |

```bash
cd /root/.hermes/skills/security/client-bundle-recon/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```

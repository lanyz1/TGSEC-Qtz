# GHSA npm 生态 CVSS≥9.0 实测（2026-10-08 ~ 11-07）

> 来源：`scripts/fetch_ghsa_rest.py NPM --since 30d --min-cvss 9.0`，经代理出口实跑，**12 条全部为本机漏洞库与技能卡此前未收录**（`vuln_find` 全 NO，全库 grep 0 命中）。
> 数据口径：GitHub Advisory Database 公开 REST，`severity=critical` 单查 + `severity=high` 单查后合并去重，CVSS 取 `cvss.score`（不是 `cvss_v4`）。

## 全表

| GHSA | CVE | CVSS | 包 | 受影响 | 修复 |
|---|---|---|---|---|---|
| GHSA-ww5h-9m49-7xx4 | CVE-2026-107722 | 9.8 | `fast-jwt` | `>=6.2.0, <=6.2.4` | 6.3.0 |
| GHSA-8r5x-fm3f-whwj | CVE-2026-106446 | 9.8 | `handlebars` | `>=4.0.0, <=4.7.9` | 4.7.10 |
| GHSA-33r5-xmm8-v6x5 | CVE-2026-44267 | 9.8 | `@enspirit/elo` | `<=1.0.0` | 1.0.1 |
| GHSA-7w38-ggh5-v542 | CVE-2026-44266 | 9.8 | `@enspirit/elo` | `<=1.0.0` | 1.0.1 |
| GHSA-4xm8-rg9h-jhq2 | （无 CVE） | 9.8 | `signalk-server` | `>=2.0.0, <2.34.0` | 2.34.0 |
| GHSA-2f48-3555-fpx6 | CVE-2026-110644 | 9.8 | `nodejs-whisper` | `<0.4.0` | 0.4.0 |
| GHSA-6wfj-92cw-88vg | CVE-2026-110634 | 9.8 | `git-diff` | `<2.0.7` | 2.0.7 |
| GHSA-84c9-qqpq-2pq5 | CVE-2026-77366 | 9.9 | `obsidian-tc` | `<1.3.1` | 1.3.1 |
| GHSA-pqh8-4pj7-32xx | CVE-2026-77363 | 9.6 | `obsidian-tc` | `<1.3.1` | 1.3.1 |
| GHSA-qx66-fv34-fjm8 | CVE-2026-102989 | 9.3 | `@tanstack/start-server-core` | `>=1.143.12, <1.169.39` | 1.169.39 |
| GHSA-x34j-47hf-4xg7 | CVE-2026-108261 | 9.3 | `tinacms` | `<=3.13.0` | 3.14.0 |
| GHSA-965c-763c-88jm | CVE-2026-114607 | 9.1 | `better-auth` | `>=1.4.0-beta.18, <1.7.7` | 1.7.7 |

## 两条可直接用于打站的

### 1. fast-jwt：非空白前缀复活 RSA→HS256 混淆（CVE-2026-107722）

`CVE-2026-34950`（6.2.0）在 `src/crypto.js` 的 `performDetectPublicKeyAlgorithms()` 加了 `key.trim()`，但 `trim()` 只剥 ECMAScript 空白字符，而 PEM 检测正则 `/^-----BEGIN(?: (RSA))? PUBLIC KEY-----/` **锚定位置 0**：

```js
function performDetectPublicKeyAlgorithms(key) {
    const trimmedKey = key.trim()                     // ← CVE-2026-34950 补丁
    if (publicKeyPemMatcher.test(trimmedKey)) { ... }  // ← ^ 锚定，前导非空白字节即失配
    // fall-through：当 HMAC secret 用
}
```

**任意非空白前导字节**都让正则失配 → 掉进 HMAC fallback → RSA 公钥被当共享密钥。作者实测通过的 12 种前缀：`# some comment\n`、`U+0000`、`U+0001`、`U+0008`、`U+001B`、`U+007F`、`U+200B`、`U+200D`、`HTTP/1.1 200 OK\r\n\r\n`、PGP wrapper 文本、`.`。只有 `U+FEFF`(BOM) 不成立（trim 会剥掉）。

利用前提与原 CVE 一致：公钥公开可知 + **目标侧加载的 key 带非空白前缀**（DB 列编码损坏 / YAML 内联注释 / 从格式化文档复制）。不是攻击者去改 key。实测 6.2.2：

```js
const key = '# some comment\n' + pem;
const sig = createHmac('sha256', key).update(h + '.' + p).digest('base64url');
createVerifier({ key })(h + '.' + p + '.' + sig);   // { admin: true, sub: 'attacker' }
```

脆弱配置：`createVerifier({ key })` 无 allowlist、`{ key: asyncCallback }`、`{ key, algorithms: ['HS256'] }`（攻击者正好用 HS256 匹配）。
安全配置：`{ key, algorithms: ['RS256'] }`。
→ 打法细节见 `jwt-attacks` 卡同名节。

### 2. handlebars：AST 类型混淆 JS 注入（CVE-2026-106446）

绕过 `CVE-2026-33937`。`compile()` 在把 AST 拼接成 JS 源码时，对节点 `type` 的信任没有二次校验——构造一个 `type` 既能通过编译期白名单、又落到「原样拼接」分支的节点，即可让模板内容变成可执行 JS：

```js
Handlebars.compile('{{#with "a" as |x|}}{{x}}{{/with}}')
// 关键：篡改 AST 节点的 type，使其走 StringLiteral 直拼路径
```

命中条件：服务端把用户输入喂给 `Handlebars.compile()`（而不是 `precompile` 后跑产物），版本 ≤ 4.7.9。
→ 打法细节见 `ssti-server-side-template-injection`。

## 其余 10 条机制摘要（可迁移点）

| GHSA | 机制 | 可迁移到 |
|---|---|---|
| GHSA-33r5 | Elo 编译到 JS 时不过滤 `.constructor`，`({}).constructor.constructor('return this.constructor.constructor(...)')()` 直接拿 `Function` | **任何「DSL/规则引擎 → 生成 JS」的低代码平台**：找 emitter 里对成员访问的白名单 |
| GHSA-7w38 | Elo 编译到 Ruby 时不过滤 `#{...}`，Ruby 插值里可塞反引号；同一份 Elo 源码编译到 JS/Python/SQL 无害 | **多语言代码生成器**：逐 target 检查该语言的「表达式起始符」（Ruby `#{}`、PHP `{$}`、Shell `$()`） |
| GHSA-4xm8 | `allow_readonly=true` 时 resources API 路径穿越读任意 JSON → 读到 JWT 签名 secret → 伪造 admin token → 命令执行 | **任何「只读模式」开关**：只读不等于只读自己目录 |
| GHSA-965c | OAuth `state` 未与会话绑定，可直接当 magic link 兑换登录态 → 登录成任意用户 | OAuth 流程里 `state` 的用途混用 |
| GHSA-pqh8 | HTTP transport 不校验 `Origin`，且无 DNS-rebinding 防护 → 恶意网页 drive-by 打 loopback 上的服务 | 本地 MCP / 桌面助手 / 内网面板 |
| GHSA-84c9 | token 授权粒度只到「用户」不到「vault」，任一 token 可访问所有已配置 vault | 多租户/多工作区的授权粒度 |
| GHSA-qx66 | TanStack Start server-function 响应对未认证请求反射用户输入 | 任何 RSC/server action 框架的未认证端点 |
| GHSA-2f48 | 音频文件路径拼进 shell 命令 | 媒体处理链（ffmpeg/whisper 包装器） |
| GHSA-6wfj | `gitDiff` API 的字符串参数进 shell | 内部工具链的「diff 查看器」 |
| GHSA-x34j | admin preview iframe 从 URL fragment 取 origin 并直接加载 | 任何「预览」功能读 location |

## 复现命令

```bash
# 本机 IP 额度耗尽时换代理
HTTPS_PROXY=http://158.255.212.55:3256 HTTP_PROXY=http://158.255.212.55:3256 \
  python3 scripts/fetch_ghsa_rest.py NPM --since 30d --min-cvss 9.0 --output data/npm_9x.json

# 拉完整 description + patch commit（走 REST 详情）
python3 scripts/fetch_details.py data/npm_9x.json --cwe "94|502|287"
```

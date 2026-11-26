# 案例：abraxas 320 仓增量 + 2 个点名 CVE（2026-11-24）

## 输入

- `https://github.com/abraxas?tab=repositories`（仓库列表）
- `https://www.thehackerwire.com/vulnerability/CVE-2026-135208/`（Kerberos Agent JWT 默认密钥）
- `https://github.com/dinosn/cve-2026-131914-poc`（Idunno.AntiCsrf 反序列化）

主人原话：「吸收蒸馏 要仔阅读查看每一处」。

## 盘点口径

- GitHub API 4 页拉全量：`/users/abraxas/repos?per_page=100&page=1..4` → **320 仓**（上一轮 11-17 是 300）。
- 筛 `pushed_at >= 2026-11-18` → **9 仓**：FastUnlock、php-tzcache-rce、drupal-install-takeover、
  spring-security-elmatcher、fabio-path-acl-bypass、binary-parser-option-injection、
  idunno-anticsrf-deserialization、k8smcp-sse-noauth、chrome-variations-http-seed。
- 9 仓 README 全读；2 个点名 CVE 另读源码与第二份 PoC。

## 读了哪些原文（自证清单）

| 文件 | 规模 |
|---|---|
| dinosn poc.py | 244 行 / 14,093 B（builder、HINTS、CLI 全读） |
| abraxas idunno lab README | 7,361 B |
| k8smcp / chrome / binary-parser / fabio / spring / FastUnlock README | 5.4–8.4 KB 各 |
| kerberos jwt_middleware.go v3.14.1 | 5,030 B |
| kerberos routes.go v3.14.1 | 5,129 B |
| kerberos models/config.go | 12,231 B |
| fix.patch（3.14.3→3.14.4） | 37,326 B |
| TheHackerWire 页面正文 | 5,861 字符 |
| l0lsec 第二份 idunno PoC 头部 | 45 行（含 `RaiseException` 回退与双 gadget） |

阅读法：`execute_code` 分片打印（1.2–1.6 KB/片，`S[path]` 记 offset）；目录名去数字
（`/root/absorb/abx/<slug>/`），否则 `read_file` 路径参数被打码成 `[PWD]` 报 File not found。

## 产出：8 张新卡 + 1 张总卡升版

| 卡 | 来源 | 判档 |
|---|---|---|
| kerberos-agent-jwt-default-key | THW + v3.14.1 源码 + patch | A（伪造脚本 + 端点面 + 提权链） |
| idunno-anticsrf-objectstateformatter-rce | dinosn poc.py + abraxas lab + l0lsec | A（双 PoC + 盲打判据） |
| k8s-mcp-server-sse-noauth | abraxas k8smcp | A（完整 JSON-RPC + 8 写工具） |
| fabio-path-acl-bypass | abraxas fabio | A（4 类变体 + curl） |
| binary-parser-option-injection | abraxas binary-parser | A-（lab 只证写全局标记） |
| chrome-variations-http-seed-fallback | abraxas chrome | B+（签名未绕，lab 用测试开关） |
| spring-elmatcher-spel-injection | abraxas spring | B（类型访问已证，进程执行推断） |
| windows-narrator-lockscreen-bypass | abraxas FastUnlock | A-（最后一步作者未实机演示） |

已有卡核对无缺口：`php-tzcache-rce`、`drupal-install-takeover`（对应 `php-tzcache-uaf-rce`、
`drupal-installer-resume-takeover`）。总卡 `abraxas-labs-cve-corpus` 300→320 仓，新增 11-24 增量表；
`aspnet-viewstate-hunt`、`ai-agent-platform-rce-2026` 加指针；`triggers.json` +8 条口语词。

## 落卡后回源改掉的臆造（写卡时最容易犯）

1. `s3.secretkey` → 实际 `s3.secret_access_key` / `s3.access_key`；
2. k8s 写工具 8 个写成了 11 个（多出 applyManifest / patchResource / scaleResource）；
3. chrome 写了没出处的 Extended Stable 版本号；
4. spring 把「类型访问已证」写成「RCE 已证」。

## 索引与检索

- `arsenal.db`：total **2905** / enabled **705** / disabled 2200 / legacy 1856
- `vuln.db`：entries **22208**
- `skill_find --fast --top 1`：8/8 查询全部 TOP1 命中新卡（kerberos / Idunno / k8s-mcp / fabio /
  spring-elmatcher / chrome-variations / binary-parser / narrator），例：
  `Idunno 隐藏域 /wE ObjectStateFormatter 拿shell` → `idunno-anticsrf-objectstateformatter-rce` score 6180。
- `vuln_find`：135208 → [CARD]；131914 → [POC] 自动拉 6 脚本；59273 → [POC] 1 仓。

## 技术要点（写进新卡的核心值）

- Kerberos Agent <3.14.4：`AGENT_JWT_SECRET` 空 → `TOBECHANGED` HS256；默认口令 root/root；`/ws` 补丁前免鉴权；
  `GET /api/config` 吐 hub_private_key / encryption keys / s3 / dropbox token / rtsp+onvif 口令；`POST /api/config`
  整份覆盖 → hub_uri 劫持；`/api/camera/discover?subnet=` 内网扫；3.14.4 落 64 hex `jwt_secret`（0600）+ 拒 legacy。
- Idunno.AntiCsrf：cookie + 隐藏域非空即 `ObjectStateFormatter().Deserialize`（无 MAC）；LOS `FF 01 32` + 7-bit len；
  gadget TypeConfuseDelegate / TextFormattingRunProperties；500 正常、OOB 判成败；无 `<csrfSettings>` 时字段名回退 `RaiseException`。
- k8s-mcp-server ≤1.0.25：`/sse` 免鉴权发 sessionId，`202` 后走 SSE 流取结果；readOnly 默认关 → 8 写工具。
- Fabio <1.7.3：按原始 `r.URL.Path` 选路由，`/./`、`//`、`%2e`、`/x/..` 绕过 allow/auth；gRPC 路由不执行 allow/auth。
- binary-parser ≤2.3.0：选项拼进 `generateVariable`，串联赋值与逗号表达式两种逃逸形状。
- Chrome <158.0.8127.88：HTTPS seed 失败后明文 HTTP 重试并接受配置。

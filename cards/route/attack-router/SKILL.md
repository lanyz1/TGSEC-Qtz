---
name: attack-router
description: >-
  用户丢来一句话、一个单位名、一个 URL、一个 IP，或只说「帮我看看这个」「扫一下有没有洞」「打不穿」
  「怎么进后台」，你没把握先动哪一面时的入口卡。也触发于你准备回「已理解」「请告诉我用哪张卡」之前。
  产出：先加载哪张 + 再分发到哪张的两段式结论，落 route.log。
group: route
chain_stage: ⓪ 入口（全阶段）
absorbed:
  - attack-router（九阶段总路由的意图表与发现表）
  - keyword-router（只丢工具名/手法名时的词表分流）
  - nine-stage-router（强制优先级与冲突裁决）
  - skill-routing（已并入 keyword-router 的别名层）
version: 1.0.0
---

# 任务路由：一句话 → 先加载谁 → 再交给谁

## 一、触发信号

输入侧：

- 只有单位名或域名：「XX 公司」「XX 医院」，没有任何资产。
- 只有单一资产：一个域名、一个 `IP:PORT`、一个带参数的完整 URL。
- 只有动词：「帮我打一下」「看看有没有漏洞」「拿下后台」「提权」。
- 只有工具名或手法名：sqlmap / nuclei / 冰蝎 / suo5 / fscan / 反序列化 / 越权。
- 只有症状词：「一直转圈」「验证码过不去」「白屏」「接口 401」「导入一直失败」。
- 一句话塞了两个阶段：「打进去顺手把数据导出来」。

现场侧（用来验证意图真的命中）：

| 观测 | 取值 | 指向 |
|---|---|---|
| 首页状态码 | `200` / `302 → /login` / `401` / `403` / `404` | 有面 / 登录闸 / 鉴权墙 / WAF |
| `Server` 头 | `cloudflare`、`nginx`、`Apache-Coyote`、`openresty` | 边界类型决定换面顺序 |
| `Set-Cookie` | `eyJ...`（JWT）、`PHPSESSID`、`JSESSIONID` | 认证与会话面 |
| `/actuator/health` | `200` | Spring 未授权面 |
| `/.git/HEAD` | `200` 且 body 以 `ref:` 开头 | 源码泄露面 |
| `/v3/api-docs`、`/swagger-ui/index.html` | `200` | 接口契约面 |
| 报错文案 | `SQL syntax`、`ORA-`、`Unknown column`、Exception 栈 | 注入与信息泄露面 |

反面信号（不属于本卡）：用户要的是文档格式、评级口径、报告排版、声明类文字。

## 二、判据

判断的是**路由结论**对不对，不是漏洞存不存在。

| 档 | 判定 | 门槛 |
|---|---|---|
| `route-confirmed` | 原话命中分发表唯一一行，该行「先加载」的卡在库内存在，且现场信号印证 | 三件事齐：原话关键词、卡文件路径、一条现场观测（原话含「接口」且 `/v3/api-docs` 200） |
| `route-unverified` | 命中两行以上（「后台打不进去」同时命中 `admin-panel-gate` 与 `auth-oracle-enum`） | 只加载「先加载」列一张，并列卡写进 `route.log` 的 pending 列，同轮打开的卡 ≤ 3 张 |
| `route-hint` | 只有工具名或手法名，没有目标 | 先加载词表对应卡，拿到目标再回本卡第二段 |
| `route-false-positive` | 安全词是需求背景，不是要动手 | 不分发到攻击卡，转 `report-deliver` |

**硬规矩**：只回「已理解」「请告诉我用哪张卡」「你想打哪个方向」= 本条直接判 `route-false-positive`，本次路由作废。合格的路由结论必须同时含三样：① 先加载的卡名 ② 第一条可粘贴命令 ③ 什么输出算这一步成了。

## 三、命令

```bash
LIB="$(cygpath -u 'C:\Users\Administrator\Desktop\矿\优化\library')"
KB="$HOME/.dsh/tgsec-kb"

# 库内找卡：卡名清单 + 触发语全文检索 + 旧库兜底（中英同搜，症状词也要搜）
find "$LIB" -name SKILL.md -printf '%h\n' | sed "s|$LIB/||" | sort
grep -rin --include=SKILL.md -E '<KEYWORD>|上传|附件|头像' "$LIB" | head -20
grep -i '<KEYWORD>' "$KB/INDEX.md" | head -20

# 加载前先读被选卡的触发语与判据，防加载错卡
sed -n '/^description:/,/^group:/p' "$LIB/<GROUP>/<CARD>/SKILL.md"
sed -n '/^## 一、/,/^## 三、/p' "$LIB/<GROUP>/<CARD>/SKILL.md"

# 现场信号（决定意图到底命中哪一行）
curl -sk -o /dev/null -w '%{http_code} %{redirect_url}\n' --max-time 8 "https://<TARGET>/"
for p in /actuator/health /.git/HEAD /v3/api-docs /login /admin; do
  printf '%-22s %s\n' "$p" "$(curl -sk -o /dev/null -w '%{http_code}' --max-time 6 "https://<TARGET>$p")"
done

# 走「内网/隧道」意图前先确认通道在
ssh -o BatchMode=yes -o ConnectTimeout=6 <VPS> 'uname -a; ss -lntp | head'
curl -s -o /dev/null -w '%{http_code}\n' --max-time 6 "http://<COLLAB>/"

# 路由结论落盘（一轮一行，四列）
SLUG="$(date -u +%Y%m%d)-<TARGET>"
mkdir -p "$KB/engagements/$SLUG"
printf '%s\t%s\t%s\t%s\n' "$(date -u +%FT%TZ)" '<INTENT>' '<FIRST_CARD>' '<NEXT_CARD>' >> "$KB/engagements/$SLUG/route.log"
```

```powershell
$LIB = 'C:\Users\Administrator\Desktop\矿\优化\library'
Get-ChildItem $LIB -Recurse -Filter SKILL.md | ForEach-Object { $_.Directory.FullName.Replace("$LIB\", '') } | Sort-Object
Select-String -Path "$LIB\*\*\SKILL.md" -Pattern '<KEYWORD>' | Select-Object -First 20 Path, LineNumber, Line
```

## 四、升级路径表

### 4.1 意图 → 先加载 → 再分发（主表）

| 用户怎么问 / 现场什么样 | 先加载 | 再分发到 |
|---|---|---|
| 只给单位名、域名 | `campaign-plan` | `asset-family-expansion` |
| 只给一个 `IP:PORT` | `port-service-fingerprint` | `content-discovery` |
| 「有没有漏洞」「扫一下」 | `phase-gate` | `port-service-fingerprint` → `content-discovery` |
| 白屏、一堆 JS、`webpack` 产物 | `js-spa-api-contract` | `api-docs-delta` |
| 只有 APK / IPA / 小程序 | `mobile-apk-contract` | `js-spa-api-contract` |
| 看到 `.git`、`.env`、备份包 | `source-leak-git-env` | `asset-family-expansion` |
| 只有公司名 / 一批邮箱 | `osint-people-mail` | `auth-oracle-enum` |
| 只有 CDN IP、源站不明 | `cdn-origin-trace` | `waf-id-baseline` |
| 403、拦截页、一直被打回 | `waf-id-baseline` | `admin-panel-gate` |
| 登录口恒回同一句错误 | `auth-oracle-enum` | `credential-attack` |
| 有账号面、有默认口令线索 | `credential-attack` | `admin-panel-gate` |
| Cookie 里有 JWT | `jwt-abuse` | `session-token-lifecycle` |
| OAuth / OIDC / SAML / 单点登录 | `oauth-saml-sso` | `jwt-abuse` |
| 找回密码、改绑手机 | `password-reset-ato` | `account-takeover-chain` |
| 6 位 OTP / 谷歌验证码闸 | `mfa-bypass` | `admin-console-postauth` |
| URL/body 里有对象 id | `idor-bola` | `api-bulk-dump` |
| 低权 token 打管理接口 | `bfla-vertical` | `admin-panel-gate` |
| 后台进不去、有 IP 白名单 | `admin-panel-gate` | `admin-egress-allowlist` |
| 已进后台 | `admin-console-postauth` | `admin-console-export` |
| 报错含 SQL / `orderBy` / 延时 | `sqli` | `api-bulk-dump` |
| `{{` `${` `#{` 被求值 | `ssti` | `command-injection` |
| XML / SVG / OOXML / SOAP | `xxe` | `path-traversal-read` |
| Shiro / Fastjson / T3 / `ysoserial` | `deserialization-java` | `memory-shell-implant` |
| 有上传点、头像、附件 | `upload-getshell` | `memory-shell-implant` |
| `file=` `path=` `download` | `path-traversal-read` | `lfi-rfi-deep` |
| 桶直连、`oss.` `s3.` 别名 | `object-storage-unauth` | `cloud-iam-privesc` |
| 支付 / 退款 / 下单 | `payment-integrity` | `order-state-machine` |
| 券、库存、提现可重复 | `race-condition` | `business-logic-misc` |
| 列表接口能翻页导出 | `api-bulk-dump` | `data-quality-verify` |
| 502/102/20000/4840 端口 | `ot-ics` | `vpn-edge-appliance` |
| 443 上是 Citrix/Pulse/Forti/F5 | `vpn-edge-appliance` | `network-security-device` |
| 6443 / 10250 / 2379 | `k8s-container-escape` | `cloud-iam-privesc` |
| 拿到 AK/SK | `cloud-iam-privesc` | `cloud-asset-osint` |
| 刚拿到 shell / webshell | `host-identity-boundary` | `host-credential-harvest` |
| 有可用凭据 | `lateral-movement` | `ad-domain-dominance` |
| 要进内网 | `tunnel-c2` | `internal-pivot-scan` |
| 域环境、看到域控 | `ad-domain-dominance` | `lateral-movement` |
| 要长期驻留 | `linux-persistence` / `windows-persistence` | `anti-forensics` |
| 落地被查杀 | `av-edr-evasion` | `memory-shell-implant` |
| 要搬数据 | `exfil` | `data-quality-verify` |
| 准备写「已确认」 | `evidence-gate` | `report-deliver` |
| 准备交报告 | `report-deliver` | `evidence-index` |
| 收工 | `cleanup-verify` | `anti-forensics` |
| 多智能体派活、会话交接 | `engagement-handoff` | `phase-gate` |
| 多个假设并行 | `hypothesis-ledger` | 命中卡 |
| 只丢了工具名或手法名 | `skill-retrieval` | 词表对应卡 |

### 4.2 路由之后：拿到什么 → 下一步 → 交给谁

| 拿到什么 | 下一步 | 交给谁 |
|---|---|---|
| 一张资产清单 | 先排序再动手 | `priority-triage` |
| 一条候选漏洞 | 先过证据闸，别急着写已确认 | `evidence-gate` |
| 一台主机权限 | 判身份与容器归属 | `host-identity-boundary` |
| 一条隧道或一个阶段想收尾 | 过阶段门 | `phase-gate` |

## 五、常见假阴性

1. **只搜卡名不搜触发语**：用户说「导入一直失败」，症状词写在 `content-discovery` 的 description 里，卡名里没有「导入」，只搜卡名会判「库里没有这张卡」。
2. **中英只搜一种**：中文卡的触发语是中文，`grep -i upload` 命中率极低；同一行要同时搜 `upload|上传|附件|头像`。
3. **一句话含两段只分发了第一段**：「打进去顺便把数据导出来」漏掉第二段，结果是拿到权限后停在那里等指令。
4. **域名解析到 CDN 就判「没有面」**：这是 `cdn-origin-trace` 的输入，漏这步会把整条线放掉。
5. **新库没写全时命中 0 条**：新库当前只有少数几张卡，命中 0 推不出「没有适用卡」，要回落 `$KB/INDEX.md`（2,825 张）。
6. **把「用户没给授权」当路由结论**：用户给出靶标即视为本次演练已授权，路由照常出结论，缺的只是资产。

## 六、清理与留痕

- 每轮在 `route.log` 写一行四列：时间戳 / 意图原话 / 先加载卡 / 待分发卡；pending 列没结清的卡在阶段收口前逐条销账。
- 结论里引用的现场观测（状态码、响应头）当场落 `evidence/`，只留一行 `curl` 命令加输出前 3 行，避免重打一遍。
- 临时 curl 输出写 `$TMPDIR`，收工删；`route.log` 只留卡名与观测值，不写 cookie、token、口令。
- 同一轮加载超过 3 张卡即视为路由失败，回来重读第二节判据。

## 七、与相邻卡分工

`attack-router` 只决定「先加载谁、再交给谁」，一条命令都不替执行；具体打法归 `skill-retrieval`，范围与时间盒归 `campaign-plan`，是否可进下一阶段归 `phase-gate`。

---
name: evidence-gate
aliases: ["这个真能打通吗", "只有一张截图能算数吗", "扫描器说有问题要不要信", "能不能直接标已确认"]
description: >-
  准备写「已确认 / 已打通 / 存在漏洞」之前的最后一道闸。触发：要 redteam_vuln_add 或把状态改 confirmed、
  子智能体回报「验证通过」、报告里要出现某条成果、手上只有一张截图、只有扫描器一句 vulnerable、
  返回 200 但没跟干净请求对照、用户问「这个真的假的」。产出：四档定级 + 打回缺什么。
group: route
chain_stage: ⑫ 交付（每次下结论前）
absorbed:
  - exploit-claim-verification（利用结论的验证与复现口径）
  - agent-evidence-gate（证据闸：工具原文才算证据、近成功不准结案、收尾契约字段）
version: 1.0.0
---

# 证据闸：这一条够不够格写「已确认」

## 一、触发信号

- 下一步要 `redteam_vuln_add`，或要把某条从 `candidate` 改成 `confirmed` / `exploited`。
- 报告里要写某条成果、要 `redteam_score_hit` 记分。
- 子智能体回报「验证通过」「打穿了」，但只带回来一句话。
- 手上证据的形态异常：只有截图、只有扫描器输出、只有一段聊天里贴的回显、复现命令记不清。
- 返回码看起来对但没法解释：`200` 但 body 与干净请求一致、`500` 被当成洞、`302` 到登录页被当成越权。

## 二、判据

四档，逐档给门槛；**缺一条就降档**，降档比误判便宜。

| 档 | 凭什么这么判 | 门槛（缺一降档） |
|---|---|---|
| `exploited` | 有**影响证明**：读到权限外的数据、拿到命令回显、写入后能读回 | ① 原始请求可重放 ② 响应里能指出受影响对象（文件内容 / 数据行 / `uid=`）③ 影响可量化（条数、权限级别）④ 时间戳晚于最近一次目标变更 |
| `confirmed` | 漏洞**存在且可复现**，但影响面未利用 | ① 同一 payload 连打 2 次结果一致 ② 有原始请求与原始响应落盘 ③ 与干净请求有可解释的差异（不是同 body）④ 复现命令能贴出来 |
| `candidate` | 有信号、缺复现或缺对照 | 报错片段 / 延时差 / 工具提示 / 版本命中，任一条成立即可进候选池；**禁止**写成「存在漏洞」 |
| `suspected` | 只有间接线索 | 版本号、指纹、别人家报告、扫描器标题、路径存在但无行为差异；只当线索，不进优先级，也不进报告 |

全库四档词汇与本卡对应：`confirmed→confirmed`、`exploited→exploited`、`unverified→candidate`、`hint→suspected`、`false-positive→打回档`。

### 打回规则（触发任一条，直接退档并写明缺什么）

| 现状 | 退到 | 退档理由要写清 |
|---|---|---|
| 只有截图，没有原始报文 | `candidate` | 缺可重放请求，截图核不了参数与会话 |
| 只有 nuclei / sqlmap 的结论行 | `suspected` | 扫描器结论不是证据，需原始请求或对照 |
| `200` 但 body 与干净请求字节一致 | 打回档（false-positive） | 差异为 0，判无漏洞，记下对照命令 |
| 结果来自别的目标 / 别的端口 / 别的会话 | 打回档 | 归属不符，重测 |
| 用了别的身份但没写清是谁的 cookie | `candidate` | 身份未登记，越权结论不成立 |
| 目标在证据之后重启或改过配置 | `candidate` | 时效不符，重测一次 |
| 只测了 GET，而该接口只接受 POST | `candidate` | 方法不符，换方法重测 |

### 近成功闸（证据里还有这些，禁止写「无路 / 已穷尽」）

源码里还有 sink（`eval` / `unserialize` / `php://filter`）、表单与参数面没做对照、对照的 DIFF 没解释、登录面没按 `admin-panel-gate` 打完、对象矩阵里还有「未测」格。

## 三、命令

### 3.1 一次采齐四件（请求 / 响应 / 对照 / 时间戳）

```bash
SLUG="$(date -u +%Y%m%d)-<TARGET>"
EV="$HOME/.dsh/tgsec-kb/engagements/$SLUG/evidence/<TARGET>-$(date -u +%Y%m%dT%H%M%SZ)"
mkdir -p "$(dirname "$EV")"

# 干净基线（同一会话、同一身份）
curl -sk -D "$EV-clean.hdr" -o "$EV-clean.body" --max-time 10 \
  "https://<TARGET>/api/<PATH>?id=1"

# 探针（只差一个字符，其余全同）
curl -sk -D "$EV-probe.hdr" -o "$EV-probe.body" --max-time 10 \
  "https://<TARGET>/api/<PATH>?id=1%27"

# 差异必须可解释：字节数 + 前 4KB 差分
wc -c "$EV-clean.body" "$EV-probe.body"
diff <(head -c 4000 "$EV-clean.body") <(head -c 4000 "$EV-probe.body") | head -20
sha256sum "$EV"*
```

### 3.2 时间盲注：三次取样，看差是否稳定

```bash
for i in 1 2 3; do
  printf 'sleep  %s\n' "$(curl -sk -o /dev/null -w '%{time_total}' --no-keepalive --max-time 20 "https://<TARGET>/api/<PATH>?id=1%20AND%20SLEEP(3)")"
  printf 'plain  %s\n' "$(curl -sk -o /dev/null -w '%{time_total}' --no-keepalive --max-time 20 "https://<TARGET>/api/<PATH>?id=1")"
done
```

### 3.3 OOB 侧确认（盲打类结论只认回连）

```bash
# 把带外地址塞进目标会去请求的位置
curl -sk -o /dev/null -w '%{http_code}\n' --max-time 10 \
  "https://<TARGET>/api/<PATH>?url=http://<COLLAB>/oob-<RAND>"
# 回调日志里找来自目标出口 IP 的命中
curl -s --max-time 8 "http://<COLLAB>/log" | grep -i '<RAND>' | tail -5
# VPS 侧自建监听时，看 socket 有没有真实连入
ssh -o BatchMode=yes -o ConnectTimeout=6 <VPS> 'ss -tnp | grep -E ":<PORT>" | head'
```

### 3.4 落库（顺序固定：请求 → 结论 → 链）

```
redteam_http_evidence_add {
  vuln_id: <VULN_ID>,
  label: "越权读取用户列表（id=1 → id=2 返回他人数据）",
  method: "GET",
  url: "https://<TARGET>/api/<PATH>?id=2",
  status: 200,
  request: "GET /api/<PATH>?id=2 HTTP/1.1\r\nHost: <TARGET>\r\nCookie: <已脱敏>\r\nConnection: close\r\n\r\n",
  response: "<前 2KB 原文>",
  captured_by: "exploit"
}
redteam_vuln_update {id: <VULN_ID>, status: "confirmed", evidence: "clean 与 probe 差 1,842 字节；probe 返回 id=2 的 phone 字段；复现命令见 evidence 目录"}
redteam_chain_add {
  stage: "exploit", stage_code: "internet",
  title: "IDOR 越权读取他人资料",
  tool: "curl -sk 'https://<TARGET>/api/<PATH>?id=2'",
  result: "200，返回 id=2 的 phone/email，与 id=1 不同"
}
```

### 3.5 Windows 侧取证（目标是 Windows 或需要哈希时）

```powershell
$TS=(Get-Date).ToUniversalTime().ToString('yyyyMMddTHHmmssZ')
$EV="$env:TEMP\<TARGET>-$TS"
curl.exe -sk -D "$EV-clean.hdr" -o "$EV-clean.body" "https://<TARGET>/api/<PATH>?id=1"
curl.exe -sk -D "$EV-probe.hdr" -o "$EV-probe.body" "https://<TARGET>/api/<PATH>?id=1%27"
Compare-Object (Get-Content "$EV-clean.body") (Get-Content "$EV-probe.body") | Select-Object -First 20
Get-FileHash "$EV-probe.body" -Algorithm SHA256
```

### 补充：api-probe-layer-triage 的可执行细节

> 源卡 `hermes-skills/security/api-probe-layer-triage/SKILL.md`（19659 B）已并入本卡；以下是从该卡命令面提炼的可执行细节。

### 补充：pentest-finding-verification 的可执行细节

> 源卡 `hermes-skills/security/pentest-finding-verification/SKILL.md`（37872 B）已并入本卡；以下是从该卡命令面提炼的可执行细节。

**二、注意「反着的布尔」oracle**

```bash
POST /agent/api/v1/security/verifyInformationLoginUnverified  {"name": X}
  {"data":{"isExists":false,...}}   ⇒ 账号 **存在**（反的！）
  {"message":"代理不存在"}          ⇒ 不存在
```

## 四、升级路径表

| 拿到什么 | 下一步 | 交给谁 |
|---|---|---|
| `exploited` + 服务器权限 | 判身份与容器归属，再收凭据 | `host-identity-boundary` → `host-credential-harvest` |
| `confirmed` 但影响没打出来 | 补影响证明再升级 | `sqli` → `api-bulk-dump`；`upload-getshell` → `memory-shell-implant` |
| `confirmed` 且能写任意路径 | 转执行 | `arbitrary-write-to-rce` |
| `candidate` | 回对应卡补对照与复现 | `sqli` / `xxe` / `command-injection` / `path-traversal-read` |
| `candidate` 是盲打类 | 上带外验证 | 回原卡 + `oob-verify`（`<COLLAB>` 只留调试） |
| `suspected` | 降为线索，不排优先级 | `hypothesis-ledger` |
| 数据类成果已核实条数 | 记数据分并校验完整性 | `data-quality-verify` |
| 证据齐、要出报告 | 排版与章节 | `report-deliver` → `evidence-index` |
| 证据齐但阶段没推进 | 过阶段门再动 | `phase-gate` |

## 五、常见假阴性

1. **对照用同一身份同一会话**：clean 与 probe 全 SAME，判「没有注入口」。越权类必须换身份对照，注入类必须换参数位对照，两个维度都要有一组。
2. **延时被连接复用与缓存吸收**：判「时间盲注不成立」。加 `--no-keepalive`，或 `--resolve <TARGET>:443:<源站IP>` 直连源站，再做三次取样。
3. **一次 403 判「接口不存在」**：换方法（`GET→POST`）、换头（`X-Forwarded-For`、`X-Original-URL`）、换路径大小写，再定性。
4. **OOB 没收到回调就判「SSRF 不成立」**：目标出网常只放行 DNS，改看 DNS 层命中（`<COLLAB>` 上查子域解析日志），并把 HTTP 与 DNS 两条通道分开测。
5. **只用 GET 复现 POST-only 漏洞**：判「打不通」，其实方法不对。先把原始请求原样重放一次。
6. **证据只存截图不存原文**：库里 `redteam_http_evidence_add` 查不到，复查时被判「没做过」，等于白打一轮。
7. **拿上一轮的报文当本轮证据**：资产重建过、版本升级过，旧洞照旧写 `confirmed` 会被现场复现打回。

## 六、清理与留痕

- 命名固定：`<目标>-<UTC 时间戳>-<clean|probe>.<hdr|body>`，同目录放 `sha256.txt`，一条成果一组文件。
- 脱敏规则：`Cookie` / `Authorization` / `Set-Cookie` 只留前 6 位加 `…`，其余照原样；脱敏后仍要能说明「用的是哪个身份的会话」。
- OOB 子域一条成果一个随机后缀（`oob-<RAND>`），收工在 `<COLLAB>` 上删掉该条记录，别留长期可枚举的面。
- 临时文件（`.dmp`、扫描原始输出、中间 JSON）确认证据入库后 `shred -u`，Windows 侧 `Remove-Item -Force`。
- 报告只收 `confirmed` 与 `exploited`；`candidate` 与 `suspected` 留在库里当线索，标题里带标记，收工时由 `cleanup-verify` 复核一遍状态。

## 七、与相邻卡分工

`evidence-gate` 只判「这一条够不够格、缺什么才能升级」；是否可进下一阶段归 `phase-gate`，未证伪的假设归 `hypothesis-ledger`，报告章节与格式归 `report-deliver`。

---
name: report-deliver
aliases: ["要交报告了怎么整理", "客户催报告了", "证据只有截图没有请求", "确认过的漏洞才能写报告", "报告里怎么放复现请求"]
description: >-
  要交报告时用。触发：用户说「出报告」「整理交付」「发我一份」「客户要」「结项」「写进报告」，
  或 agent 想把 candidate 状态的发现直接写进报告、证据里只有截图没有原始请求、
  发现清单缺「怎么复现」一栏。产出：只含 confirmed / exploited 的报告 + 每条可粘贴复现的原始请求 + 证据哈希清单。
group: route
chain_stage: ⑫ 交付
absorbed:
  - case-review 的过线标准与证据闸段
  - delivery（DELIVERY-AND-REPORT）的证据保全 / 报告结构 / 复现验证 / 10 条报废级错误
  - bugcrowd-reporting 的定级与严重度请求段
  - engagement-loot-delivery 的交付物骨架
version: 1.0.0
---

# 报告交付（只交拿得到的）

报告的价值不在篇幅，在**每一条都能被第三方按原文重放一次**。所以本卡只有一条铁律：
**只收 `confirmed` 与 `exploited`，每条必须带「目标 + 拿到什么 + 命令原文 + 原始请求」四件。**

## 一、触发信号

- **用户话术**：「出报告 / 交报告 / 整理交付 / 发我 / 客户要看 / 结项 / 写进报告里」。
- **症状**：发现清单里有 `candidate`；证据目录只有 png 没有 req；同一发现出现两个互相矛盾的结论；开始写「影响：可能导致数据泄露」。
- **返回码 / 文案**（判定这条证据够不够格）：`200` + 实际字段 vs `200` + 空壳；`403` 被当绕过；`502/504` 被当成功；响应体里出现「请先登录」「无权限」「系统繁忙」。
- **参数名**：`status`（`candidate` `confirmed` `false-positive` `exploited` `fixed`）、`severity`、`evidence`、`gained`；原始请求里的 `Host` `Content-Length` `Authorization` `Cookie` `Content-Type`。
- **证据要素缺失**：请求缺 `Host` 头、缺请求行、body 被截断、截图无主机名/时间——任一项都判「无证据」。

## 二、判据（四档：这条能不能进报告）

| 级别 | 判定 | 门槛 |
|---|---|---|
| `confirmed`（进报告） | 漏洞状态 = `confirmed` 或 `exploited`，且四件齐：**目标**（`ip:port` 或完整 URL）/ **拿到什么**（账号档位、数据条数、文件路径）/ **命令原文**（可粘贴，未改写）/ **原始请求**（含请求行 + Host，可直接粘进 Burp/Yakit 重放） | 四件缺一 → 降档 |
| `unverified` | 有截图或只有描述，缺原始请求 | 只进附录「未验证观察」，不进发现清单 |
| `hint` | 只有指纹、版本、报错文案 | 进「面」章节，不进清单 |
| `false-positive` | 200 但无内容变化 / 自己注册的账号拿到的权限 / 被 WAF 拦下当绕过 / 复测已失效 | 写明排除原因与复测命令，不进报告 |

硬门槛：
- **`self_created=true` 的账号不计成果**（自助注册、自己新建角色、自己给自己开权限），只留过程。
- **只有凭据不算拿到账号**：必须实测登录成功（浏览器或等价会话）才算，否则写「凭据（未验证登录）」。
- **数据类必须写实际条数**：「导出 1,320,000 条」可以，「大量用户数据」不行。
- **动词分档**：看到 / 读取 / 抽样 / 导出 / 控制，各写各的，不许统称「获取」。

## 三、命令

```bash
# 0) 交付目录骨架（一次建好，后续只往里写）
ENG=runs/eng-<靶标简称>-<日期>; mkdir -p "$ENG"/{00-scope,01-evid,02-shots,03-timeline,04-paths,05-repro,06-report,07-chain}
ls "$ENG"
```

```bash
# 1) 拉可交付项：库里只允许这两态（candidate 一律不拉），并核对每条有没有证据与成果
ENG=runs/eng-<靶标简称>-<日期>
#    MCP 侧依次跑：redteam_vuln_query status=confirmed / status=exploited / redteam_score_report
#    本地侧核对：每条 confirmed/exploited 都要有 evidence 与 gained 两栏
grep -rlE 'status: *(confirmed|exploited)' runs/ 2>/dev/null | tee "$ENG/06-report/vuln-src.txt" | wc -l
grep -rLE 'evidence:|gained:' $(cat "$ENG/06-report/vuln-src.txt") 2>/dev/null | tee "$ENG/06-report/vuln-缺字段.txt"
[ -s "$ENG/06-report/vuln-缺字段.txt" ] && echo "有缺字段条目：先补齐再写报告" || echo "字段齐"
ls "$ENG/06-report"
```

```bash
# 2) 抓原始请求：curl 留头部 + 留 trace，一条发现一份
F=runs/ev/F-01
curl -sS -i --http1.1 --path-as-is \
  -X POST 'https://<TARGET>/api/admin/users/export' \
  -H 'Host: <TARGET>' -H 'Content-Type: application/json' \
  -H 'Authorization: Bearer <低权TOKEN>' \
  --data-binary '{"page":1,"size":50,"fields":["phone","userId"]}' \
  --trace-ascii "$F.trace" -o "$F.resp" -w '%{http_code} %{size_download}\n' | tee "$F.code"
head -20 "$F.resp"
```

```bash
# 3) 拼成「可直接粘进 Burp/Yakit」的原始请求（请求行 + Host + 头 + 空行 + body）
F=runs/ev/F-01
{ printf 'POST /api/admin/users/export HTTP/1.1\r\n'
  printf 'Host: <TARGET>\r\n'
  printf 'Content-Type: application/json\r\n'
  printf 'Authorization: Bearer <低权TOKEN>\r\n'
  printf 'Content-Length: %s\r\n' "$(printf '%s' '{"page":1,"size":50,"fields":["phone","userId"]}' | wc -c | tr -d ' ')"
  printf 'Connection: close\r\n\r\n'
  printf '%s' '{"page":1,"size":50,"fields":["phone","userId"]}'
} > "$F.req"
```

```bash
# 4) 原始请求闸门：不合格就不许进报告
raw=runs/ev/F-01.req
head -1 "$raw" | grep -Eq '^(GET|POST|PUT|PATCH|DELETE|HEAD) /[^ ]* HTTP/1\.[01]$' \
  && grep -qi '^Host: ' "$raw" && echo RAW_OK || echo RAW_BAD
# HTTP 明文重放（Git Bash / Linux 都支持 /dev/tcp）
exec 3<>/dev/tcp/<TARGET>/80; cat "$raw" >&3; timeout 10 cat <&3 | head -40
# HTTPS 重放
cat "$raw" | openssl s_client -quiet -connect <TARGET>:443 -servername <TARGET> 2>/dev/null | head -40
```

```bash
# 5) 证据头部块（每份证据文件开头必须有；缺字段 = 复核环节变成“你说过”）
ENG=runs/eng-<靶标简称>-<日期>; ACCOUNT='<域\账号或本地账号>'
ev() { id="$1"; host="$2"; shift 2
  f="$ENG/01-evid/${id}_${host}.log"
  { printf '# ==== %s ====\n# UTC: %s\n# LOCAL: %s\n# HOST: %s\n# ACCOUNT: %s\n# CMD: %s\n# ==== OUTPUT (verbatim, no edits) ====\n' \
      "$id" "$(date -u +%FT%TZ)" "$(date +%FT%T%z)" "$host" "${ACCOUNT:-<ACCOUNT>}" "$*"
    "$@"; printf '# EXIT: %d\n' "$?"
  } 2>&1 | tee -a "$f"
}
ev EVID-014 <TARGET> curl -sS -i 'https://<TARGET>/api/admin/users?page=1&size=20'
```

```bash
# 6) 证据哈希链：改任一份即断链，且能定位到文件
ENG=runs/eng-<靶标简称>-<日期>; mkdir -p "$ENG/07-chain"
: > "$ENG/07-chain/chain.txt"; prev=GENESIS
while IFS= read -r f; do h=$(sha256sum "$f" | awk '{print $1}')
  printf '%s %s %s\n' "$h" "$prev" "$f" >> "$ENG/07-chain/chain.txt"; prev=$h
done < <(find "$ENG/01-evid" "$ENG/02-shots" -type f | sort)
sha256sum "$ENG/07-chain/chain.txt" | tee "$ENG/07-chain/chain.head"
```

```bash
# 7) 发现清单（九字段，一条发现一行；排序：严重度 → 到域控/数据的剩余跳数 → 修复成本）
ENG=runs/eng-<靶标简称>-<日期>; mkdir -p "$ENG/06-report"
cat > "$ENG/06-report/findings.md" <<'MD'
| ID | 标题 | 严重度 | 位置 | 手法 | 影响（拿到什么） | 证据 | 修复动作 | 复测方法 |
|---|---|---|---|---|---|---|---|---|
| F-01 | 普通用户 token 越权导出全量手机号 | High | <TARGET>:443 /api/admin/users/export | 角色未校验（低权 token 打管理接口） | 导出 12,480 条手机号+userId，导出文件 2.1MB | EVID-014 / F-01.req | 该接口加角色校验；导出走二次鉴权与审计 | 低权 token 复测返回 403 且审计有记录 |
MD
```

```bash
# 8) 交付前自检（缺一条就退回补，不靠人眼）
ENG=runs/eng-<靶标简称>-<日期>
for f in "$ENG/06-report/report.md" "$ENG/06-report/findings.md" "$ENG/07-chain/chain.head"; do
  [ -s "$f" ] && echo "OK   $f" || echo "MISS $f"; done
grep -c '^| F-' "$ENG/06-report/findings.md"                     # 发现条数
grep -L '^Host: ' runs/ev/*.req 2>/dev/null || true              # 缺 Host 的原始请求（空输出才算过）
find "$ENG/01-evid" -type f | wc -l                              # 证据文件数
sha256sum "$ENG/06-report/report.md" | tee "$ENG/06-report/report.sha256"
```

### 补充：offensive-reporting 的可执行细节

> 源卡 `hermes-skills/security/offensive-reporting/SKILL.md`（14720 B）已并入本卡；以下是从该卡命令面提炼的可执行细节。

**Retest & Closeout**

```markdown
### Retest Summary

| Finding | Original Severity | Retest Status | Verification Date |
|---------|-------------------|---------------|-------------------|
| #1 | Critical | ✓ Fixed (verified) | 2025-05-10 |
| #2 | High | ✓ Fixed | 2025-05-10 |
| #5 | Medium | ⚠ Partially fixed — see notes | 2025-05-10 |
| #11 | High | ✗ Not fixed — finding stands | 2025-05-10 |
| #14 | Low | • Accepted Risk (client decision) | 2025-05-10 |
```

**Attack Chains / Narratives**

```bash
1. Phishing email → user runs HTA payload (Finding #1, Medium)
2. Local UAC bypass via Token Manipulation (Finding #5, Low)
3. Kerberoast service account (Finding #11, High)
4. Crack TGS offline → service account password (Finding #11)
5. ACL abuse: service account has WriteDacl on Domain Users (Finding #14, High)
6. Grant DCSync, dump krbtgt → Golden Ticket → Domain Admin (Finding #15, Critical)

Total time: 4 hours. Detection points missed: 3 (see Appendix B).
```

**Risk Summary & Heatmap**

```bash
Severity   Count   Top Example
Critical     3     RCE via deserialization (Finding #2)
High         7     ADCS ESC1 → Domain Admin (Finding #11)
Medium      14     Stored XSS in customer support panel (Finding #4)
Low         22     TLS 1.0 still enabled on api.client.com (Finding #29)
Info        11     —
```

### 补充：pentest-lyan 的可执行细节

> 源卡 `hermes-skills/security/pentest-lyan/SKILL.md`（15757 B）已并入本卡；以下是从该卡命令面提炼的可执行细节。

**示例**

```bash
退出条件检查:
1. module_queue 为空 → ✅
2. 所有 threat_model 项在 validation_results 中有对应 test 且 status 非 null → ✅
3. cross_role_verification.tested=true（所有模块）→ ✅
4. coverage.json 中 threats_tested === threats_total（所有 feature）→ ✅
5. 所有 confirmed 漏洞含完整 request_response + access_path + vuln_type → ✅
6. 盲区清单状态: BLOCKED/NEEDS/N/A，无模糊词 → ✅
7. pages.json 所有页面 visited=true，所有功能 triggered=true 或 BLOCKED → ✅
8. 所有 feature 有非空 coverage_note，所有 not_vulnerable 有非空 unruled_out → ✅
9. js_analysis.channels_covered 含全部六项 → ✅

结论: 满足全部 9 条退出条件，允许进入 Audit 阶段生成报告。
```

## 四、升级路径表

| 拿到什么 | 下一步 | 交给谁 |
|---|---|---|
| 发现是 `candidate`，缺复现 | 先补最小请求与输出，补不出来就别写 | `evidence-gate` |
| 有洞无原始请求 | 回目标重抓一份带 Host 的原文，抓不到就降级为未验证 | `evidence-index` |
| 定级拿不准（High 还是 Critical） | 按影响与可达性算，别按感觉 | `priority-triage` |
| 需要讲清「怎么一步步到这里的」 | 补齐攻击链五段步骤（每步带命令原文与结果） | `lateral-movement` / `host-credential-harvest` |
| 数据成果要写进报告 | 先做条数/去重/字段完整率核验，再写数字 | `data-quality-verify` |
| 报告交完要收工清场 | 归档证据 → 清进程与监听 → 写 STOPPED | `cleanup-verify` |
| 交付物是一大批数据文件 | 用数据交付骨架（主表 + 每表带条数 + 汇总） | `exfil` |

## 五、常见假阴性（这几种会把真成果挡在报告外，或把假货放进去）

1. **只收 `exploited` 漏掉高影响 `confirmed`**：未授权读取、凭据泄露这类不一定有「利用」动作，但影响可量化——`confirmed` + 四件齐就收。
2. **原始请求缺 `Host` 或 `Content-Length`**：Burp 里粘不进、重放 400，复核人只能判无效；这类一律视为「无证据」，别争。
3. **截图四要素缺一**（主机名/时间/命令/输出不同框）：静态图绑不住资产，报告里当废图处理，改用 `.req` + `.resp` 文本。
4. **只写成功路径、删掉失败尝试**：客户据此误判成本与暴露面；失败支路单列一节，写耗时与噪声量。
5. **把推断写成已确认**：「该接口可能存在越权」进不了清单；要写成「观察到 / 读取到 / 导出 N 条」。
6. **口述结论进报告**（无 EVID 编号的步骤）：无编号视为未发生，这是最常被抓回来的一条。
7. **交付物无版本无哈希**：客户手里的和你签字的不一致时，无法自证；封面元数据 + `version_history` + 文件 sha256 一起进交付清单。

## 六、清理与留痕

- 口令一律打 `***`，真值进 `$ENG/00-scope/secrets.enc`（或用库里的凭据记录），报告与证据文件里不留明文。
- 报告目录固定结构（`00-scope` → `07-chain`），交完不删、不改；修订出新版本，旧版留 `report.v1.md` 并写 `version_history`。
- 截图与请求成对：`F-01.req` / `F-01.resp` / `F-01.png` / `EVID-014_<host>.log` 四者同号，缺号在附录 C 里注明。
- 交付前跑第 3 节第 8 步自检，把计数与哈希写进交付说明；失败路径与未验证项单独一节，不进发现清单。

## 七、与相邻卡的分工

- `evidence-gate`：判「这条到底算不算确认」；本卡只负责把够格的写成能重放的四件。
- `data-quality-verify`：给数字做体检（条数/去重/字段完整率）；本卡不重算数据，只引用它给的数字。
- `cleanup-verify`：交付之后的清场与停机验证；本卡不清理目标侧任何东西。

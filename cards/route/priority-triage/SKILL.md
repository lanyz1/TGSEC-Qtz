---
name: priority-triage
aliases: ["这一堆IP先打哪个", "清单回来了不知道打谁", "哪个资产最值得打", "6379和8080先打谁"]
description: >-
  资产收完、要决定先打谁时的排序卡。触发：「先打哪个」「哪个最值」「清单回来了不知道怎么下手」、
  redteam_asset_stats 显示资产全部 untested、子智能体交回一大串 IP、得分还是 0、
  清单里出现 6379/27017/9200/8080/7001/3389/445/88/389。产出：priority/potential/reason
  三字段齐的排序表 + 前 5 名各自的第一条命令。
group: route
chain_stage: ① 资产与接口测绘 收口
absorbed:
  - asset-family-expansion-and-triage（反查扩面后的新面初筛与价值排序）
  - arsenal-inventory（数字从磁盘数出来 + 分层计数口径）
version: 1.0.0
---

# 资产排序：三字段打分与排序表

## 一、触发信号

- `redteam_asset_query` 返回的资产全是 `untested`，或 `redteam_asset_stats` 有 live 计数却没有任何 `assess`。
- 子智能体交回一大串 `IP / 端口 / 标题`，没有一句优先级判断。
- 用户在问「先打哪个」「哪个性价比高」「时间不够了挑几个打」。
- 得分仍为 0，而资产已经几十条。
- 端口侧信号（按价值排）：`443` 多产品边界、`7001` Weblogic、`8080/8443` 后台与中间件、`6379/27017/9200/11211` 未授权数据库、`3389/445` Windows 面、`88/389/636` 域、`6443/10250/2379` K8s、`502/102/20000/4840` 工控。
- 指纹侧信号：Jenkins、GitLab、Nacos、Confluence、vCenter、致远/泛微/蓝凌、Spring Boot Actuator、若依、JeecgBoot。

## 二、判据

判断的是**评估本身可不可信**，三个字段都要有可核对的证据。

| 档 | 判定 | 门槛 |
|---|---|---|
| `triage-confirmed` | 三字段齐且都对上证据 | `potential` 指向具体得分点 code；`reason` 指向具体指纹/端口/banner/版本串；`priority` 与公式算出的档一致 |
| `triage-unverified` | 有档位但 `reason` 是感觉（「像后台」「看着像运维」） | 打回重写 `reason`，写不出证据就降到 `low` |
| `triage-hint` | 只有资产清单，没有任何评估 | 先跑资产梳理角色，产出三字段再回本卡 |
| `triage-false-positive` | 高优但资产不属靶标范围，或端口组合自相矛盾（蜜罐/诱饵） | 从排序表剔除，`reason` 写清剔除依据 |

`potential`（0–5，指向能拿到的**最高**得分点档位）：

| 值 | 得分点 code 与分值 |
|---|---|
| 5 | `boundary-physical` 30000 / `boundary-strong` 10000 / `iot-corenet` 5000 |
| 4 | `boundary-logical` 1000 / `bigdata-system` 1000 / `netdev-implant` 1000 / `central-system` 500 / `cloud-platform` 500 |
| 3 | `netdev` 200 / `iiot` 200 / `secdev` 200 / `web-app` 100 / `ai-agent` 100 |
| 2 | `server-host` 50 / `db-credential` 50 / `file-storage` 50 / `domain-control` 50 |
| 1 | `terminal-access` 10 / `computepower-cards` 10 |
| 0 | 只剩一个正常登录页，没有任何已知漏洞类面 |

`easiness`（0–3，凭观测不凭感觉）：`3` = 公网直连 + 版本命中已知 Nday（nuclei 有模板）+ 无需认证；`2` = 未授权接口 / 默认口令 / 管理口能握手（返回 banner 或登录框）；`1` = 要凭据或爆破才进得去；`0` = 只有正常登录页，无异常响应。

`cost`（0–2，从总分里扣）：`2` = 会改业务数据、触发告警、需要高并发（竞态、批量导出、爆破）；`1` = 需要额外基础设施（VPS / 域名 / 证书 / OOB 平台）；`0` = 纯只读探测。

`priority_score = potential × 2 + easiness − cost`；**high ≥ 8，medium 5–7，low ≤ 4**。同分并列时的次序（写进附注、不参与算分）：能扩面的优先（拿隧道 > 单点数据 > 只读一条记录），同 C 段同证书的打包一起打。

`reason` 一句话三段：**看到什么 → 因此判什么 → 落到哪个 code**。例：`Server: Apache-Coyote/1.1 + /actuator/env 200 → 未授权配置面，可落到 db-credential 与 server-host`。禁止写成「看起来很好打」。

## 三、命令

取待排资产（真实工具调用，三种切片）：

```
redteam_asset_query {sort: "todo", limit: 200}
redteam_asset_query {port: 7001, limit: 50}
redteam_asset_stats {}
```

```bash
# 判 potential：看响应头与标题
curl -sk -D- -o /dev/null --max-time 6 "http://<TARGET>:<PORT>/" | sed -n '1,12p'
curl -sk --max-time 6 "http://<TARGET>:<PORT>/" | grep -oiE '<title>[^<]*</title>' | head -3
# 判 easiness：版本是否命中模板（真模板路径，命中才给 3）
nuclei -u "http://<TARGET>:<PORT>" -t http/cves/ -tags <PRODUCT> -rl 20 -c 5
# 判 cost：只读确认（HEAD 不改数据）
curl -s -I --max-time 6 "http://<TARGET>:<PORT>/" | head -8
# 未授权数据库面：只读探测，不改任何键
redis-cli -h <TARGET> -p 6379 --no-auth-warning PING
curl -s --max-time 6 "http://<TARGET>:9200/_cat/indices?v" | head -10
# 出口维度：换 <VPS> 中转复测同一目标，分清「没开」与「出口被过滤」
ssh -o BatchMode=yes -o ConnectTimeout=6 <VPS> 'curl -s -o /dev/null -w "%{http_code}\n" --max-time 6 "http://<TARGET>:<PORT>/"'
# 带外维度：有回连才认 SSRF/盲打类面的 potential
curl -sk -o /dev/null -w '%{http_code}\n' --max-time 8 "http://<TARGET>:<PORT>/?url=http://<COLLAB>/probe-<RAND>"
```

三字段落库（每资产一次，覆盖式更新）：

```
redteam_asset_assess {
  asset_id: <ID>,
  priority: "high",
  potential: "server-host+db-credential（nginx 1.18 + Redis 6379 未授权）",
  reason: "6379 PING 回 PONG 且 INFO 可读 → 未授权配置面 → db-credential；同机 8080 为若依后台",
  assessed_by: "assess"
}
```

算分与出表（脚本直接跑）：

```bash
cat > /tmp/triage.csv <<'CSV'
ip,port,fingerprint,potential,easiness,cost
<IP>,6379,"Redis 7.4 未授权",2,3,0
<IP>,8080,"Ruoyi 后台登录",3,1,0
<IP>,88,"域控 Kerberos",4,1,1
<IP>,443,"Citrix NetScaler",3,3,2
CSV
python3 - <<'PY'
import csv
rows=list(csv.DictReader(open('/tmp/triage.csv')))
for r in rows:
    p,e,c=int(r['potential']),int(r['easiness']),int(r['cost'])
    r['score']=p*2+e-c
    r['priority']='high' if r['score']>=8 else ('medium' if r['score']>=5 else 'low')
for r in sorted(rows,key=lambda x:(-x['score'],-int(x['potential']))):
    print(f"{r['priority']:<6} {r['score']:>2}  {r['ip']}:{r['port']:<5} {r['fingerprint']}")
PY
```

```powershell
Import-Csv C:\Windows\Temp\triage.csv | Select-Object *, @{n='score';e={[int]$_.potential*2+[int]$_.easiness-[int]$_.cost}} | Sort-Object score -Descending | Format-Table
```

排序表模板（写进 `plan/TRIAGE.md`，按分排序）：

```bash
SLUG="$(date -u +%Y%m%d)-<TARGET>"; OUT="$HOME/.dsh/tgsec-kb/engagements/$SLUG/plan/TRIAGE.md"
printf '| 序 | 资产 | potential | easiness | cost | 分 | 档 | reason（证据 → 判什么 → code） | 第一条命令 |\n|---|---|---|---|---|---|---|---|---|\n| 1 | <IP>:<PORT> | 3 | 3 | 2 | 7 | medium | <指纹> → <判什么> → <code> | `nuclei -u http://<IP>:<PORT> -t http/cves/ -tags <PRODUCT>` |\n' >> "$OUT"
sed -n '1,5p' "$OUT"
```

排不进去的资产单列一段「暂不投入」，每条一句停的理由（超出范围 / 无攻击面 / 要凭据先放着 / 蜜罐迹象）。

### 补充：offensive-fast-checking 的可执行细节

> 源卡 `hermes-skills/security/offensive-fast-checking/SKILL.md`（24173 B）已并入本卡；以下是从该卡命令面提炼的可执行细节。

## 四、升级路径表

| 拿到什么 | 下一步 | 交给谁 |
|---|---|---|
| high + 未授权数据库/中间件 | 只读验证 → 评估数据量 → 拿权限 | `db-privesc` → `api-bulk-dump` |
| high + 版本命中已知漏洞 | 直接打 Nday | 命中卡（`deserialization-java` / `sqli` / `vpn-edge-appliance`） |
| high + 后台登录口 | 先做认证 oracle，别盲爆 | `auth-oracle-enum` → `credential-attack` |
| medium + 只有登录页 | 找入口，不耗在口令线 | `content-discovery` → `admin-panel-gate` |
| 有凭据 | 先验证再横向 | `lateral-movement` |
| 有集权系统（域控/虚拟化/CI） | 直上集权路径 | `ad-domain-dominance` / `virtualization-hypervisor` / `ci-cd-supply-chain` |
| low 但同 C 段/同证书有邻近资产 | 先扩面再回头排 | `asset-family-expansion` |
| 全部 low | 资产测绘不全，回头补 | `content-discovery` / `js-spa-api-contract` |
| 排完序准备开工 | 过阶段门再派活 | `phase-gate` |

## 五、常见假阴性

1. **按端口数量排序**：域控 `88/389/445` 只有三个端口，却对应 `central-system` 500 分；端口多的杂站被排到前面，高价值面被埋。
2. **给 403 的资产 `easiness=0`**：拦截页不等于没有攻击面，这类该走 `waf-id-baseline` 判是不是规则拦截，不是直接降档。
3. **默认查询只取 `scope=external`**：内网段资产不进排序表，等于内网面在计划里不存在。
4. **Nday 命中但 `reason` 空着**：复查时看不到依据，中等档被静默丢进「暂不投入」。
5. **蜜罐当高优**：端口组合自相矛盾（老版本 banner 配 root 空口令的 3306），先做归属核对再投入。
6. **只看「当前有没有洞」**：能拿隧道的资产（边界/代理/CI）价值高于只读一条记录的点，漏掉它会把整条内网线放掉。

## 六、清理与留痕

- `plan/TRIAGE.md` 每次重排加一段版本头（时间 / 变化原因 / 谁改），旧版进 `plan/history/`。
- 每档 `reason` 保留原始证据行（响应头前 3 行、banner、指标数），复查与报告可直接引用。
- 改序必留一行理由：`v2: 1↔3 对调——8080 实测为 Ruoyi 后台且 actuator 未授权`。
- 探测只做只读（`HEAD`/`GET`/`PING`/`INFO`），不写键、不落文件；探测过的端口记进 `redteam_asset_test` 的 `test`。
- 排序表里的凭据只写「已获取（见凭据库 id）」，明文不进计划文件。

## 七、与相邻卡分工

`priority-triage` 只排顺序、不判漏洞真假：真假归 `evidence-gate`，扩面归 `asset-family-expansion`，单资产逐项深挖归资产梳理与漏洞发现角色，本卡不替它们动手。

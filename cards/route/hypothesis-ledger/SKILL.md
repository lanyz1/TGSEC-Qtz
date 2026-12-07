---
name: hypothesis-ledger
aliases: ["开几条线并行怎么记线索", "打两小时没进展先记一下", "同一个接口别重复打了", "怀疑被限流了记下来"]
description: >-
  多假设并行、长任务（>2 小时）、上下文要满、三条线同时跑时用。触发：用户说「并行开几条线」
  「别丢线索」「刚才那条疑点记一下」「卡了 20 分钟了」，或 agent 开始重复打同一个接口、
  把自己的限流现象当成目标在限流、同一假设证伪后又重开。产出：append-only 假设账本 ledger.jsonl
  + 每条假设的判真伪最小请求 + 失败原因与重访条件。
group: route
chain_stage: ⓪ 全域 · 长任务与多假设
absorbed:
  - hypothesis-ledger 的账本与三证强制段
  - ai-swarm-command 的升级阶梯 / 事实图 / 情报横传段
  - 案卷 STATUS 的硬指标三否写法
version: 1.0.0
---

# 假设账本（多假设并行不丢线索）

长任务唯一的失败模式不是打不穿，是**记不住**：换人换面之后，同一个洞被当新洞重打、已证伪的假设被重开、
自己的进程被当成对方在限流。本卡用一张 append-only 表把「谁在什么状态下等什么证据」钉住。

## 一、触发信号

- **用户话术**：「并行」「别丢线索」「记一下这个疑点」「卡了 20 分钟」「上下文快满了」「换人接着打」。
- **症状**：同一 URL 第二轮又打一遍；同一假设第 3 次「重新确认」；开始靠回忆说「上次好像返回过 200」。
- **量级门槛**：**≥2 条独立假设**或**单目标耗时 >2 小时**才建账本；单洞单假设走专卡 + `STATUS.md`，别为一张表开一套流程。
- **报错 / 返回码**（进账本时直接抄原始值，不要转述）：`200` `201` `302` `401` `403` `404` `500` `000`（超时/连不上）；
  `x-ratelimit-remaining: 0`；`429`；`EOF`；`connection reset`；`WAF 403` 页指纹。
- **参数名**：目标侧的 `id=` `userId=` `tenantId=` `file=` `status=` `orderId=`；本卡侧的 `claim` `disprove_if` `role` `effect` `state` `revisit_if`。

## 二、判据（四档：假设本身怎么算成立）

| 级别 | 判定 | 门槛（缺一条就降档） |
|---|---|---|
| `confirmed` | 假设成立 | **三条独立证据**：`observation`（一手观察，带 artifact 路径）+ `reproduction`（同结果可重复一次的探测输出）+ `impact`（写出影响：拿到什么权限档位 / 多少条数据 / 能到哪台） |
| `unverified`（`provisional`） | 只有 1–2 条证据 | 只进账本，不进报告；不许写「已确认」 |
| `hint` | 只有报错文案、指纹、单次 200 无内容、别人的口述 | 记来源（文件/行号 + 原始输出），`state=probe` |
| `false-positive`（`killed`） | 反证出现：`disprove_if` 条件被观察到 | 记 `fail_reason` + `revisit_if`；**不删假设**，只改状态 |

硬门槛：`impact` 一栏必须能落到数字或档位（「后台管理员会话，实测可进用户管理页」/「导出 12,480 条」）；
写不出量级的假设最高只能 `unverified`。

### 补充：判真伪补充口径（旧版并入）

1. **3 轮无进展即 `deferred`**：一条假设连续 3 轮拿不到新证据（不是「看着没戏」），强制转 `deferred` 并写死因——不许靠临场感觉一直挂着；重开要有新凭据或新入口这类硬触发。
2. **多假设同场时「先命中先赢」**：领域信号（报错、指纹、返回码）按表的顺序匹配，**第一条命中就定攻击面**，不并行猜；只有前一假设被 `killed` 才轮到下一条。
3. **单点单洞不建账本**：单目标单假设走专卡 + `STATUS.md`；账本是给「≥2 条独立假设」或「单目标 >2 小时」用的，别为一张表开一套流程。
4. **旧名 `pentest-redteam` 指向本卡**：这个伞形名已并入，遇到旧引用按本卡解析，不要再去另找一张"红队总卡"。

## 三、命令

```bash
# 0) 建账本（一个案卷一份，append-only；Windows Git Bash 与 Linux 通用）
CASE=runs/case-<靶标简称>; LEDGER=$CASE/ledger.jsonl
mkdir -p "$CASE"; : >> "$LEDGER"; wc -l "$LEDGER"
```

```bash
# 1) 记一条假设（每条四要素：claim / scope / disprove_if / revisit_if）
CASE=runs/case-<靶标简称>; LEDGER=$CASE/ledger.jsonl
cat >> "$LEDGER" <<'JSON'
{"ts":"2026-12-03T09:10:11Z","id":"H-01","owner":"recon","state":"probe",
 "claim":"后台 /api/admin/users 未做角色校验，普通 token 可读全量手机号",
 "scope":"https://<TARGET>","disprove_if":"普通 token 返回 403 且响应体为统一鉴权页",
 "probe":"GET /api/admin/users?page=1&size=20 带普通 token","fail_reason":"","revisit_if":"",
 "evidence":[]}
JSON
grep -o '"state":"[a-z-]*"' "$LEDGER" | sort | uniq -c     # 状态盘点
```

```bash
# 2) 判真伪的最小请求：一条假设只花一条请求，四态分开记
CASE=runs/case-<靶标简称>
probe() {  # $1=假设id $2=URL $3=额外 curl 参数（可空）
  id="$1"; url="$2"; shift 2
  out="$CASE/probe-$id.body"; tr="$CASE/probe-$id.trace"
  read -r ts code size <<<"$(date -u +%FT%TZ) $(curl -sS -o "$out" -D "$CASE/probe-$id.hdr" \
      -w '%{http_code} %{size_download}' -m 15 --trace-ascii "$tr" "$@" "$url" 2>>"$CASE/probe-err.log")"
  printf '%s\t%s\tcode=%s\tsize=%s\t%s\n' "$ts" "$id" "$code" "$size" "$url" | tee -a "$CASE/probe-index.tsv"
}
probe H-01 'https://<TARGET>/api/admin/users?page=1&size=20' -H 'Authorization: Bearer <低权TOKEN>'
# 四态读法（写进 evidence，别只记 code）：
#   2xx + body 含他人字段  → supports（摘 20 条样本里的 2 条做 reproduction）
#   2xx + body 是空壳/登录页 → 不是洞：改判 hint，记 fail_reason="200 空壳"
#   401/403 且鉴权页统一    → 触发 disprove_if → killed
#   000/超时/reset          → inconclusive：隔 60s 重试一次，仍 000 记网络层原因
```

```bash
# 3) 记证据（role 只能是 observation / reproduction / impact）
CASE=runs/case-<靶标简称>; LEDGER=$CASE/ledger.jsonl
cat >> "$LEDGER" <<'JSON'
{"ts":"2026-12-03T09:14:02Z","id":"H-01","evidence":[{"role":"observation","effect":"supports",
 "artifact":"runs/case-x/probe-H-01.body","summary":"返回 20 条记录，含 userId 与手机号字段"}]}
JSON
```

```bash
# 4) 状态迁移（只追加新行，靠最后一行取值；不由人脑记忆）
CASE=runs/case-<靶标简称>; LEDGER=$CASE/ledger.jsonl
cat >> "$LEDGER" <<'JSON'
{"ts":"2026-12-03T09:31:40Z","id":"H-01","state":"unverified",
 "note":"observation+reproduction 齐，impact 未量化 → 不许写 confirmed"}
JSON
# 从后往前取某假设的最新状态
grep '"id":"H-01"' "$LEDGER" | grep -o '"state":"[a-z-]*"' | tail -1
```

```bash
# 5) 失败原因必记（不记 = 下一个人原样重打一遍，白烧噪声预算）
CASE=runs/case-<靶标简称>; LEDGER=$CASE/ledger.jsonl
cat >> "$LEDGER" <<'JSON'
{"ts":"2026-12-03T10:02:00Z","id":"H-02","state":"killed",
 "fail_reason":"PUT /api/user/profile 对 role 字段静默丢弃（响应 200 但回读 role 未变），非 mass assignment",
 "revisit_if":"拿到 /api/v2/user/settings 的写权限，或发现 role 由 JWT claim 决定时重开"}
JSON
```

```bash
# 6) 卡住时的升级阶梯（时间到就换将，不靠临场感觉）
#   0-10min  下战术指令：换哪个参数 / 试哪个 payload（具体到值，不说“加油”）
#   10-20min 派第二条线，角度必须不同（黑盒 vs 源码 / 换端口 / 换漏洞类）
#   20-30min 上高配重打一次，只给当前卡住的目标
#   30-45min 仍卡 → state=deferred，写死因进 parked 列表；只有 endgame 才重开
sat() { grep -c "\"id\":\"$1\"" "$LEDGER"; }
```

```bash
# 7) 每轮收口：三否 + 线索移交（硬指标三否防止下个会话拿中间成果冒充终局）
CASE=runs/case-<靶标简称>
cat >> "$CASE/STATUS.md" <<'MD'

## 轮次 <N> · <UTC 时间>
- 硬指标三否：生产库 ❌ / 后台 ❌ / root ❌
- 活跃假设：H-01 unverified（缺 impact 量化）、H-03 probe
- 已判死：H-02 killed（role 静默丢弃），重访条件见 ledger
- 下一步优先级：先补 H-01 的导出量证明，再换 H-04（越权到管理接口）
MD
tail -20 "$CASE/STATUS.md"
```

## 四、升级路径表

| 拿到什么 | 下一步 | 交给谁 |
|---|---|---|
| 三条证据齐、影响可量化 | 走证据闸，过闸才允许对外写「已确认」 | `evidence-gate` |
| 假设成立且已拿到凭据 | 凭据复用到下一跳，别在账本里反复确认 | `host-credential-harvest` |
| 假设成立且实现是字段级污染（role/tenantId） | 横向改字段验证归属与角色边界 | `idor-bola` / `mass-assignment-role` |
| 假设 killed 且原因是「参数不生效」 | 换参数位置与编码再验一次，再判死 | `phase-gate` |
| 独立假设 ≥3 条要并行 | 拆成派单简报，一条线一个智能体 | `engagement-handoff` |
| 卡 30 分钟仍无进展 | 停放并写死因，换面；顺带记录缺什么打法 | `skill-retrieval` |
| 收工 / 切新目标 | 账本留档，进程与监听清零 | `cleanup-verify` |

## 五、常见假阴性（这几种会把真洞判成假）

1. **一次 200 就判真、一次 403 就判假**：`200` 可能是登录页/空壳 JSON；`403` 可能是 WAF 规则命中而非接口不存在——先看响应体与响应头指纹，再决定 supports / disprove。
2. **等不到带外回连就判死**：DNS/HTTP 回调有缓存与重试延迟，60 秒内没到不等于不存在；至少等 3 分钟并换一个唯一前缀重发。
3. **把自己的并发读成对方在限流**：旧脚本的历代版本、改名继任者、每轮调试残留的观察者会叠在同一出口上，`x-ratelimit-remaining` 会从 3 直接跳到 0——先按 `cleanup-verify` 确认 0 进程再测配额。
4. **只在一种编码/一种方法上失败就判死**：换 `GET/POST`、换 body/query 位置、换 `Content-Type`、换大小写与数组写法（`id=1` vs `id[]=1`）。
5. **假设证伪后立刻删记录**：删了就没有 `revisit_if`，新凭据到手时没人知道该重开哪一条。
6. **impact 写「可能影响大量用户」**：没数字就等于没证据，这条假设永远停在 unverified。

## 六、清理与留痕

- `ledger.jsonl` **只追加**：不改写、不删行、不重排；`killed` 与 `deferred` 都必须带 `fail_reason` 与 `revisit_if`。
- 不进账本的东西：明文口令/token（写 `artifact` 路径指向 `runs/` 下的证据文件）、整段响应体（存文件，账本只摘 1 行）。
- 每轮结束追加 `STATUS.md` 一段（追加用两步写法，禁止 `open(f,'w')` 一次性重写，会把整份台账截断成只剩新增）。
- 探测产物按 `probe-<id>.body/.hdr/.trace` 命名归档，随案卷保留；临时 `probe-err.log` 收口时并入证据目录。

## 七、与相邻卡分工

- `evidence-gate`：判「能不能对外说已确认」；本卡只管「同时多条假设怎么不丢、怎么判死」。
- `engagement-handoff`：把账本状态翻成派单简报与交接文档；本卡不写任务书。
- `phase-gate`：换面时机与噪声预算；本卡提供换面依据（哪条假设已判死、哪条还缺证据）。

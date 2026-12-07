---
name: data-quality-verify
aliases: ["导出的行数对不上", "报告里数据量写不实", "翻到后面几页没新数据"]
description: >-
  数据到手、要写"拿到了多少"时用。触发：导出文件躺在目录里、`total` 与落盘行数对不上、
  xlsx 里手机号变成整数、列看起来全空、分页翻到某页开始 0 新增、报告要写数据量却写不实。
  四项校验（条数 / 去重 / 字段完整性 / 脱敏对照）全部自证，输出"文件 + 行数 + 关键列 + 覆盖率分母"。
group: postexp
chain_stage: ⑪ 拿权后·数据
absorbed:
  - admin-dataset-pull-integrity 的判断段（信封形状 / total 口径 / xlsx 整数 / 图关系表 / 快照 vs 生产）
  - admin-console-export
  - api-bulk-dump 的完整性断言段
  - 交付口径（文件 + 行数 + 关键列 + 覆盖率分母）
version: 1.0.0
---

# 数据质量校验（把"多少条"变成可自证的数字）

## 一、触发信号

- 导出/抓取文件已落盘：`.csv` / `.xlsx` / `.jsonl` / `.tsv`，或者一张导出任务返回 `status=1` 且 `file_size>0`。
- 计数异常：`total>0` 但取不到行；`len(rows) != total`；分页翻到某页起连续 0 新增。
- 类型异常：手机号 / 卡号 / 身份证列在 xlsx 里读成 `int`（`len(v)==11` 全假）。
- 字段异常：某列非空率 0% 但源接口明明有值；同一实体在不同表里字段数不一致。
- 短语级信号：报告里写成"获取了全部用户数据""导出整库""覆盖全网"——出现这类措辞就是没做校验。

## 二、判据

| 级别 | 判定 | 门槛 |
|---|---|---|
| `data-verified` | 四项全过：① 落盘行数 == 服务端声称（`total` 或 `count(*)`）② 唯一键去重后 == 原行数 ③ 关键列非空率 ≥ 阈值 ④ 脱敏对照抽样能一一对上 | 四项都要有命令输出截图/日志，不看"我觉得" |
| `data-partial` | 行数对得上但有重复、或字段有空缺但已量化 | 报"行数 N，去重后 M，关键列缺失 x%" |
| `data-hint` | 只有样本（3–50 行），没有总数或没有分母 | 只能说"抽样确认可读" |
| `false-positive` | 拿快照库当生产全量；把 `total`（含过滤条件的计数）当全库；把 `subsidy_amount` 这类虚拟配额加进真实资金规模 | 记分母与口径，重写结论 |

硬门槛：**四个数必须同时出现在交付表里**：文件路径、行数（去重后）、关键列清单、覆盖率分母。
缺分母的"多少条"一律不许进报告——`49,264` 到底是全量还是某个快照，这是复核第一个会问的问题。

## 三、命令

### 3.1 校验一：条数（三个数自洽）

```bash
# 服务端声称
mysql -h <DBHOST> -u '<USER>' -p'<PASS>' -N -e "select count(*) from <DB>.<TABLE>;" | tee /tmp/n.server
# 落地文件真实行数（去掉表头；tsv/csv 都适用）
tail -n +2 /srv/data/<TABLE>.tsv | wc -l | tee /tmp/n.local
# 接口面：total 与实取行数分开看
curl -sS -H "Authorization: Bearer <TOKEN>" "https://<TARGET>/api/admin/<RES>?page=1&per_page=100" \
  | jq '{total: .data.total, rows: (.data.data|length), page: .data.current_page}'
# 三数比对
paste /tmp/n.server /tmp/n.local | awk '{printf "server=%s local=%s %s\n",$1,$2,($1==$2?"MATCH":"MISMATCH")}'
```

判据：`MATCH` 才算条数过。`MISMATCH` 先分清是**截断**（服务端分页上限）还是**漏取**（解析路径错）。
分辨方法：连续翻页直到 0 新增，把每页行数累加；累加值 == 落地行数但 != `total` ⇒ 服务端截断（`total` 不等于可翻页上限）。

### 3.2 校验二：去重（唯一键必须事先定）

```bash
# 定唯一键（按业务：user_id / order_no / (id_card, created_at)），然后算重复
awk -F'\t' 'NR>1{print $1}' /srv/data/<TABLE>.tsv | sort | uniq -d | wc -l | tee /tmp/dup.keys
awk -F'\t' 'NR>1{print $1}' /srv/data/<TABLE>.tsv | sort -u | wc -l | tee /tmp/n.uniq
paste /tmp/n.local /tmp/n.uniq | awk '{printf "rows=%s uniq=%s dup=%s\n",$1,$2,$1-$2}'
# 复合键
awk -F'\t' 'NR>1{print $3"|"$7}' /srv/data/<TABLE>.tsv | sort | uniq -d | head -20
# 跨页重复（分页抖动最常见）：按整行哈希找
tail -n +2 /srv/data/<TABLE>.tsv | md5sum | cut -d' ' -f1 > /dev/null
tail -n +2 /srv/data/<TABLE>.tsv | sort | uniq -d | wc -l
```

判据：`dup=0` 才算过；有重复要么重取（按唯一键 `order by` 稳定分页），要么在表里保留一列 `dup_reason` 并在交付里写明去重后行数。

### 3.3 校验三：字段完整性（非空率 + 类型 + 口径）

```bash
# 每列非空率（tsv：$1..$N 按实际列数展开）
awk -F'\t' 'NR>1{for(i=1;i<=NF;i++){tot[i]++; if($i!="") ok[i]++}}
  END{for(i=1;i<=NF;i++) printf "col%d nonnull=%.2f%%\n", i, 100*ok[i]/tot[i]}' /srv/data/<TABLE>.tsv
# 关键列长度自证（手机号 == 11 位全数字）
awk -F'\t' 'NR>1 && $5 ~ /^[0-9]{11}$/{n++} END{printf "valid_phone=%d\n", n}' /srv/data/<TABLE>.tsv
# xlsx 直读：先统一转字符串再判长度（否则整列被判缺失）
python3 - <<'PY'
import openpyxl
ws = openpyxl.load_workbook('/srv/data/<FILE>.xlsx', read_only=True)['Sheet1']
rows = list(ws.iter_rows(values_only=True)); hdr, body = rows[0], rows[1:]
pi = [i for i,h in enumerate(hdr) if h and '手机' in str(h)][0]
vals = [str(r[pi]).strip() for r in body if r[pi] is not None]
print('rows', len(body), 'nonnull', len(vals), 'len11', sum(1 for v in vals if len(v)==11))
PY
# 结构化字段解析成功率（JSON 列）
jq -r '.data[] | .extra' /srv/data/<FILE>.jsonl 2>/dev/null | jq -e . >/dev/null 2>&1 && echo "JSON_OK" || echo "JSON_BROKEN"
```

判据：关键列非空率 ≥ 95%（低于此值先查解析路径，不要写成"目标数据缺失"）；长度/格式类列用正则自证一遍。

### 3.4 校验四：脱敏对照（打码值 vs 真实值必须能对上）

```bash
# 后台列表页显示打码（138****8888），导出文件是明文 —— 抽样对照 5 条
curl -sS -H "Authorization: Bearer <TOKEN>" "https://<TARGET>/api/admin/users?page=1&per_page=5" \
  | jq -r '.data.data[] | [.id, .phone_masked, .real_name_masked] | @tsv' | tee /tmp/masked.tsv
awk -F'\t' 'NR==FNR{m[$1]=$2; next} ($1 in m){printf "%s\tmasked=%s\tplain=%s\n",$1,m[$1],$3}' \
  /tmp/masked.tsv /srv/data/<TABLE>.tsv | head -10
# 判定：打码串的前缀 + 后四位必须与明文一致（不一致 = 不是同一套库 / 时点不同）
awk -F'\t' 'NR>1{p=substr($3,1,3); s=substr($3,length($3)-3);
  if (index($2,p)==0 || index($2,s)==0) print "MISMATCH\t"$0}' /tmp/masked.tsv
```

判据：抽样 10 条里前缀与后四位全部对得上 → 同一套库同一时点；出现 `MISMATCH` 就记"快照口径不一致"，报告里必须标时点。

### 3.5 交付表（每轮固定格式，缺列不许交付）

```bash
cat > /srv/data/<TABLE>.meta.md <<'EOF'
| 项 | 值 |
|---|---|
| 文件 | /srv/data/<TABLE>.tsv（sha256: <HASH>） |
| 行数（原始） | <N> |
| 行数（去重后） | <M>（唯一键：<KEY>） |
| 关键列 | id / phone / id_card / created_at |
| 覆盖率分母 | 服务端声称 total=<T> / 实取 <N>，覆盖 <p>% |
| 口径与时点 | 生产 / 快照 <YYYY-MM-DD HH:MM> |
| 校验结论 | data-verified / data-partial（<理由>） |
EOF
sha256sum /srv/data/<TABLE>.tsv >> /srv/data/<TABLE>.meta.md
```

## 四、升级路径

| 拿到什么 | 下一步 | 交给谁 |
|---|---|---|
| 四项全过 | 写达成证明、进报告 | `evidence-index` |
| 行数对得上但有重复 | 按唯一键稳定分页重取 | 本卡 §3.2；取数形态归 `api-bulk-dump` |
| 字段非空率异常低 | 回查解析路径（`data.data` vs `data.list`） | 本卡 §3.3 |
| 打码与明文对不上 | 判"快照 vs 生产"，标时点 | 本卡 §3.4 |
| 数据量远小于预期 | 查是不是只导了一个过滤条件 | `admin-console-export` |
| 需要补全字段（多接口各一半） | 按主键 join 拼装 | `data-join-assembly` |

## 五、常见假阴性（这五条会把好数据判成坏数据）

1. **把 `total` 当可翻页上限**：服务端常在 5 万行处截断；`total=132,405` 而实取 50,000 是**服务端限制**，不是你没权限。判据是"连续 0 新增"。
2. **行在 `data.data` 却按 `data.list` 取**：`total` 正常、行恒空——这是解析路径错，不是没权限。先 `print(r.text[:400])` 看真实形状。
3. **xlsx 读成 `int` 判缺失**：手机号列整数化后 `len(v)==11` 全假，整表被记成"无手机号"（实测 49,257 行全中招）。统一 `str(v).strip()`。
4. **不带过滤参数就取**：部分表不带 `status` 回 `total=N` + `data:[]`；`status=0/1/2` 各拉一遍再并集，别判"表是空的"。
5. **`GET` 回 405 判端点不存在**：`405 Supported methods: PUT` 说明端点活着、只是要换方法；按 `Allow` 头切。
6. **把虚拟配额当真实资金**：`subsidy_amount`（国家补贴配额）与 `deposit_amount`（用户真出钱）差三四个数量级是设计如此；加在一起 = 把虚数写成实数。

## 六、清理与留痕

- 校验脚本与输出全部落盘（`/srv/data/<TABLE>.verify.log`），校验结论必须能被第三人重跑复现。
- 中间文件（抽样、临时库、去重清单）交付前删；原始导出文件与哈希固化（`chattr +i` 或对象存储 lock）。
- 交付表里**分母与时点必须写死**：`49,264 / 84,663（58%）`、`快照 2026-03-11T02:00Z`。写"全量"之前先看分母。
- 发现自己跑出的噪声记录（同一个账号上万条失败登录）要按 `admin_name`/来源 IP 先剔除，别把自有测试号算成对方活动。

## 七、与相邻卡的分工

`exfil` 保证字节完整搬回来，本卡保证**搬回来的东西语义正确、口径写实**；报告排版归 `evidence-index`。

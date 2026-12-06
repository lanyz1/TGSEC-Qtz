---
name: admin-console-export
aliases: ["后台导出按钮怎么用全", "导出全表行数对不上", "后台导出面收割工序卡是干什么的"]
description: >-
  后台导出面收割工序卡。触发：已进后台（低权也算）且页面有导出/export 按钮；或手里有一个「看着是空的」
  xlsx / 只有表头的导出结果；或列表接口对低权号只回 1-2 行但你怀疑导出走独立 SQL。产出：全部
  导出端点清单 + 每张表落盘行数与字段 + 字段断链回查（图片/ID → 人）+ 三数完整性校验。
group: biz
chain_stage: ⑪ 拿权后·后台导出
absorbed:
  - admin-panel-export-harvest §一 端点枚举 / §二 inlineStr / §四 三数验收
  - admin-console-data-extraction §1 SPA chunk 路由 / §2 操作日志路由表 / §3 类型白名单
  - admin-dataset-pull-integrity §3 导出管线 / §5 xlsx 整数 / §8 快照 vs 生产
version: 1.0.0
---

# 后台导出面收割（导出端点 → xlsx 解析 → 断链回查 → 完整性）

## 一、触发信号

- 后台 UI 有「导出 / 导出 Excel / export / 下载报表」按钮，或导出任务列表页（`ExportTaskList`）。
- 已拿到后台 token（任意权限级），而列表 `/xxx/list` 对你只返回 1–2 行 —— 这是最好的前提，因为**导出接口常常不套 dataScope**，只校验按钮权限（`xxx:export`），不拼数据范围条件。
- 手里 xlsx：`sharedStrings.xml` 只有 137 字节、`len(shared_strings)==0`、`openpyxl iter_rows(values_only=True)` 全是 `None`。
- 接口回 `200` 但 `Content-Type: application/json`（导出任务受理，不是文件）；或对不认识的 `type` 回 `422 选择的 type 无效`（说明白名单是枚举，能从 chunk 里读）。

## 二、判据（三个数字必须对上）

| 级别 | 门槛 | 记什么 |
|---|---|---|
| `export-confirmed` | 三数自洽 + 有穿透价值：① 文件数据行数（总行 − 表头行）== 同模块 `/list?pageSize=1` 的 `total` ② 唯一主键数 == 数据行数 ③ 至少一列是可回查的明文 PII（11 位手机号 / 18 位证件号 / 卡号），且能按该值在会员侧读出对应实体 | 文件路径 + 行数 + total + 唯一键数 + 一条回查样例（值 → 接口 → 响应字段） |
| `export-unverified` | 拿到 xlsx 但行数远小于 `total` 且未归因（分页/过滤/快照/截断四者之一）；或只解出表头 | 已解析行数 / total / 未归因说明 |
| `export-hint` | 端点存在且返回 xlsx 字节流，但 0 数据行；或 `type` 白名单已读到但未全部跑 | 端点 + 枚举清单 + 字节数 |
| `false-positive` | ① 导出的是**字典/地区/配置**公共表（无自然人字段）② PII 列已实际打码且站内没有明文回查口 ③ 导出的是某时点**快照库**而你写成「实时全量」 | 写明数据性质或口径修正 |

硬门槛：**「行数对得上」必须给分母**。导出接口往往不返回 `total`，分母来自同模块 `/list?pageSize=1`；分母缺失的「导出 1120 行」不许进报告。

## 三、命令

### 3.1 枚举导出端点（别只点页面上的按钮）
```bash
# ① OpenAPI / swagger 里往往有前端没暴露的 export
curl -s 'https://<TARGET>/prod-api/v3/api-docs' -H 'Cookie: <ADMIN_COOKIE>' | jq -r '.paths|keys[]' | grep -iE 'export|download|excel|csv|report' | sort -u
# ② SPA bundle 抠 export 路由，再逐 chunk 抓「页面 → 接口」映射
curl -s 'https://<TARGET>/assets/index-<HASH>.js' -o /tmp/index.js
grep -oE '"/[a-z0-9-]+/[a-zA-Z]+/(export|download|exportData|exportExcel)"' /tmp/index.js | sort -u
grep -oE '"\./[A-Za-z0-9_-]+-[A-Za-z0-9_-]+\.js"' /tmp/index.js | tr -d '"' | sort -u > /tmp/chunks.txt
while read -r c; do curl -s "https://<TARGET>/assets/${c#./}" -o "/tmp/chunk_$(basename "$c")"; done < /tmp/chunks.txt
grep -lE 'export|download|backup' /tmp/chunk_*.js | while read -r f; do echo "== $f"; grep -oE '"/[a-z][a-z0-9-]{3,40}"' "$f" | tr -d '"' | sort -u | tr '\n' ' '; echo; done
```
RuoYi 系实测一次能列出 15+ 个：`user / kyc / withdrawRecord / rechargeRecord / fundDetail / fundStatistics / coupon / plan / product / vip / feedback / message / authorizationCode`。

### 3.2 操作日志 = 路由字典；类型白名单从 chunk 读
```bash
# 翻 40 页操作日志取 path 去重（实测单站 1,218 条真实路由，含前端没暴露的）
for p in $(seq 1 40); do curl -s "https://<TARGET>/api/admin/operation-logs?page=$p&per_page=100" -H 'Cookie: <ADMIN_COOKIE>' | jq -r '.data.list[]?.path'; done | sort | uniq -c | sort -rn | head -60
# 白名单写死在导出页 chunk 的 i18n 映射里，猜一个回一个 422
grep -oE '(users|recharge_orders|withdraw_orders|credit_logs|operation_logs|user_team)\s*:' /tmp/chunk_ExportTaskList-*.js | sort -u
# 导出任务链路：受理 → 轮询（status=1 且 file_size>0 才算好）→ 下载并验真
TASK=$(curl -s -X POST 'https://<TARGET>/api/admin/exports' -H 'Cookie: <ADMIN_COOKIE>' -H 'Content-Type: application/json' -d '{"type":"users"}' | jq -r '.data.task_id')
curl -s "https://<TARGET>/api/admin/exports?per_page=50" -H 'Cookie: <ADMIN_COOKIE>' | jq -r --arg t "$TASK" '.data.data[]?|select(.id==$t|tostring)|"\(.status) \(.file_size)"'
curl -s -D /tmp/h.txt "https://<TARGET>/api/admin/exports/$TASK/download" -H 'Cookie: <ADMIN_COOKIE>' -o /tmp/export_users.xlsx
grep -iE 'content-type|content-disposition' /tmp/h.txt; file /tmp/export_users.xlsx   # 必须是 Zip archive data
```
`status=2 ProcessExport attempted too many times` = 百万行级超限，加 filters 或拆表；`200 + JSON body` ≠ 成功。

### 3.3 xlsx 解析（三型单元格全吃 + inlineStr + 自动找表头）
```python
#!/usr/bin/env python3
# xlsx_dump.py <file.xlsx> —— inlineStr / 共享字符串 / 数字三型全吃；sharedStrings 为空也能读；自动找表头行
import sys, re, csv, zipfile
from xml.etree import ElementTree as ET
NS = '{http://schemas.openxmlformats.org/spreadsheetml/2006/main}'
def cidx(ref):
    n = 0
    for ch in (re.match(r'([A-Z]+)', ref or '') or [None, ''])[1]: n = n * 26 + ord(ch) - 64
    return n - 1
def sheets(p):
    z = zipfile.ZipFile(p); sh = []
    if 'xl/sharedStrings.xml' in z.namelist():
        for si in ET.fromstring(z.read('xl/sharedStrings.xml')).iter(NS + 'si'):
            sh.append(''.join(t.text or '' for t in si.iter(NS + 't')))
    for name in sorted(n for n in z.namelist() if re.match(r'xl/worksheets/sheet\d+\.xml$', n)):
        rows = []
        for row in ET.fromstring(z.read(name)).iter(NS + 'row'):
            cells = {}
            for c in row.iter(NS + 'c'):
                t, v, is_ = c.get('t'), c.find(NS + 'v'), c.find(NS + 'is')
                if t == 'inlineStr':                     # ← 唯一重要的分支：内联字符串
                    val = ''.join(x.text or '' for x in is_.iter(NS + 't')) if is_ is not None else ''
                elif t == 's': val = sh[int(v.text)] if v is not None and v.text else ''
                elif t == 'str': val = v.text if v is not None else ''
                elif v is None or v.text is None: continue
                else:
                    try: f = float(v.text); val = int(f) if f == int(f) else f
                    except ValueError: val = v.text
                cells[cidx(c.get('r'))] = val
            if cells: rows.append([cells.get(i, '') for i in range(max(cells) + 1)])
        yield name, rows
for name, rows in sheets(sys.argv[1]):
    if not rows: print(name, 'EMPTY'); continue
    hi = max(range(min(5, len(rows))), key=lambda i: sum(1 for v in rows[i] if str(v).strip()))
    hdr = [str(v).strip() for v in rows[hi]]; data = rows[hi + 1:]
    print(f'== {name} rows={len(data)} header_row={hi+1}\n   cols: {hdr}')
    for i, h in enumerate(hdr):
        if re.search(r'手机|电话|mobile|phone', h):
            v = [str(r[i]).strip() for r in data if i < len(r)]
            print(f'   col[{h}] nonempty={sum(1 for x in v if x)} len11={sum(1 for x in v if x.isdigit() and len(x)==11)}')
    out = f'{sys.argv[1]}.{name.replace("/", "_")}.csv'
    with open(out, 'w', newline='', encoding='utf-8') as w:
        cw = csv.writer(w); cw.writerow(hdr); cw.writerows(data)
    print('   ->', out)
```
```bash
python3 xlsx_dump.py /tmp/export_users.xlsx | tee <RUN>/08-export/users.parse.log
```
Excel 日期是序列号：`46333.2329` = `datetime(1899,12,30)+timedelta(days=v)` = 2026-11-07，不转换会被当成金额。

### 3.4 字段断链回查（图片/ID → 人）
```bash
# ① KYC 图是随机文件名 → verify-logs 一次全对号入座（不猜文件名、不用 OCR，实测 47,584 条全解）
curl -s 'https://<TARGET>/api/admin/verify-logs?page=1&status=1&limit=200' -H 'Cookie: <ADMIN_COOKIE>' \
  | jq -r '.data.data[]|[.user_id,.real_name,.id_card,.id_card_front]|@tsv' | tee <RUN>/08-export/kyc.tsv
# ② 图片 URL 还在不在桶里（实测 1,142 个只有 142 个活着 → 这个比例必须写进报告）
awk -F'\t' 'NR>1{print $4}' <RUN>/08-export/kyc.tsv | head -50 | while read -r u; do
  printf '%s %s\n' "$(curl -s -o /dev/null -w '%{http_code}' --max-time 8 "$u")" "$u"; done | sort | uniq -c | head
# ③ 会员侧免费答案：会员 token 打 /verify/status 直接回真名+证件+三张图
curl -s 'https://<TARGET>/verify/status' -H "Authorization: Bearer <USER_TOKEN>" | jq -c '.data'
# ④ 佣金/转账流水里嵌套的 from_user/to_user 常是完整 11 位明文（展示型列表才打码）
curl -s 'https://<TARGET>/api/commission/log?page=1&limit=100' -H "Authorization: Bearer <USER_TOKEN>" \
  | jq -r '.data.list[]?|"\(.from_user.phone)\t\(.to_user.phone)"' | awk -F'\t' '{n++; if($1 ~ /^[0-9]{11}$/) ok++} END{printf "rows=%d plain11=%d\n",n,ok}'
```
最后那行 `plain11` 是核心判据：**终端回显的星号不算数**（回显层会把 11 位号渲染成打码，数据其实是明文）。

### 3.5 完整性校验（三数 + 覆盖 %）
```bash
curl -s 'https://<TARGET>/api/admin/users/list?page=1&pageSize=1' -H 'Cookie: <ADMIN_COOKIE>' | jq -r '.data.total'   # 分母
python3 - <<'PY'
import csv, glob
for f in glob.glob('/tmp/export_users.xlsx.*.csv'):
    r = list(csv.reader(open(f, encoding='utf-8')))
    print(f, 'rows=', len(r)-1, 'uniq=', len({x[0] for x in r[1:]}), 'cols=', len(r[0]))
PY
```
三数不一致就说明被截断/分页/去重了，别交付。快照库与生产的差距单列一列：`快照 49,264 / 生产 84,663 / 覆盖 58.2%`。

## 四、升级路径

| 拿到什么 | 下一步 | 交给谁 |
|---|---|---|
| 全表 xlsx 落盘 | 条数/去重/字段完整性四项校验 | `data-quality-verify` |
| 多表（用户 × KYC × 流水 × 地址） | 用 `user_id` 拼成一条人员档案 | `data-join-assembly` |
| 低权号能导出全表（dataScope 被绕过） | 功能级越权，记 `:export` 权限来源 | `bfla-vertical` |
| 导出的图是随机文件名 | 用 verify-logs / 会员侧接口对号 | 本卡 §3.4 |
| 库备份下载恒回「文件不存在」 | 记死路，转导出/注入面，别死磕 | 本卡 §3.2 |
| 快照库与生产不一致 | 口径必须标「快照时点」 | `data-quality-verify` |

## 五、常见假阴性（最容易把「有一整表」判成「空表」）

1. **`sharedStrings.xml` 为空 ≠ 空表**（本卡存在的理由）：很多 Java 导出（RuoYi 默认 ExcelUtil / 部分 EasyExcel 配置）写的是 `inlineStr` 内联字符串，数据全在 `sheet1.xml` 里。`len(shared_strings)==0` / `openpyxl` 全 `None` 时**先按 §3.3 解一遍再下结论**。实测代价：连续两次把 1,120 行用户表、571 行 KYC 表判成空表汇报，第三次改用 inlineStr 才发现数据一直在文件里。
2. **数字型单元格是 `int`**：`openpyxl read_only` 读手机号/卡号列得到整数，`isinstance(v,str) and len(v)==11` 全判缺失（实测 49,257 行全记成「无手机号」而数据全在）。统一 `str(v).strip()` 后再判。
3. **表头不在第 1 行**：RuoYi 导出常见第 1 行是标题/空行，表头在第 2–3 行。先扫前 5 行找列名最多的那行（§3.3 的 `hi`）。
4. **导出只覆盖当前那套库**：快照副本 49,264 行 ≠ 生产 84,663 行，报数必须带覆盖 %；`total` 也不在导出接口里，别拿别的过滤条件的 total 当分母。
5. **`200 + JSON body` 被当成下载成功**：判据是 `Content-Type`（`application/vnd.openxmlformats-...`）+ `file` 输出 `Zip archive data` + 字节数 >0。
6. **只点页面按钮**：OpenAPI 与操作日志里还有一批前端没暴露的 export（`admins/export`、`ip-rules`、`payment-channels`）。三个来源全走一遍再收口。

## 六、清理与留痕

- 导出任务会在后端留记录（`exports` 表 + 操作日志）。结束把自己创建的导出任务列成表交业务方（`type`、时间、行数），**不自行删除任务记录**（删日志会破坏对方审计，也让自己证据消失）。
- 文件落 `08-export/<type>.xlsx` + `.parse.log` + `<type>.csv`；大文件 gzip，别把原 xlsx 与 CSV 双份留盘（每轮大文件操作前 `df -h /`）。
- 图片类字段**只落 URL/文件名映射表，不批量下图片**：会塞爆磁盘，且交付要的是能 join 的表。报告里每条导出四字段：端点、`type`、行数（去表头）、分母与覆盖 %。交付前删 `password / hash / token / salt` 列。

## 七、与相邻卡的分工

本卡只管「后台的导出按钮能出多少、出来的是什么、能不能回查到人」。列表接口直接翻页拖库交 `api-bulk-dump`；落盘后四项质量校验交 `data-quality-verify`；多表拼装与遮罩还原交 `data-join-assembly`；后台入口与登录面交 `admin-panel-gate`；低权能导出的权限定性交 `bfla-vertical`。

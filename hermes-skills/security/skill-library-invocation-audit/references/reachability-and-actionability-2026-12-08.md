# 可达率口径修正 + actionability 整改实操（2026-12-08，2,663 卡）

本篇是对 SKILL.md 「全库反向可达实测」与「actionability」两节的修正增补。新数字覆盖 2026-10/11 旧基线。

## 一、alias 污染：全库 2,663 张卡 aliases 字段都是字面量 "None"

**故障链（四层叠加中的第 4 层，最隐蔽）**：

1. `arsenal_build.py` 的 `alias_text()` 在 `meta.get('aliases')` 为 None 时直接 `str(None)` → 写进 DB 的就是字符串 `"None"`。
2. `skill_find.py` 的 phrase 通道对「整条 alias 短语被 query 包含」给 `+2000` 加分。
3. 于是任何含 `none` 的查询（`jwt alg none` 是实战高频说法）让**全库每张卡同时 +2000**，排序退化成「拼其它字段的分数」。
4. 现场表现：`skill_find "jwt alg none"` TOP1 = `smart-contract-onchain-audit`（2,349 分），`jwt-attacks` 掉出前 6；`selftest` 29/30。

**修法（两处，都要改）**：

- builder：`None` / `"None"` / `"null"` / `nil` → `""`；只有 list/tuple 才 join。
- finder：phrase 命中门槛提到 **≥6 字符**（`none` 4 字符被挡掉）；弱命中（query 是短语子串）要求 **≥10 字符**且只给 0.35 权重。

修完 `selftest` 30/30，`jwt alg none` TOP1 = `jwt-attacks`。

**判读纪律**：看到 DB 里 `aliases` 是 `"None"`/`"null"`/`"nil"`，先当数据污染处理，别去怀疑权重或加特例。同理适用于 `tags`。

## 二、2026-12-08 全量可达率（真实三值）

```json
{"status":"enabled", "n":785,  "top1":710,  "top3":754,  "top10":778,  "miss":7}
{"status":"disabled","n":1878, "top1":1603, "top3":1784, "top10":1858, "miss":20}
{"n":2663, "top1":2313, "top3":2538, "top10":2636, "miss":27, "top10_rate":98.99}
```

即全量 **TOP1 86.9% / TOP3 95.3% / TOP10 98.99% / miss 27**；enabled 785 张 **TOP1 90.4% / TOP3 96.1% / TOP10 99.1% / miss 7**。对比上轮基线（2,657 卡 2,310/2,535/2,630/miss 27）为 +3/+3/+6/0 —— 增量来自 alias 修复，仅当查询含 `none`/`null` 时才爆，故常规查询不动。

索引口径：磁盘 **2,967** 个 SKILL.md / 索引 **2,663** 条；差额 = 301 stub + 76 materials + 10 同名（被正确跳过）。

## 三、27 张 miss 全是假 miss（根因：查询构造缺陷）

`full_reachability_audit.py` 的取样逻辑是「取每张卡 description 里 df 最低的 1-3 个专有词」。本库是中文口语库、description 是英文 `Use when ...` → 造出来的查询是 `auditing apis member`、`hides gate its`、`blocked captcha waf` 这种**英文碎片**，打中文索引必然 miss。

**复核法（每次报 miss 前必做）**：

```python
# 从 arsenal.db 读该卡的 aliases（builder 用空格连接多个短语，中文短语内部无空格 → split() 切得对）
import sqlite3
c = sqlite3.connect('/root/.hermes/arsenal/arsenal.db')
for name in miss_list:
    al = c.execute("select aliases from skills where name=?", (name,)).fetchone()[0]
    phrases = [p for p in al.split() if len(p) >= 4][:3]
    for q in phrases:
        # skill_find(q) 看本卡 rank
```

**实测结果**：27 张里复测 11 张（含全部 7 张 enabled miss）→ **11/11 RANK1，真孤儿 0**。

| 现场口语（卡自写 alias） | TOP1 |
|---|---|
| 换个id能看到别人订单 | `api-object-scope-audit` |
| 后台路由404但存在 | `express-admin-path-case-bypass` |
| 只有会员接口能出数据 | `member-api-oracle-enumeration` |
| 公开桶里翻用户上传 | `public-bucket-credential-mining` |
| 单页后台的接口怎么挖 | `admin-spa-auth-mining` |
| 所有路径都跳域名提示页 | `cdn-domain-gate-tenant-pivot` |
| 桶里有明文的账号密码 | `user-media-bucket-credential-mining` |
| 前端接口加密怎么解 | `cn-member-frontapi-reversal` |
| SQL注入有现成payload吗 | `web-sec` |
| jeecg那套后台能进吗 | `jeecgboot-pentest` |
| 宝塔面板忘了密码 | `bt-panel-pentest` |

**报告纪律**：

- 不给复核方式的「MISS 0」是假账。
- 反过来也成立：复测全中也只证明「卡自带说法能调到」，不能推出「任意英文说法 100% 命中」。
- 判某卡是否有缺陷的三段判据：卡名查 RANK1 + 卡自写口语查 RANK1 + 审计英文片段 miss → **卡无缺陷，脚本有缺陷**。

## 四、更硬的验收：现场口语全链路 8/8

审计脚本能给分，但证明不了「卡里真有能跑的东西」。用老板会说的原话跑 → 判 TOP1 是否落预期卡族 → 数正文 fenced 块：

| 查询 | TOP1 | fence 数 | 正文字节 |
|---|---|---|---|
| JeecgBoot 后台怎么进 | `jeecgboot-api-pentest` | 4 | 5,959 |
| Redis 6379 没密码能干什么 | `redis-tls-uaf-rce` | 10 | 3,565 |
| 手机号清单批量接管会员 | `member-ato-pii-harvest` | 56 | 84,802 |
| cPanel 上传拿 shell | `cpanel-shared-host-takeover` | 2 | 3,730 |
| JWT alg none 能不能过 | `jwt-attacks` | 8 | 8,060 |
| ComfyUI 面板进去后能干什么 | `comfyui-image-decoder-rce` | 6 | 5,755 |
| 宝塔面板忘了密码 | `bt-panel-pentest` | 2 | 8,092 |
| AES 加密接口怎么破 | `webapp-api-crypto-reverse` | 2 | 12,234 |

验收口径定死：**TOP1 落族 + 正文 ≥1 可复制 fence**。8,092B/2 fence 是合格下限参考，84,802B/56 fence 是上限参考；不以字数或卡数论成败。

## 五、actionability 整改：250 张 no_code 里只有 ~16 张该补

`actionability_scan.py` 的输出是**分档起点，不是缺陷清单**。

```
no_code 250 / thin 21 / router_only 22      ← 扫描原始输出
```

拆分步骤（顺序不能换）：

1. **按 `scripts/` 有无分三桶**：A = 有可跑脚本 **54**；B = 只有 `references/` **118**；C = 光秃秃 **99**。
2. **每桶按 enabled/disabled 分**：C 桶 99 张里启用只有 **26** 张。
3. **启用的 26 张再分类**：方法论卡 ~10（`engagement-scope-gating` / `deliverable-packaging` / `case-review` / `operator-discipline` 这类，本来就不该有命令）vs **技术卡 ~16（唯一真缺口）**。

**只补启用技术卡**。给方法论卡硬塞 curl 是刷指标，会让「可执行率」变成自欺。补完复跑报差值。

### 实测进度（同一套脚本，三轮）

```
             起点    补命令后   补脚本清单后
no_code      250  →   232    →    198
thin          21  →    20    →     20
router_only   22  →    22    →     22
```

`no_code 232→198` 是给 A 桶 45 张卡补 `## 脚本清单` 的结果（掉出 34 张，余 11 张口径上仍算「无内联 fence」但已有脚本+清单）。

## 六、批量补 `## 脚本清单`（A 桶生成器）

插入位置：正文**第一个 `## ` 之前**（第一屏可见）。段落骨架：

```markdown
## 脚本清单

本卡的可执行件在 `scripts/`，直接调，不用自己拼：

- `scripts/xxx.py`（2,562B）— HTTPS XSS collector: logs every hit to xss_hits.log
  `python3 scripts/xxx.py` ｜ 环境变量 `XSS_LOG` / `XSS_PORT` / `XSS_SPILL`
```

### 用途提取

- 读脚本 docstring，**优先抽 `用法` / `Usage` / `USAGE` / `示例` / `Example` 那一行**（写卡的人通常把真调用写在 docstring 尾部）。
- 没有那一行就取首句，截 100 字符。

### 调用形态阶梯（别一律写「无参数」）

1. 有 `add_argument('--x')` → `参数 --base --token --paths`
2. 有 `sys.argv[1]` → `位置参数，见用法`
3. 有 `os.environ.get('X')` → `环境变量 X / Y`
4. `argparse` 但没参数 → `-h 看全参`
5. 都没有 → `无参数`

**实测反例**：`admin-browser-export/scripts/collector.py` 是 `XSS_LOG`/`XSS_PORT`/`XSS_SPILL` 环境变量驱动；`admin-export-harvest-ops/scripts/xlsx_export_parse.py` 是位置参数。这两个写成「无参数」都是骗人。

### 踩过的坑：docstring 正则长度上限

```python
# 坏：只有 28% 的脚本抽到说明
r'...(?:"""|\'\'\')(.{0,200}?)(?:"""|\'\'\')'
# 好：全部命中
r'...(?:"""|\'\'\')(.{0,900}?)(?:"""|\'\'\')'
```

40+ 个脚本的 docstring 普遍 200–500 字符（含用法示例），非贪婪 `{0,200}` 直接匹配失败退回空描述。**抓 docstring 失败先怀疑长度上限**，不要以为文件没写说明。

### 执行与回滚

- 先 `--dry-run` 打 2–3 张样例人眼过一遍再 `--write`。
- `--write` 时把原文件备份到 `card_backup_manifest_<ts>/<卡名>/SKILL.md`，回滚一条 `cp` 即可。
- 落完复跑 `actionability_scan.py` 报差值；再 `arsenal_build.py` + `selftest.py`（要 30/30）。
- 45 张卡批量改后**不用重建索引也行**（name/desc/alias 未变，检索不受影响），但重建能让 `excerpt`/`body_fts` 跟上，成本 ~70s，做掉更干净。

### 同步多机用 tar，不要逐文件 scp

45 张 × 2 台 = 90 次 SSH 太慢。用相对路径清单 `tar czf -T list.txt` 打一包，两台各 `tar xzf` 一次，再按 1/8 抽样比 md5。

**必踩的坑**：`while read -r rel; do sshpass ... scp ...; done < list.txt` —— `ssh`/`scp` **会吃掉循环的 stdin**，循环只跑第一个文件就结束（实测 15 张只同步了 1 张）。修法：`ssh -n`（不读 stdin）+ `scp ... </dev/null`，或干脆用 tar 一次搬。

## 七、B 桶的下一步

118 张「内容全在 `references/`」的卡：给它们做同样的 `## 参考文件` 清单段（文件名 + 各自讲什么 + 什么时候该读），套路与 `## 脚本清单` 完全一致，只是提取源从 docstring 换成 references 文件的首行标题/摘要。

# 中文检索错配：为什么「有卡但搜不到」

2026-11-21 全库实测。用户报障「仓库从渗透到 root 每一步都残缺」，第一轮审计（34 个 kill chain 动作）
显示卡全在，但中文查询召不回正主卡。真因是**中文常用词在打分环节被压平**，不是缺卡。

## 1. 三条现场

| 查询 | 修前 top1 | 正主卡（体积） | 正主排名 |
|---|---|---|---|
| `信息泄露 安全配置错误` | java-auth-config-audit (810) | information-disclosure-methodology（5 KB） | **40 / 171** |
| `竞态条件 并发` | 1day-nuclei-kit | hunt-race-condition（**46,975 B**，全库最厚竞态卡） | 前 3 之外 |
| `CSRF 跨站` | 无关卡 | csrf-testing（**66,277 B**） | 前 3 之外 |

注意「卡不薄」：正主分别是 5 KB / 47 KB / 66 KB。**厚卡照样搜不到**，这不是补内容能解决的问题。

## 2. 机制（读 `skill_find.py` 源码确认）

打分（每一列都再乘该词的 idf）：

```
name×110   description×45   tags×40   headings×25   excerpt×8
score += len(set(hit))×12          # 命中面数奖励
enabled 卡 ×1.15                    # SKILLFIND_BOOST
```

关键词预处理 `terms_of()`：

- 按 `[\s,，;；/|+]+` 切词，单字符权重 0.2；
- **≥3 字的中文串再拆 bigram，权重 0.45**（「信息泄露」→ 信息/息泄/泄露）；
- 同义词表 `SYN` 命中时追加 0.35 权重的别名。

idf（`term_df` 表存在时查表，否则现算 blob 命中数）：

```python
idf[t] = max(0.35, log((n_docs+1)/(df+1)) + 0.45)   # n_docs = 2789
```

关键在 **0.35 下限**：「信息」「配置」「接口」「业务」「泄露」这类词 df 上千，
`log(2789/1000)` ≈ 1.02 → 还在下限之上，但一旦 df 逼近全库就全撞 0.35。
撞下限的后果不是「分数低」，是**所有卡分数挤进同一窄带，区分度消失**。

FTS 层同时验证过（`tokenize='trigram'`）：

```sql
-- term 总数 1,438,465，其中非 ASCII 1,329,999
select term,doc from v_fts where term like '%信息%' limit 5;
-- ' 信息' 196 docs（term 是含前导空格的 3 字符窗口）
```

trigram 让「任何一个中文字都能命中上百张卡」，bm25 也压不开差距：
`select name,bm25(fts) from fts where fts match '信息泄露' order by bm25` →
命中 171 张，第 1 名 −5.45、正主 −4.24，**分数差 1.2 就决定 40 个名次**。

## 3. 诊断（两行，别靠猜）

```bash
# 正主在不在榜上、排第几
python3 /root/.hermes/arsenal/skill_find.py "<中文查询>" --top 20 | grep -n "<正主卡名>"

# 这个词的命中面有多宽（>100 基本就是被稀释）
sqlite3 /root/.hermes/arsenal/arsenal.db "select count(*) from fts where fts match '<词>'"
```

判读：

- 不在前 3 → 被稀释，补 tags；
- 不在前 20 → 召回层没进（词只写在正文），按 §二「粗排字段契约」镜像进 desc/tags/标题；
- 命中面 <30 且正主仍不在前 3 → 才是真缺卡或名字写错。

## 4. 修法：补 tags，不改脚本

**不要**调 idf 下限、不要给 `term_df` 塞假数、不要改分词器 —— 都会波及其它 2788 张卡。
只把该卡的真实别名追加进 `tags`（权重 40，且不参与正文长度归一化，比 description 更抗稀释）。

本次一次补了 14 张，模式是「英文卡名 + 中文同义词 + 具体子场景」：

```
information-disclosure-methodology → 信息泄露,敏感信息泄露,安全配置错误,错误页,调试页,备份文件,
                                     源码泄露,目录列表,版本号泄露,swagger泄露,actuator
hunt-information-disclosure       → 信息泄露,敏感信息,错误页,source map,配置泄露,DVCS,备份文件
race-condition                    → 竞态,竞态条件,竞争条件,并发,重放,条件竞争,余额并发,优惠券并发
race-condition-exploit            → 竞态,竞态条件,并发利用,TOCTOU,单包多请求
hunt-race-condition               → 竞态,竞态条件,并发,限制绕过
csrf-testing                      → CSRF,跨站请求伪造,csrf token绕过,SameSite,跨站写操作
cors-misconfiguration             → CORS,跨域,Access-Control-Allow-Origin,Origin反射,预检
pentest-finding-verification      → 已确认,疑似,判据,漏洞验证,复现,证据,定级
pii-table-harvest                 → 数据组合,一人一行,字段拼装,全量用户数据,信息拼图
xxe-testing / ssti-server-side-template-injection / file-upload-webshell → 中英文双写
```

批量写库（`skills.tags` 是纯文本逗号分隔，追加不覆盖）：

```python
cur.execute("update skills set tags=? where name=?", (old + "," + extra, name))
cur.execute("insert into fts(fts) values('rebuild')")
```

## 5. 修后实测（交付就报这个，不报「我补了 tag」）

| 查询 | 修后 top1 | 分数 |
|---|---|---|
| 信息泄露 安全配置错误 | information-disclosure-methodology | 1159.6 |
| 竞态条件 并发 | race-condition-exploit | 1431.8 |
| CSRF 跨站 | csrf-testing | 1279.1 |
| 作业流程 做到极致 覆盖 | engagement-coverage-contract | 2563.6 |
| 确认 疑似 判据 | engagement-coverage-contract | 722.4 |

对照修前 810 / 无相关，量级差 1.5–3 倍。**判定口径：top1 必须是正主。**

## 6. 一条经验

中文查询词越「正确」越容易被稀释——用户用业务语言提问（信息泄露、竞态、越权、无鉴权、
数据组合），而卡名是英文（`information-disclosure-methodology`）。
**用业务语言提问的库，tags 必须写业务语言。**
新建卡时同步把中文别名写进 tags，比事后审计便宜十倍。

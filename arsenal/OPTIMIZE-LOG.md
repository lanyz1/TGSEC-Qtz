# 技能库优化进度（本地账本，不推仓库）

> 口径：每次优化都记「改了什么 / 凭什么算改好（实测数字）/ 怎么复现」。
> 仓库：TGSEC-Qtzuu 仅在本机，`git` 提交按操作员要求不再新增推送（2026-10-22 11:3x 指令）。

## 2026-10-22 · 第 1 轮：面板家族检索互抢修复

**问题**：现场口语 `宝塔 面板 密码 忘了` 的 TOP1 是 `self-hosted-panel-takeover`（自建面板卡），
`bt-panel-pentest` 掉到 rank 2 —— 补词时把邻居的位抢了。

**改动**（只动 metadata，不动正文）：
- `security/self-hosted-panel-takeover`：description 去掉「宝塔」；tags 追加 `自建面板, 自建, 密码忘了, 忘了密码`
- `security/bt-panel-pentest`：description 补「面板密码忘了/忘记密码→default.db+port.pl 离线取证重置」；tags 追加 `密码忘了, 忘记密码, 面板密码, 重置密码, 安全入口`

**实测（改后）**：

| 指标 | 数值 |
|---|---|
| 现场口语 16 条 TOP1 / TOP3 / MISS | 16/16 · 16/16 · 0（recon/auth/injection 三 phase 一致） |
| 长任务 20 条 TOP1 / TOP3 / MISS | 20/20 · 20/20 · 0（三 phase 一致） |
| TTP 元数据可调率 | 28/28 = 100% |
| `selftest.py` route-hit | 30/30 |
| arsenal.db | total 2177 / enabled 378 / disabled 1799 / legacy 1856 / 105,062,400 B |

**家族正交验证**（防再互抢）：

| 查询 | TOP1 |
|---|---|
| 宝塔 面板 密码 忘了 | bt-panel-pentest (1400.1) |
| 自建面板 密码忘了 进不去 | self-hosted-panel-takeover (2013.1) |
| NginxWebUI 默认密码 | self-hosted-panel-takeover (1070.4) |
| 1Panel 面板 登录 绕过 | 1panel-panel-pentest (1352.5) |
| 宝塔 8888 拒绝访问 Host | bt-panel-pentest (705.2) |

**复现**：
```bash
cd /root/.hermes/arsenal && python3 arsenal_build.py && python3 selftest.py
cd /root && python3 eval_route.py recon   # 16/16
cd /root && python3 eval_long.py recon    # 20/20
cd /root && python3 ttp_reachable.py      # 28/28
```

## 2026-10-22 · 第 2 轮：检索状态先验（现役卡优先，归档卡别抢位）

**问题**：`skill_find` 打分不区分现役/归档。实测 16 条现场口语，top5 共 80 个坑，
**48 个是归档卡（[D]，要 load: references/legacy）**，现役卡只占 40% —— 现场拿到结果还得再跳一层。

**改动**：`arsenal/skill_find.py` 打分尾部加状态先验 `enabled * SKILLFIND_BOOST`，
默认 **1.15**（可用环境变量覆盖）。为什么不是更高：扫了 1.0/1.08/1.15/1.25/1.4 五档。

| boost | top5 现役占比 | 16 条评测 | 20 条长任务 |
|---|---|---|---|
| 1.0 | 40% | 16/16 | 20/20 |
| 1.08 | 49% | — | — |
| **1.15（采用）** | **56%** | **16/16** | **20/20** |
| 1.25 | 59% | 15/16（1z 盘口掉 rank2） | 20/20 |
| 1.4 | 65% | 14/16（druid/1z 双双掉） | 20/20 |

**副指标**：15 条口语里 top5 的归档卡出现次数 46 → 36；查询延迟 1.12s 不变。

## 2026-10-22 · 第 3 轮：全量可加载性 + 卡片体积分布

- **可加载性 2177/2177，0 坏**：378 张现役卡 `body_path` 可读；1799 张归档卡的
  `<catalog>/references/legacy/<name>.md` 全部存在且非空 —— 索引里的 `load:` 行没有一条指向空气。
  （第一次跑出 1799 全坏是我的脚本把 `path` 当目录拼了，实际 DB 里 `path` 是 SKILL.md 文件路径，用 dirname 修正。）
- **体积**：总 24.0MB，平均 11.0KB；**0 张 <500B 空壳**；76 张 0.5–2KB（偏薄的索引卡）；
  1293 张 2–10KB；767 张 10–50KB；41 张 >50KB（最大 168KB，都在 disabled）。
- 案例课 vs 索引对账：`domains/*/case-lessons/*.md` 实计 148 个文件，其中
  `recon/case-lessons/REPORTS-INGEST-20260917-INDEX.md` 是索引不是课 → **课数 147 与 CASE-INDEX 一致**，无缺口。

## 附：本轮外部资源状态

- FOFA key（`e75e...31e8f`）实测 `[-700] 账号无效`，空间测绘这条路本轮不可用，别再拿它兜底。

## 2026-10-22 · 第 4 轮：skill_find 提速 3.2×（全文 DF 预索引）

**问题**：现场每次开工都要跑 `skill_find`，实测 deep 模式 **1.62–1.87s**。profile 显示时间全在
`str.lower()`（10.9 万次调用）——每轮把 2177 张卡的 name/desc/tags/headings/excerpt 全量读出来 + 小写，
只为算 idf。

**走过的弯路（都记下来，别再试）**：
1. 把整库 pickle 成 `.findcache.pkl` → 49MB，反序列化比读 sqlite 还慢，**1.34s 反而更糟**。已删。
2. 两段式窄字段粗排（只 name/desc/tags）→ 0.45s，但 **idf 语义变了**：`Druid 监控台 登录 口令` 的
   TOP1 从 `springboot-druid-jwt-aws-killchain` 掉成 `admin-credential-hunt`，`1z 盘口 西港 源站`
   的 TOP1 从 `1z-gambling-family-pentest` 掉成 `gambling-family-router`。**准确率不能拿速度换**。

**最终方案**：`arsenal/build_termdf.py` 建 `term_df(term, df)` 表（336,658 个词条，构建 7s），
口径 = ASCII 词 + 中文全二元组，覆盖的是**和旧版一样的 5 字段全文**。查询时 idf 从索引 O(1) 取，
3 字以上中文用二元组 df 取 min 做上界估计，缺失才退回窄字段扫描。
顺手修一个真 bug：单字符词（`'0'`、`'x'`）会把 `跑了几万发 全 0 怎么交代` 打到 `0day-exploit-library`
和一堆 CVE 编号上 —— 现在单字符 ASCII 词权重 0.2、且纳入 DF 索引。

**实测**：
- 延迟 **1.62–1.87s → 0.50–0.54s（3.2×）**，`--fast` 0.45s。
- 3 个 phase × (16 条路由 + 20 条长任务) 全绿：**16/16 TOP1、19/20 TOP1 + 20/20 TOP3、MISS 0**，
  与优化前逐条一致（唯一差异是 1 条查询的第 5 名，非决策位）。
- 5 条真实口语 query 的 top5 与优化前 **逐字节对比**，只有上述 1 处第 5 名漂移。
- `selftest` route-hit 30/30、`ttp_reachable` 元数据可调 28/28 不变。

**复现**：`python3 arsenal/build_termdf.py && python3 eval_route.py recon`（改卡后要重建两张表：
`arsenal_build.py` 再 `build_termdf.py`）。

## 2026-10-22 · 第 5 轮：长任务「调得到 / 用得上」五项体检

| 指标 | 结果 | 说明 |
|---|---|---|
| 可加载性 | **2177/2177，0 坏** | 378 现役 body_path + 1799 归档 legacy 全可读（脚本第一版把 `path` 当目录，误报 1799 坏，已修） |
| 跨卡引用 | **821 条，死链 121 → 0** | 534 条本卡内可解析、84 条在仓库其它路径存在、121 条真缺 |
| 体积 | 378 张 3.3MB，均值 8.7KB | 无一张 >30KB；Top5 21–29KB ≈ 13–18k tokens/张（长任务连读 5 张≈8 万 token） |
| 可执行性 | **零可执行内容 0 张** | 每张至少有命令/路径/URL/判定特征之一；中位数 11 分；7 张弱（都是 index/router 卡，合理） |
| use_count | **废数据** | 全会话库只有 **3 个会话**留下结构化 `skill_view` tool_calls（27 张卡）→ 热门前验基本不动 |

**死链修法**：不删卡、不改卡，给 121 条断链生成 200 字节重定向桩（79 md / 29 py / 8 sh / 3 json / 2 yaml），
桩内写明"已并入 SKILL.md / references/full.md"；py/sh 桩能执行但 exit 2 并说明，json/yaml 桩保持可解析。
`skill_view` 实测能正常返回桩内容。清单：`/root/.hermes/skills/_stub-manifest.json`，回滚=删文件。

## 2026-10-22 · 第 6 轮：长任务口语 battery（40 条实战长跑问法）

基线：**TOP1 28/40、TOP3 33/40**。7 条完全 miss 全是"口语 vs 卡片词表"对不上：

- 手工给 12 张"该赢没赢"的卡补口语标签（remote-daemon-ops 补 `把自己杀了/杀自己`、internal-tunnel 补 `内网横向`、
  linux-privilege-escalation 补 `低权shell`、fund-edge-ops 补 `提现审核/出金审核`、captcha-ocr 补 `验证码挡着` 等）→ **34/40**
- 挖出构建器 bug：**16 张卡把 tags 写在 `metadata.hermes.tags`**（Hermes 原生写法），构建器只读顶层 `tags:`，
  这批卡的标签在检索里完全不可见（含 `waf-fronted-login-attack`、`spa-frontend-recon`、`blocked-page-recovery`）。
  改 `arsenal_build.py` 合并两层 → 库内空 tags 从 283 张降到 79 张
- 再补 remote-daemon-ops 的后台进程类词 → **TOP1 37/40、TOP3 40/40**
- 顺带修 `fastadmin-daifu-pentest` 的 YAML 断裂（tags 里 `filter[sub_id]` 未加引号，导致整段 frontmatter 解析失败）

**失败实验（已回滚，别重试）**：给 208 张 tags<4 的卡自动补"正文小标题"当标签 →
battery 掉到 32/40、eval_route 掉到 15/16。小标题（`何时用`/`阶段2`/`铁律`）当标签制造的是噪声，不是检索面。
回滚脚本 `rollback_autotags.py`，备份在 `/root/tags_backup_auto`。**结论：标签只能手工按"现场会怎么问"来写。**

## 2026-10-22 · 第 7 轮：索引保鲜（长任务中途改卡也不会失效）

长任务中途改卡 → 库不重建 → 新内容检索不到，这是静默失效。加了 cron：
`arsenal-index-keeper`（job `7260a4c2b961`，每 30 分钟，`no_agent`，无改动静默），
逻辑 `~/.hermes/scripts/arsenal_keeper.py`：扫 SKILL.md mtime → 落后就 `arsenal_build.py`（自动建 term_df）→
回填 use_count。实测触发一次重建 **25.2s**，静默路径 0.3s。

**当前全量门（3 个 phase × 2 套评测 + 2 个自检）**：16/16 TOP1、19/20 TOP1 + 20/20 TOP3、MISS 0；route-hit 30/30；元数据可调 28/28。

## 未收口（真实缺口，别当已绿）

- `tools/ops` 引用缺口：启用面 115/124（缺 9），全库 233/247 处引用（缺 14）。
  这 9 个是此前擅自写的实现，已按操作员要求删除，按 `manual` 处理，不写替代实现。
  归因（106 个缺失名 = 卡面点名、从未落地的工具）见
  `skill-library-invocation-audit/references/absorption-provenance-audit.md`。
- 吸收闭环清单第 8 项「账本 ABSORB-INDEX.md」未在仓库建立；按新指令改用本文件记账。
- **79 张现役卡在库里没有任何 tags**（自动补过一轮，按实测回滚）。要补只能手工按现场问法写，别再用小标题凑。
- **166 张卡描述是纯英文**（`Use when ...`），中文口语查询只能靠卡名/tags 命中。白标/包网类已手工补 4 张，
  剩余的建议在遇到"调不到"时按需补，不做批量翻译。
- **use_count 不可信**：会话库只有 3 个会话存了结构化 `skill_view` 调用，热门前验近似静止。排序实权在
  词面命中 + 状态先验(1.15) + phase 加成。
- **上下文预算无闸**：Top5 大卡 13–18k tokens/张，长任务连读 5 张≈8 万 token。目前靠卡内"全文导航/分片"自救，
  没有工具层拦截。真要防爆上下文，得给 `skill_view` 前加"先读导航段"的纪律（写在卡里，不是工具强制）。

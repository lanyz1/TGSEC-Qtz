# tools/arsenal — 技能库检索 / 重建 / 门禁（2026-10-22 快照）

把本机 `~/.hermes/skills` 下的全部 `SKILL.md`（含归档卡的 `references/legacy/*.md`）编成一张 SQLite 表，
用**现场口语**检索，并在每次重建后自动体检。不依赖第三方包，只要 python3 + 带 FTS5 的 sqlite3。

## 组成

| 文件 | 干什么 | 关键点 |
|---|---|---|
| `arsenal_build.py` | 扫技能树 → 建 `arsenal.db` | 主表 `skills` + `body_fts`（FTS5 trigram，全文召回）；归档卡正文取 `references/legacy/<name>.md`；状态来自 `~/.hermes/config.yaml` 的 `skills.disabled` |
| `skill_find.py` | 检索 | 三通道：描述/tags 元数据打分 → `headings` 进粗排 → 稀有词（idf≥3）反查 `body_fts` 保底；每次检索追一行 `query.log`（评测用 `SKILL_FIND_NOLOG=1` 静音） |
| `post_rebuild_gate.py` | 重建后门禁 | 8 项硬检查，任一红即 exit 1；`gate_state.json` 存每卡内容 md5，用来判「新增/改动」 |
| `arsenal_keeper.py` | 定时任务体 | 有改动才重建 → 跑门禁 → 绿静默 / 红推送；日志 `keeper.log` |
| `build_termdf.py` | 建 `term_df(term, df)` | `arsenal_build.py` 自动调用；缺了它 idf 退化成常量、门禁会报硬伤 |
| `selftest.py` | 30 条路由回归 | 门禁第 5 项直接调它；必须 30/30 |
| `route_eval.py` | 评测器 | 给 `eval_core.json` / `eval_baseline.json` 打分；门禁兜底从本目录找 |
| `eval_core.json` | 96 条现场口语评测集 | 覆盖 recon/auth/injection/file/ad/cloud/mobile/cms/api/gambling/ai/reverse/tools/report |
| `eval_baseline.json` | 16 条基线集 | 用于 auth phase 回归 |
| `trim_scan.py` | 只读裁卡扫描 | 描述/正文 Jaccard 重复对 + 桩卡 + 零使用重资产 |
| `full_reachability_audit.py` | 全库反向可达 | 每张卡用自身最低 df 词反查，验证「每张卡都调得到」 |

## 部署

所有脚本的路径都可用环境变量覆盖（默认 `/root/.hermes`，换用户/换机不用改代码）：
`ARSENAL_SKILLS`（技能树）· `ARSENAL_DIR`（本目录）· `ARSENAL_DB`（索引）· `ARSENAL_ROUTE_EVAL`（评测器）。

```bash
mkdir -p ~/.hermes/arsenal ~/.hermes/scripts
cp tools/arsenal/*.py tools/arsenal/*.json ~/.hermes/arsenal/
cp tools/arsenal/arsenal_keeper.py ~/.hermes/scripts/
python3 ~/.hermes/arsenal/arsenal_build.py     # 首次建库，约 65-80s
python3 ~/.hermes/arsenal/post_rebuild_gate.py # 必须 GATE OK
```

定时（每 30 分钟，有改动才动）：

```cron
*/30 * * * * cd ~ && python3 ~/.hermes/scripts/arsenal_keeper.py
```

## 常用命令

```bash
python3 ~/.hermes/arsenal/skill_find.py "宝塔 面板 密码 忘了" --top 5
python3 ~/.hermes/arsenal/skill_find.py "druid 未授权" --phase cloud --top 10
python3 ~/.hermes/arsenal/skill_find.py "jwt alg 改一下" --json
python3 ~/.hermes/arsenal/skill_find.py "saml 断言伪造" --deep      # 精读正文，慢
```

检索结果里 `[E]` = 启用卡（正文在 `SKILL.md`），`[D]` = 归档卡（全文在 `catalog/references/legacy/<name>.md`），
后者用 `skill_view(name='<catalog>', file_path='references/legacy/<name>.md')` 读原文。

## 基线数字（2026-10-22，2146 卡）

| 指标 | 值 |
|---|---|
| 卡数 | 2146（启用 372 / 归档 1774） |
| 索引 | 342 MB，重建 65–80s |
| 查询延迟 | 0.3–0.7s（`--fast`） |
| 门禁 | YAML 2146/2146 · selftest 30/30 · core96 TOP1 94/96 · TOP3 96/96 · MISS 0 · 标题词 7/7 · 正文词 7/8 · 三 phase TOP3 满分 |
| 全库可达 | 2146/2146 |

## 门禁 8 项（任一不过 = 重建无效）

1. 索引卡名集合 == 磁盘 `SKILL.md` 集合（递归 glob）
2. 每张卡 `body_path` 存在
3. 所有 disabled 卡**有 legacy 指针的**，指针必须读得到（原地停用的卡允许没有 legacy）
4. 全库 YAML frontmatter 可解析且有 description
5. `selftest` route-hit 30/30
6. `eval_core.json` TOP3 ≥ 95%
7. 三 phase（recon/auth/injection）TOP3 满分
8. 召回通道抽检：标题独有词 ≥75%、正文独有词 ≥75%

## 不要做的事

- 不要拿 `use_count=0` 当删卡依据：归档卡加载记在目录卡上，且 `query.log` 2026-10-22 才开始记。
- 不要手工改 `arsenal.db`：每次重建都会覆盖，改动只应落在 `SKILL.md` / `references/`。
- 不要在评测/门禁/selftest 里忘了 `SKILL_FIND_NOLOG=1`，否则污染 `query.log` 真实统计。

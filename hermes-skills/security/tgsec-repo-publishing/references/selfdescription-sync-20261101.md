# 「自述」同步实测（2026-11-01，用户原话「自述那些没更新啊」）

背景：技能库 2,206 → 2,330，卡先推了、README/START 还停在 10-23。用户一句话点破。

## 逐块锚点（8 处）

### README.md（5 处）

| # | 位置 | 改法 |
|---|---|---|
| 1 | 第 3 行起顶部 bullet | 新条目置顶；旧条目改 `- <date>（上一轮）：` |
| 2 | `## 〇、本轮更新了什么（<date>）` | 整段换本轮 4~5 个子块；旧内容降为 `### 上一轮（<date>）：...` 保留（别删） |
| 3 | `## 一、这是什么` → **规模** 块 | 旧虚数（如「14 个伞形技能入口」）换成 `N 张技能卡 / M 文件 / x MB / 启用 X + 归档 Y` + 索引条数 + 触发词条数 |
| 4 | `## 十、融合批次` | 本轮一条置顶（4~5 bullet），旧条目保留在下 |
| 5 | `## 十二、更新` → `**更新说明文件：**` 行 | 「最新：`UPDATE-<date>.md`」指针换新日期 |

### START.md（3 处）

| # | 位置 | 改法 |
|---|---|---|
| 6 | 顶部 bullet 列表 | 新条目置顶 + 旧条目 `（上一轮）` |
| 7 | `**规模体感：**` 那行 | 加卡数 / 启用+归档 / 触发词条数；`domains/` 老数字先跑 `find domains -type f \| wc -l` 再决定动不动 |
| 8 | `**本轮更新（<date>）：**` 段 | 换成本轮；旧段降 `**上一轮（<date>）：**` |

### 旁证

- 新建 `docs/updates/UPDATE-<date>.md`（本轮 6,969 B：清点口径表 / 新卡明细表 / 补节择要 / 不入卡清单 / 规模对照表 / 脱敏闸 / 验收五条）
- 有 `docs/UPGRADE-<date>-*.md` 时同步 `total/enabled` 示例数字

## 数字必须现场量

```bash
du -sh hermes-skills
find hermes-skills -type f | wc -l
find hermes-skills -name SKILL.md | wc -l
find hermes-skills -name SKILL.md | sed 's|hermes-skills/||; s|/.*||' | sort | uniq -c | sort -rn | head
python3 -c 'import yaml;d=yaml.safe_load(open("/root/.hermes/config.yaml"));print(len((d.get("skills") or {}).get("disabled") or []))'
```

本轮实测：`2,330 张 / 13,024 文件 / 155 MB / security 2,201`；disabled **1,805** → enabled **525**；索引 2,328（enabled 554）；triggers 49。

坑：`grep -c "SKILL.md$"` 会把 `references/upstream-*-SKILL.md` 算进去；口径用 `find` 或 `git ls-files | awk -F/ '$NF=="SKILL.md"'`。

## 自检

```bash
grep -n '2,\?[0-9]\{3\}' README.md START.md          # 只应剩历史段的旧数
grep -n '2026-1[01]-' README.md | head              # 顶部三段全是本轮日期
grep -n '启用 401\|15 个伞形\|2,204' README.md START.md   # 旧口径清零
```

## 交付边界

- 只改 `README.md` + `START.md`（+ 新建 UPDATE 文档）；`ROUTING.md` / `AGENTS.md` / `MASTER.md` 不动
- 提交后内容级验证：`curl -s raw.githubusercontent.com/.../master/README.md | sed -n '1,4p'`、`curl -s -o /dev/null -w '%{http_code}' .../UPDATE-<date>.md` → `200`
- 汇报用「文件 → 第几处 → 改成什么」的点名式，别只说「README 已更新」

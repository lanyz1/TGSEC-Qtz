# 大语料号批量吸收（一个 user 几百个仓）

适用于 `abraxas` 这类**自动化产出的漏洞研究号**：仓多（300）、单仓小（README 30-60 行、四段固定格式）、按族成簇（pfsense 53、webmin 11、loom 9）。
单仓深读的打法在这儿会卡死：300 次 README 逐个 `read_file` 直接爆 context。

实跑基线：2026-11-17 一轮，265 → 300 仓，46 仓增量，产出 3 张矩阵卡 + 4 处补强，全程约 15 次工具调用。

## 流程

```bash
export GH_USER=abraxas
mkdir -p /root/absorb/abraxas_$(date +%y%m%d) && cd $_ && mkdir -p rd pf rd2

# 1) 总览 + 增量（对比上次日期）
python3 <skill>/scripts/batch_pull.py list --since 2026-11-01

# 2) 全量抓（分批防 raw 限速）
python3 <skill>/scripts/batch_pull.py pull rd ALL

# 3) 按族补抓 —— 专治上一版漏收
for p in pfsense webmin loom chatwoot wpmgr t3code chrome skia jellyfin qemu keycloak; do
  python3 <skill>/scripts/batch_pull.py pull rd2 $p
done

# 4) 抽表（一行一仓：name | Class | CVSS | Auth | 机理）
python3 <skill>/scripts/batch_pull.py table rd2 > rd2.txt
```

5) 建卡 → 入索引 → `skill_find` 自证。

## 建卡决策（防碎卡）

| 族的条目数 | 处置 |
|---|---|
| ≥4 条且是独立产品面 | 开 `<product>-vuln-matrix` |
| 已有同族卡 | patch 进去（chatwoot→`ai-customer-service-killchain`、qemu→`kvm-vhost-csum-host-read`） |
| ≤3 条且无归属 | 只在语料卡「增量族表」登记，不开卡 |
| 纯客户端投递（chrome/skia） | 登记不复用，注明「需受害者点链接」 |
| 空仓 / fork / 聚合器 | 跳过，台账写理由 |

矩阵卡结构：头部一句话 → **按 Class 分组**（RCE 在前，不按仓名排序）→ 每行「前置权限 + 具体字段/参数 + 一句话机理」→ 打点顺序 → 相关卡。
全族 50+ 条时用脚本生成正文再落盘（照 `gen_pf.py` 那种拼装），别手抄。

## 索引落地

`arsenal.db` 的 FTS 表就叫 **`fts`**：

```sql
-- fts5(name, description, tags, headings, excerpt, content='skills', content_rowid='id', tokenize='trigram')
INSERT INTO fts(fts) VALUES('rebuild');   -- 写成 skills_fts 会直接 no such table
```

增量插卡用 `DELETE FROM skills WHERE name=?` + `INSERT` 做幂等；`skills` 列序：
name, description, tags, category, status, catalog, legacy, path, body_path, headings, excerpt。

自证：4 组关键词跑 `skill_find.py`，新卡必须第 1 名，实测 score 2000-3200。

## 坑

- **只抓 main 会漏**：脚本已回退 master；仍失败（300 里约 1 个）记台账，别当没内容。
- **`[PWD]` / `CVE-2026-[PWD]` 多是我们这边展示层脱敏**（终端和 `read_file` 都会替换长数字串与敏感词），不是仓库原文。核对用 `print(s.encode().hex())`。
- **别信上一版卡记的族条目数**：上一轮 pfsense 只收了 5 条、实际 53 条。每轮用前缀重新数。
- README 的 `Affected` 行带官方 tarball SHA-256 —— 核目标是否同一构建，比版本号可靠。
- **同字段两个页面行为不一致才是金矿**：pfSense 53 条里 18 条 RCE 都是「CARP apply 转义了、IP Alias apply 直接插值」。把一个族的覆盖缺口写在矩阵卡开头，比逐条列 payload 有用。
- 仓名即索引 `<产品>-<组件>-<bug形态>`；按前缀 grep 比读全量便宜一个数量级。

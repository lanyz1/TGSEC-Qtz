# arsenal/ — 技能库检索栈（本仓可重建）

`hermes-skills/` 放的是**卡**；这里放的是**能把 2,206 张卡检索出来**的那套东西。
索引本体（`arsenal.db` ~367 MB）不入仓，用下面的命令在本机重建。

## 文件

| 文件 | 作用 |
|------|------|
| `arsenal_build.py` | 扫 `~/.hermes/skills` → 建 `arsenal.db`（desc/tags/headings 粗排 + body_fts 三元组全文） |
| `build_termdf.py` | 粗排用的词项统计（ASCII 词 + CJK 二元组） |
| `skill_find.py` | 检索入口：`python3 skill_find.py "关键词" --phase recon` |
| `vuln_build.py` / `vuln_find.py` | 漏洞库（CVE/产品/PoC）建库与查询 |
| `selftest.py` | 建库后自检 |
| `trim_scan.py` | 裁卡扫描（只读，找重复/空壳卡） |
| `eval_core.json` / `eval_baseline.json` | 96 条固定查询基线，改卡后跑一遍防退化 |
| `ttp_pairs.json` | 技战术配对表 |
| `OPTIMIZE-LOG.md` | 建库/合并/裁剪的本地记账 |
| `ABSORPTION-AUDIT.md` / `CLOSURE-AUDIT.md` | 吸收与收尾审计 |

## 重建

```bash
mkdir -p ~/.hermes/arsenal
cp arsenal/*.py arsenal/*.json ~/.hermes/arsenal/
cd ~/.hermes/arsenal
python3 arsenal_build.py            # 建库
python3 build_termdf.py             # 词项表
python3 skill_find.py "支付 回调" --phase injection   # 验证
```

判据：`~/.hermes/arsenal/arsenal.db` 里的卡数应等于 `find ~/.hermes/skills -name SKILL.md | wc -l`；
`eval_core.json` 跑一遍 TOP1 不应低于 `eval_baseline.json`。

## 说明

- 索引文件（`arsenal.db`、`vuln.db`、`*.jsonl` 日志）**不入仓**：体积大且与本机库强绑定，重建即可。
- 用 GPG 包安装（`scripts/import-arsenal-package.sh`）时，这套栈已经包含在包里并自动装好，不必手工复制。

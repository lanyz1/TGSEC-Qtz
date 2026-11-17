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
| **`route.py`** | **规则族路由**：原话 → R1–R31 族（30 族映射）→ 该族必读卡按序；未命中 exit 3 回退 FTS |
| **`routing.json`** | **路由唯一事实源**：每族 `cards` + `keywords[{must,mustAll,exclude}]` + `weight`；改完必跑 `route.py --check` + `test_route.py` |
| **`test_route.py`** | 12 条真实历史原话回归（要求 12/12） |
| **`plugins/auto-skill-recall/`** | **自动召回插件**（生产版）：`on_pre_llm_call` 先跑 route → `score>=2` 注入 `<skill-route>`，再走 FTS 注入 `<skill-recall>`，`score>=700` 连正文一起灌 |
| **`plugins/arsenal-load/`** | 按名加载卡正文工具（绕过 `skills.disabled`，可取 1,800+ 归档卡） |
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

## 自动召回（渗透过程中自动调卡）

```bash
# 1) 路由层
cp arsenal/route.py arsenal/routing.json arsenal/test_route.py ~/.hermes/arsenal/
python3 ~/.hermes/arsenal/route.py --check      # 校验 routing.json 引用的卡名全存在
python3 ~/.hermes/arsenal/test_route.py         # 12 条回归，要求 12/12
python3 ~/.hermes/arsenal/route.py --hint "后台进不去 admin 口令不知道"

# 2) 插件层
mkdir -p ~/.hermes/plugins
cp -r arsenal/plugins/auto-skill-recall arsenal/plugins/arsenal-load ~/.hermes/plugins/
hermes config set plugins.enabled '["auto-skill-recall","arsenal-load"]'
hermes plugins doctor auto-skill-recall        # 期望 1 hook(s)
# 改插件必须重启网关：discover_plugins 不热加载
```

判据：随便发一句渗透原话，本轮上下文里应出现 `<skill-route source="arsenal" primary="Rxx">` 与 `<skill-recall source="arsenal">` 两块；`~/.hermes/arsenal/query.log` 末行有该原话。

## 说明

- 索引文件（`arsenal.db`、`vuln.db`、`*.jsonl` 日志）**不入仓**：体积大且与本机库强绑定，重建即可。
- 用 GPG 包安装（`scripts/import-arsenal-package.sh`）时，这套栈已经包含在包里并自动装好，不必手工复制。

# GitHub 技能仓 → 分类切片（吸收管线）

2026-11-07 实测：8 仓 / 476 张 SKILL.md → 8 张主题卡 + 36 片切片，索引 2,371 → 2,379。

## 0. 稀疏克隆（大仓必用）

```bash
git clone --depth 1 --filter=blob:none --sparse https://github.com/<org>/<repo>.git
cd <repo> && git sparse-checkout set <skills 目录>
find . -name SKILL.md | wc -l
```

实测 Decepticon 322MB 全仓 → 15MB，只含 `packages/.../skills/`（329 张）。小仓（<20MB）直接 `--depth 1` 全拉，别为省几十 MB 写复杂逻辑。

## 1. 扇出对账（先数，后读）

```python
import json, urllib.request
url = f"https://api.github.com/repos/{org}/{repo}/git/trees/HEAD?recursive=1"
tree = json.load(urllib.request.urlopen(url))["tree"]
skills = [x["path"] for x in tree if x["path"].endswith("SKILL.md")]
```

取 `path.split('/')[-2]` 与 arsenal 的 `skills.name` 对账 → NEW / 同名 / 同名异内容。本次 8 仓 476 张，真正 NEW 只有 8 个主题（yaklang 103 张里 102 张同名同构，92% 白读若能提前对名）。

## 2. 蒸馏器（每卡压到 ~600–1200B）

```python
import re

def squeeze(p):
    s = open(p, encoding='utf-8', errors='replace').read()
    fm = dict(re.findall(r'^(name|description):\s*(.+)$', s[:1200], re.M))
    skel, fence = [], False          # 跟踪围栏，代码块里的 ## 不是标题
    for line in s.splitlines():
        if line.startswith('```'): fence = not fence; continue
        if not fence and re.match(r'^##\s+(?!#)', line):
            skel.append(line.lstrip('# ').strip())
    blocks = re.findall(r'```[a-z]*\n(.*?)```', s, re.S)
    cmd = '\n'.join(blocks[0].splitlines()[:10]) if blocks else ''
    return fm.get('description',''), ' | '.join(skel[:12]), cmd, len(s)
```

每张卡固定输出 5 字段（用途 / 触发词 / 章节骨架 / 首条命令 / 源凭据）：

```
## <skill-name>
**用途**: ...
**触发词**: ...
**章节**: a | b | c
```bash
<首条可执行命令>
```
<!-- src: <原相对路径> · <bytes>B -->
```

`<!-- src -->` 是回源凭据：要完整 payload 时按路径回原仓拉，不把全文搬进库。

## 3. 分桶与切片

- 桶键 = skills 之后的**第一级目录名**（`standard/exploit/x/SKILL.md` → `exploit`）
- 单桶 >40KB 按行边界切 `_partN.md`，切口落在空行 / `## ` 之前
- SKILL.md 只放：路由表（桶 → 张数 → 文件）+ 架构要点 + 使用纪律 + 本地全量副本路径
- **顺序**：先用 shell 写满 `references/`，再 `skill_manage create` 只落 SKILL.md —— create 不清已有 references（实测 36 片完好）

## 4. 覆盖核对（别跳）

```bash
cd <skill>/references
grep -h '^## ' *.md | sort -u | wc -l      # 应 ≈ 源卡数
for f in *.md; do printf '%-28s %3d\n' $f $(grep -c '^## ' $f); done | sort -k2 -rn
```

对不上：多为正文二级标题被当卡名（无害），或子目录卡被分到错桶（本次 `exploit/ad/` 的卡混进 `exploit_part1`：内容没丢但检索变差，按目录键重分桶）。

## 5. 框架架构常常比单卡值钱

Decepticon 的 329 张里真正带得走的不是 payload，是：
- **tmux 持久会话 + 自动提示符检测**（`msf >` / `sliver >` / `(Pwn3d!)` 后接后续命令，不重开进程）
- **双网络隔离**（管理面 vs 作战面，只共享知识图）
- **动态容器生命周期**（重载荷 `ops_start()` 才起）
- **OPPLAN + RoE 只读**（目标与边界冻结成只读文件）

SKILL.md 里单独一节写这些，比堆 300 张 CTF 卡有用。

## 6. 小批量审计模式（1–5 仓，判「有没有吸收点」）

大仓切片之外的第二种活：主人丢几个仓库链接问「有没有吸收蒸馏的地方」。终态不是切片，是**每仓一个明确结论 + 落卡自证**。

**判值三档**
- 吸收：完整链 + 真实回显 + 明确版本边界，且库里无同族卡 → 新建 class-level 卡（卡名=产品/协议族，不是 CVE 号/仓库名）
- 补强：同 CVE/同产品已有卡 → 只 patch 增量（新阶段 / 新常量 / 更诚实的边界）
- 跳过：同族已覆盖 → 台账逐条写理由，并拿 `skill_find` 的第二名分数当证据（例：`mcp-server-audit` 跳过，因 `hunt-mcp-security` 1371.8；`cicd-security` 跳过，因 `hunt-cicd` 2483.1）

比例不是问题：2026-11-19 实测 68MB / 249 卡的 AboutSecurity 只落 1 张（44 张工具卡压成一张选型卡）——660/664 漏洞文档与 TGSEC 重合、9/25 卡片同名已在库。**把「为什么大部分没吸收」写清楚，比多建 10 张同义卡有价值。**

**差值口径（本次真踩）**：算两套语料差额**不能按文件名**。`Vuln/ai/dify/DIFY-RSC-DESER-RCE.md` 与库内 `CVE-2025-55182.md` 是同一洞的两个视图，按 basename 比会多报 1 篇「缺口」。按 **CVE ID / frontmatter id / 正文 hash** 去重后再算。同理：卡名差集为 0 不代表没吸收（可能同族不同名），卡名全不同也不代表都该吸收。

**落卡后**：
1. `python3 /root/.hermes/skills/security/external-repo-absorption/scripts/arsenal_add_cards.py <SKILL.md...>` 增量插，秒级完成
2. 往 TGSEC `Vuln/` 补了文档 → `vuln_build.py` 全量重建，`vuln_find <CVE>` 必须 #1 命中
3. `skill_find "<产品> <症状>"` 新卡必须 #1，**给分数**，别说「应该能搜到」
4. `selftest.py` 30/30；miss 项按「漏洞库有 PoC、技能库无卡」补（本次 `confluence rce` 29/30 → 补 `atlassian-confluence-pentest` → 30/30）
5. 报告：仓库盘点表 → 逐项处置（吸收/补强/跳过 + 理由）→ 落卡分数 → 归档路径

**坑**
- 回显会做**语义替换**：本次 `两条预认证链直接接管 admin` 在 skill_find 输出里变成 `直接访问确认 admin`，和 `[PWD]` 同属展示层。判落盘是否干净只认布尔 `print(s in open(path).read())`，别拿回显当原文，更别据此重写卡片
- 16KB 以上的 README 先 grep 端点/常量再通读；44 文件级 PoC 仓（README + poc.py + evidence/）值得整读，它自带判据和负控
- 同 CVE 多实现先 `skill_find` + `vuln_find` 查重，再决定新建还是 patch

## 反例

- 整仓 clone 322MB 只为 15MB 的卡
- 329 张逐张建技能（单卡均 8KB，库爆炸 + 与既有 2,300 张大量同义）
- 切片后不核对 `## ` 计数就宣布完成
- 先 `skill_manage create` 再 cp references（多一步风险）
- 按文件名算两套语料差额（同 CVE 双视图会多报缺口）
- 为 3–5 张新卡跑全量 `arsenal_build.py`（应走增量插入）
- 新卡只在 `skill_find` 里看到就算完事，不跑 `selftest.py` 看路由 miss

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

## 反例

- 整仓 clone 322MB 只为 15MB 的卡
- 329 张逐张建技能（单卡均 8KB，库爆炸 + 与既有 2,300 张大量同义）
- 切片后不核对 `## ` 计数就宣布完成
- 先 `skill_manage create` 再 cp references（多一步风险）

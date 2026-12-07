---
name: skill-retrieval
aliases: ["有没有这种打法", "以前打过类似的没", "这产品怎么打"]
description: >-
  要找打法、要查库时用。触发：用户说「有没有打法」「以前打过类似的没」「这产品怎么打」
  「换个面了、还有别的招吗」「给我找张卡」；或 agent 开始凭记忆手搓 payload、
  报错 skill not found、grep INDEX 零命中、加载的卡与目标指纹对不上。
  产出：卡片绝对路径 + 卡内前置条件逐条核对结论（能用 / 不能用 / 只是线索）。
group: route
chain_stage: ⓪ 全域 · 每次换面前
absorbed:
  - arsenal-router 的检索协议段（一条命令 / 强制检查点 / 命中之后）
  - tgsec-kb-index 的 INDEX 定位表（域地图 → 技能卡 → 域内目录 → 口语触发词）
  - repo_find 整仓文档检索段
  - dsh skill 工具加载协议（含归档卡 legacy 读法）
version: 1.0.0
---

# 技能检索（找打法）

打法在库里，不在记忆里。本卡只干一件事：**把「这面该怎么打」定位到一张具体卡，并把卡里的前置条件跟目标现状对上**。
检索不等于作战——查到了不等于能用，能用不等于已确认。

## 一、触发信号

- **用户话术**：「有没有打法 / 怎么打 / 以前打过 / 库里有没有 / 换个面 / 还有别的招吗」。
- **报错与退出码**：
  - `skill` 工具返回 `skill not found` / 卡名不在 `<available_skills>` 里；
  - `grep -i` 返回 **exit 1**（零命中）——这是「没搜到」，不是「库里没有」；
  - `python3` 缺失时 `skill_find.py` 静默退出，Windows 上是 **exit 9009 / 127**，别读成「无卡」；
  - 读卡返回 `[SKILL_PRUNED]` 或被压缩 → 改直读文件。
- **INDEX 标记**：卡名后带 `[归档]`（本机 2,825 张里 2,105 张归档）——正文还在，只是不在常驻可加载面。
- **参数名 / 旗标**（判定自己在用哪一层的检索）：`--phase` `--top` `--deep` `--fast` `--json` `--enabled-only`；`grep -r -i -l -n --include`；`sed -n '/A/,/B/p'`。
- **症状**：连续两轮在猜 payload；同一症状换三张卡都对不上；开始写「参数按需调整」。

## 二、判据（四档，先说清什么算查到了）

| 级别 | 判定 | 门槛 |
|---|---|---|
| `hit-confirmed`（可用） | 命中卡（拿到绝对路径）+ 卡内「前置条件 / 判据 / When to Use」里**至少一条**与目标现状逐字对上 + 卡内引用的脚本/字典/模板在本机 `ls` 得到 | 三条全中，才允许照抄卡里命令 |
| `hit-unverified` | 命中卡，但只读了卡名和 description，前置条件未核 | 只许当参考，禁止直接执行卡内 payload |
| `hint` | 只有口语触发词、域目录、INDEX 域地图命中，没有落到具体卡 | 记线索来源（文件 + 行号），进案卷 |
| `false-positive`（误命中） | 卡名像但判据不同：IDOR vs BFLA、命令注入 vs SSTI、路径穿越 vs SSRF；或卡内 `原目录`/脚本路径在本机不存在 | 记排除原因，回上一步换面 |

硬门槛：**归档卡（`[归档]`）按 INDEX 给的那一行路径直读**，读不到再判 false-positive；`skill` 工具加载不到不等于卡不存在。

## 三、命令（四层检索 + 载入 + 前置条件核对）

```bash
# 0) 统一入口；Git Bash 与 Linux 都跑这套（Windows 侧路径等价于 C:\Users\<USER>\.dsh\tgsec-kb）
KB=~/.dsh/tgsec-kb
KW='<目标栈/产品/症状，例：若依 druid 未授权>'
test -f "$KB/INDEX.md" && echo IDX_OK || echo IDX_MISS
grep -c '' "$KB/INDEX.md"        # 本机实测 23,836 行 / 2,825 张卡
```

```bash
# 1) 第一层：INDEX 定位（最快，给路径）
grep -n -i "$KW" "$KB/INDEX.md" | head -20
# 只看卡条目行（形如 - **卡名** — 描述 ·tags `hermes-skills/<卡>/SKILL.md`）
grep -n -i "$KW" "$KB/INDEX.md" | grep -E '^- \*\*' | head -10
```

```bash
# 2) 第二层：口语触发词（卡描述写太泛时靠这张表命中，73 条）
awk '/^## 口语触发词/{f=1;next} /^## /{f=0} f' "$KB/INDEX.md" | grep -i '<人话词：军团/洗钱/外挂/打点>'
```

```bash
# 3) 第三层：全文卡片搜索（卡描述可能被换行截断，必须全文）
grep -ril "$KW" "$KB/hermes-skills" --include=SKILL.md | head -20
grep -ril "$KW" "$KB/domains"       --include='*.md'   | head -20
# 两种目录布局都存在，都要搜：
#   $KB/hermes-skills/security/<卡名>/SKILL.md
#   $KB/hermes-skills/<卡名>/SKILL.md
```

```bash
# 4) 第四层：域路由（决定该打哪一面，再回第三层找卡）
grep -n -i '<产品/组件>' "$KB/domains/post-exp-ops/ROUTING.md"
grep -n -i '<面>' "$KB/ROUTING.md" "$KB/MASTER.md"
```

```bash
# 5) skill_find（有 python3 才走；DB 不存在先建一次）
command -v python3 >/dev/null && echo PY_OK || echo NO_PY
export ARSENAL_SKILLS="$KB/hermes-skills" ARSENAL_DB="$KB/arsenal/arsenal.db"
[ -f "$ARSENAL_DB" ] || python3 "$KB/arsenal/arsenal_build.py"
python3 "$KB/arsenal/skill_find.py" "$KW" --top 8
python3 "$KB/arsenal/skill_find.py" "$KW" --phase auth --top 3
python3 "$KB/arsenal/skill_find.py" "$KW" --json | grep -E '"name"|"body_path"|"status"'
# 状态码含义：[E]=启用卡可直接加载；[D]=归档卡，按 load: 行给的 legacy 路径读
```

```bash
# 6) 载入（两条路，先看会话里有没有这张卡）
#   a. <available_skills> 里有卡名 → 用 skill 工具按 exact name 载入
#   b. 没有 → 直读文件；purge 自带 40 条在 ~/.dsh/redteam/skills/<name>.md（dsh skill 加载不到）
CARD=$(grep -ril "$KW" "$KB/hermes-skills" --include=SKILL.md | head -1); echo "$CARD"
sed -n '1,40p' "$CARD"
```

```bash
# 7) 命中后第一件事：读前置条件，不是读 payload
grep -n -A12 -E '^##+ *(触发|前置|判据|决策|When to Use|Prereq)' "$CARD" | head -60
# 卡里引用的脚本/字典是否存在（不存在 = 这张卡在你机器上不可执行）
grep -oE '[~/][A-Za-z0-9_./-]+\.(py|sh|exe|txt|json|yaml)' "$CARD" | sort -u | while read -r f; do
  [ -e "$(eval echo "$f")" ] && echo "OK   $f" || echo "MISS $f"
done
```

```bash
# 8) 换面必查七次：这七个时刻各跑一次，不许跳
#   ①新目标指纹出来 ②撞到登录/鉴权/验证码 ③发现输入点或文件面 ④进域/进云/进容器
#   ⑤拿到后台/shell/库 ⑥写报告定级前 ⑦卡住 20 分钟要换角度前
for p in recon auth injection file ad cloud api cve; do
  echo "===== $p ====="
  grep -ril "$KW" "$KB/hermes-skills" --include=SKILL.md | head -3
done
```

## 四、升级路径表

| 拿到什么 | 下一步 | 交给谁 |
|---|---|---|
| 命中卡但前置条件不满足（版本不对、无该端口、无该身份） | 不硬套，换同面 Top3 里第二、第三张 | `phase-gate` |
| 一条话都说不清、连关键词都没有 | 先走一句话任务路由定「打哪一面」 | `attack-router` |
| 命中 CVE 编号 / 产品+版本 | 去数据层取模板与 PoC（nuclei 模板库、`domains/0day-exploits`），再回类卡 | `deserialization-java` / `sqli` / `upload-getshell` |
| 命中卡但卡里的脚本本机缺、工具没装 | 列资源清单，一次向用户要齐（key / VPS / 二进制） | `campaign-plan` |
| 检索出的结论要判「能不能说已确认」 | 走证据闸，不看检索结论 | `evidence-gate` |
| 检索结论要进交付物 | 卡名 / 命中层 / 前置核对结论一起进证据索引 | `report-deliver` |
| 同一症状查了三张卡都对不上（缺卡） | 记「缺什么打法」进案卷，交接时上报 | `engagement-handoff` |

## 五、常见假阴性（最容易误判成「库里没有」）

1. **只搜了一个目录布局**：本机同时存在 `hermes-skills/security/<卡名>/` 与 `hermes-skills/<卡名>/`，只搜前者会漏掉 `engagement-pause-resume` 这一整类。
2. **只按卡名 grep**：`description` 会被 YAML 换行截断，关键词常只出现在正文；必须 `grep -ril --include=SKILL.md` 全文搜。
3. **中英术语不对齐**：`未授权`↔`unauthorized`、`越权`↔`BOLA/IDOR`、`打点`↔`foothold`、`抓包`↔`intercept`；中文命不中就换英文，反之亦然。
4. **把 `[归档]` 当不存在**：2,105 张归档卡正文完好，INDEX 每条都给了路径，直读即可；`skill` 工具加载不到是真话，但不代表没内容。
5. **python3 缺失把工具失败读成空库**：Windows 上 `python3` 可能只是应用商店占位符（exit 9009），此时 `NO_PY` → 走第 1–4 层 grep，不要判「无卡」。
6. **索引过期**：新写/合并后的卡没重建 INDEX 就搜不到；重建一次再搜（见第六节）。

## 六、清理与留痕

- 每轮检索写 `runs/cards_used.md`：**卡名 / 命中层（INDEX·触发词·全文·域路由·skill_find）/ 前置条件核对结论 / 用上没用上 / 缺什么**。
- 检索命令原文（含 `KW` 与 `--phase`）进证据目录，报告里「依据哪张卡」要能复核。
- 临时 grep 输出落到 `runs/` 并带时间戳，别留在 `/tmp` 里被当成证据。
- 不把整卡正文粘进交付报告（卡是方法，报告要证据）；重建索引只在卡内容变更后跑：

```bash
export ARSENAL_SKILLS="$KB/hermes-skills" ARSENAL_DB="$KB/arsenal/arsenal.db"
python3 "$KB/arsenal/arsenal_build.py" && python3 "$KB/arsenal/selftest.py"
```

## 七、与相邻卡的分工

- `attack-router`：决定**打哪一面**（一句话任务 → 攻击面）；本卡决定**这一面有没有现成打法**（面已定 → 具体卡）。
- `phase-gate`：换面时机与噪声预算；本卡只负责把新面的卡找出来。
- `evidence-gate`：判「能不能写已确认」；检索命中一律先记 `hit-unverified`，别把「有卡」当「有洞」。

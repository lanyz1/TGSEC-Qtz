# 卡数四层口径 · 三机 stale 检测 · 同名双份合并（2026-12-08 实账）

## 一、为什么「多少张卡」有四个合法答案

| 数 | 口径 | 命令 |
|---|---|---|
| **3,170** | 全部 `SKILL.md` 文件 | `find ~/.hermes/skills -name SKILL.md \| wc -l` |
| **3,068** | 去掉点开头目录（主要是 `.archive/` 102） | 加 `grep -vE '(^\|/)\.'` |
| **3,030** | 再排 `references/assets/scripts/templates` 转储 38 | 加 `grep -vE '(^\|/)(references\|assets\|scripts\|templates)/'` |
| **3,030** | 按深度分桶：54 个 `<card>/SKILL.md` + 2,976 个 `<cat>/<card>/SKILL.md` | `os.walk` 分桶，实测无 depth≥4 |

`3,030` 是现役真卡口径。2026-12-08 终态：本机 / 仓库 / `.31` / `.60` 全部 = 3,030。

## 二、3,065 这个假数是怎么来的（排除规则锚了 `$`）

第一版对账函数：

```bash
grep -vE '(^|/)(references|assets|scripts|templates)/SKILL\.md$'
```

`$` 锚定只排掉**紧贴** `references/SKILL.md` 的 3 个，漏掉 35 个深层子卡：

```
security/vuln-harness-dnr/references/vuln-scan/SKILL.md
security/vuln-harness-dnr/references/dnr-hunt/SKILL.md
security/vuln-harness-dnr/references/triage/SKILL.md
security/vuln-harness-dnr/references/quickstart/SKILL.md
security/security-audit-method/references/SKILL.md      ← 这个才被排掉
…35 个 references/<sub>/SKILL.md
```

3,030 + 35 = **3,065**。正确写法**不锚 `$`**：

```bash
grep -vE '(^|/)(references|assets|scripts|templates)/'
```

一步定案的诊断：

```bash
cd ~/.hermes/skills
find . -name SKILL.md -printf '%P\n' | grep -vE '(^|/)\.' | grep -cE 'references'
# 3  → 锚了 $，口径错（只排掉一层）
# 38 → 正常（3 个一层 + 35 个深层）
```

## 三、卡数相等 ≠ 已对齐（三机 stale 检测）

现场：`.31` / `.60` 的 `lc()` 报 **3,065**，与本机当时的 3,065 **完全一致**，但实际两台落后：

| 检查项 | .155 | .31 / .60 | 含义 |
|---|---|---|---|
| 仓库 HEAD | `b7eb57b44` | `1a28e2ade` | 落后 20+ commit |
| `sli-audit/SKILL.md` | 52,380 B | 51,695 B | 旧版 |
| `sli-audit/references/` | 42 | 36 | 缺 6 个 |
| `security/sli-audit`（应删） | 已删 | **还在** | 双份未清 |

**判据**：卡数只证明「张数对」，证明不了「内容对、旧份清、索引新」。逐台三查：

```bash
git -C /root/TGSEC-Qtzuu rev-parse --short HEAD
wc -c < ~/.hermes/skills/<代表性卡>/SKILL.md
ls ~/.hermes/skills/<代表性卡>/references | wc -l
[ -d ~/.hermes/skills/<已删卡目录> ] && echo "旧份还在-错"
```

**修复三层，缺一层就 stale**：

1. 仓库层：`git pull --ff-only origin master`（`1a28e2ade → b7eb57b44` 快进成功，同链无分叉）
2. 技能目录层：`tar czf` 一张卡 → `scp` → 远端 `tar xzf` + `rm -rf` 旧双份（**别整树 rsync**，只搬本轮改的那张）
3. 索引层：远端 `arsenal_build.py` 重建，必须 `total 2663 / enabled 785 / stubs_skipped 291 / name_collisions_raw 0 / dedupe_dropped 0`

远端仓库里的 `cards/` 未跟踪残留也要 `rm -rf`（它是 `git pull` 快进不了的旧产物）。

## 四、同名双份：先比超集，再捞小份的 references

`skill-library-invocation-audit` 两处：

- `security/` 47,898 B / 29 个 `^##` 标题
- `software-development/` 51,695 B / 30 个标题 + `aliases`

→ sw-dev 是超集，`security/` 该删。**但小份的 `references/` 里有 7 个文件大份没有**，逐个比字节：

| 主题 | 小份 | 大份已有 | 处置 |
|---|---|---|---|
| actionability 三档 | 9,849 B | 无 | 保留 |
| alias 污染与假 MISS | 11,296 B | 6,277 B | 保留大的 |
| 可达率与整改 | 9,502 B | 7,780 B | 保留大的 |
| 54 格矩阵验收 | 8,003 B | 5,979 B | 保留大的 |

并进 4 个（37 → 42 refs），SKILL.md 补 `## 参考文件` 节（51,695 → 52,380 B），**然后**删 `security/` 版。直接删 = 丢 3 组最全记录 + 1 份独有。

索引侧判据：`name_collisions_raw` 1 → **0**，`dedupe_dropped` 1 → **0**。残留的同名只剩 `.archive/`（2 组）与 `references/` 目录名（3 个），都不影响 `skill_view`。

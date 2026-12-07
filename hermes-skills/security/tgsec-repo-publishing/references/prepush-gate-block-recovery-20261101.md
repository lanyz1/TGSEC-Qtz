# 推前闸 BLOCK → 修复 → 双写 → 复核（2026-11-01 实测）

场景：吸收批 67 文件已 commit（`83ac5da9`），`git push` 被 `.git/hooks/pre-push` 拦下。

## 1. 闸的输出长这样

```
pre-push 脱敏闸
BLOCK：云端密钥样式 AKIA[0-9A-Z]{16} 命中 1 文件
To github.com:<owner>/<repo>.git
 ! [remote rejected] ... (pre-push hook declined)
```

`--stat`/`grep` 都在本地跑，**push 失败不影响本地 commit**，修完直接重推即可，不用 amend 吸收批。

## 2. 定位命中的三件套

```bash
cd <repo>
# ① 闸可单跑（4 秒），不必反复 push
bash .git/hooks/pre-push </dev/null; echo "gate=$?"
# ② 模式类：按闸的正则原样 grep
python3 - <<'PY'
import re,pathlib
for p in pathlib.Path('hermes-skills').rglob('SKILL.md'):
    t=p.read_text(encoding='utf-8',errors='ignore')
    for m in re.finditer(r"AKIA[0-9A-Z]{16}", t):
        print(p, repr(t[max(0,m.start()-40):m.end()+20]))
PY
# ③ 字面量类：闸的字面量表（不入仓）
while IFS= read -r lit; do [ -z "$lit" ] && continue
  n=$(grep -rlF -- "$lit" hermes-skills 2>/dev/null | wc -l)
  [ "$n" -gt 0 ] && { echo "HIT ${lit:0:6}*** -> $n files"; grep -rlF -- "$lit" hermes-skills | head -3; }
done < .git/secret-denylist.txt
```

坑：`grep -rn '<literal>' | cut -c1-140` 在长行上会把命中段截掉，看起来像「没命中」。用 python 打 `m.group()` + 上下文，别信被截断的 grep 输出。

## 3. 三类命中，三种改法

| 类型 | 例子 | 改法 |
|---|---|---|
| 假测试串（形态合法） | `AKIA` + 16 位人工串 | 改运行时拼接：`echo "$(printf 'AKIA%s' '1234567890ABCDEF')" \| grep -qE 'AKIA[0-9A-Z]{16}'`；字面量消失、检测正则保留 |
| 真可用密钥 | `UMI_APP_API_SECRET_KEY=<16 位>` | `UMI_APP_API_SECRET_KEY=[REDACTED-16位AES密钥]（同 key 亦作 iv；从 10243 配置块直取）` |
| 叙述里的口令 | `root/<口令>`、`admin/<口令>`、`-p'<口令>'` | `root/[REDACTED]`，句式与字段名不动 |

原则：**只换字面量，保留句式与技术点**；把「不给值」变成「给出取值路径」，卡片照样能打。

## 4. 双写（最容易漏的一步）

仓库是脱敏副本，本机 `~/.hermes/skills` 是作战原值库。改仓库副本后**必须**改本机同名文件：

```python
ROOTS=["<repo>/hermes-skills", "/root/.hermes/skills"]
for r in ROOTS:
    p=os.path.join(r,"security/<card>/SKILL.md")
    s=open(p,encoding="utf-8").read().replace(OLD,NEW)
    open(p,"w",encoding="utf-8").write(s)
```

不改本机 → 下次 `repo_sync.py` / `sync-hermes-skills.sh` 把明文原样搬回仓库（本轮 4 文件 × 2 树）。反向仍禁止：脱敏副本不回灌本机。

## 5. 讲脱敏的文档自己是盲区

本轮修完闸、写 `docs/updates/UPDATE-<date>.md` 时，在「脱敏清单」表里把 MySQL 口令原文当反例抄了一遍 → 再推又被同一闸拦。
规矩：更新说明里只写类别，不写原值：`MySQL root 口令明文 → root/[REDACTED]`。

## 6. 复核 + 推送

```bash
bash .git/hooks/pre-push </dev/null      # 必出 pre-push 脱敏闸 OK
git add hermes-skills && git -c user.name=... commit -m "chore(security): 过推前脱敏闸——..."
timeout 180 git push origin HEAD:master 2>&1 | tail -3
git rev-parse HEAD origin/master         # 两行同哈希
git ls-tree -r --name-only origin/master | grep -E '<新卡A>|<新卡B>'   # 内容级命中
curl -s -o /dev/null -w '%{http_code}\n' https://raw.githubusercontent.com/<owner>/<repo>/master/docs/updates/UPDATE-<date>.md
```

## 7. 没提交的本地残留要主动交代

`domains/**/exploit`、`*.o` 这类编译产物保持 untracked；交付时点一句「这些没提交，要收说一声」，别静默 `git add -A`。

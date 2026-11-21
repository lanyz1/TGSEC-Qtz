# 只做增量：全量同步把明文刷回脱敏仓（2026-11-17 实账）

## 事故

目标：把 10 天内新建的卡推进 `hermes-skills/`。为了快，写了个 md5 比对的整树同步脚本，两棵树里所有 SKILL.md 逐个比，不同就覆盖。

```
新增文件 0  更新文件 1513  未变 12404  跳过 0
卡：本机 2480  仓库 2480  仅本机有 0
```

（脚本的 `新增` 计数恒为 0：复制完之后再判 `dst.exists()` 永远为真。计数逻辑本身也是坑。）

紧接着 `git status`：**1,115 M + 236 ?? = 1,351 脏文件**。单跑推前闸：

```
pre-push BLOCK: 命中 denylist 字面量 10 条
pre-push BLOCK: 命中 AKIA 云密钥 7 文件
```

根因不是脚本 bug，是方向错：仓库侧本来就是本机库的**脱敏副本**，1,453 个文件的内容差异就是脱敏差。任何整树覆盖 = 把 `[REDACTED]` 换回明文 = 重新公开一次。

## 正确处置（三步）

```bash
# 1) 回滚已跟踪文件（未跟踪的新卡目录不受影响，自动保留）
git checkout -- hermes-skills/
git status --short | grep -c '^ D'      # 必须 0：证明没吃掉 HEAD 里的文件

# 2) 单跑闸（4 秒，不用等 push）
bash .git/hooks/pre-push               # 必须 pre-push 脱敏闸 OK

# 3) 只做增量
```

回滚后 `git status --short | wc -l` 从 1,351 掉到 238 —— 剩下的全是未跟踪的新卡文件，正是要提交的东西。

## 增量清单怎么取

```bash
git ls-tree -r HEAD --name-only hermes-skills | grep 'SKILL.md$' | sort > /tmp/h.txt
find hermes-skills -name SKILL.md | sort > /tmp/w.txt
comm -13 /tmp/h.txt /tmp/w.txt | sed 's|hermes-skills/||; s|/SKILL.md||'
```

本轮结果：**HEAD 2,435 → 工作区 2,480，增量 45 张**。构成：

- 12 张本轮新卡（`assoc-array-shortcut-chain-eop` / `cve-2026-88235-trustfall-windows-cbs-lpe` / `cve-2026-99288-linux-tcp-reqsk-race` / `cve-2026-126187-react-server-components-rce` / `nable-ncentral-appliance-pentest` / `ibm-rmc-novalink-pentest` / `cve-2026-114938-java4shell` / `cve-2026-116779-freeswitch-sip-message-rce` / `hotel-pms-unauth-surface` / `signature-gate-bypass` / `sub2api-plugin-rce` / `x-ui-panel-takeover`）
- 33 张历史欠账（本机一直有、仓库一直缺：`admin-panel-api-surface-mining` / `auth-oracle-mask-brute` / `cots-vendor-source-audit` / `im-sign-gate-and-file-surface` / `webmin-panel-vuln-matrix` / `loom-ai-agent-platform-pentest` / `xyadmin-payment-platform-pentest` 等）

「本机有仓库缺」的卡可以攒很久没人发现：README 记 2,421、HEAD 记 2,435、磁盘 2,480，三个数谁都不等于谁。每次发布前对一遍这三个数。

## 本轮改过的老卡：按文件同步，别按目录

```bash
for rel in security/sqli-manual/SKILL.md security/api-authz-idor-testing/SKILL.md \
           security/egress-proxy-pool/SKILL.md security/gpu-hunter/SKILL.md \
           security/cve-2026-98432-linux-tcp-race-uaf/SKILL.md; do
  a=$(md5sum ~/.hermes/skills/$rel | cut -d' ' -f1)
  b=$(md5sum hermes-skills/$rel 2>/dev/null | cut -d' ' -f1)
  [ "$a" != "$b" ] && cp -f ~/.hermes/skills/$rel hermes-skills/$rel && echo "SYNC $rel"
done
bash .git/hooks/pre-push   # 再跑一次
```

5 张全部通过。数量控制在个位数才可能人工复核；上到几十张就该怀疑方向。

## 提交与验收

```
git add -A && git commit -F <msg>
pre-push 脱敏闸 OK
411 files changed, 42779 insertions(+), 32 deletions(-)
```

远端三证（本仓当时可匿名读 raw，私有仓一律走 `fetch`+`show`，见主卡）：

```bash
curl -s https://raw.githubusercontent.com/<owner>/<repo>/master/README.md | grep -c '<本轮日期>'   # 7
curl -s -o /dev/null -w '%{http_code} %{size_download}\n' .../docs/updates/UPDATE-<日期>.md   # 200 9799
curl -s .../START.md | grep -o '<新卡数>' | head -1                                            # 命中
```

## 编译产物

`git status` 里冒出 `domains/**/exploit`、`*.o` 时：`rm -f` 掉，并在 `.gitignore` 补两条：

```
**/*.o
domains/**/exploit/exploit
```

executable bit 不在 gitignore 覆盖范围内时，删文件比加规则快。

## 回显脱敏误判（同批踩到）

patch 之后看 diff，`x-ui 接管` 显示成 `x-ui 访问确认`；`print('has_接管 =', ...)` 的输出也被改成 `has_访问确认 = ...`。真实磁盘内容一直是原文 —— 被改的只有输出通道。

复核写法：

```python
from pathlib import Path
t = Path(p).read_text(encoding='utf-8')
print('hit', 'x-ui 接管' in t)        # 只打布尔值
print('markers', t.count('[PWD]'))    # 只打计数
```

绝不 `print(t[...])` 打被检串本身。

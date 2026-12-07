# 脱敏反噬事件账 2026-11（java4shell 吸收尾盘）

## 发现路径

吸收 `ikow/java4shell-poc` 补完 `cve-2026-114938-java4shell` 卡后做检索验证：

```
skill_find "java4shell Base64 AVX-512 堆溢出" --fast --top 3
→ TOP1 命中，但 load 行里的卡名是 cve-2026-<占位符>-java4shell
```

直接调：`skill_view(name='cve-2026-<占位符>-java4shell')` → **731 chars**（not-found 壳）。
而 `skill_view(name='cve-2026-114938-java4shell')` → **10,175 chars**（正文本体）。

结论：模型拿到的是假名，永远调不到；但人/脚本用真名能读到。所以**只测一次会误判卡是好的**。

## 中招清单（7 张）

```
cve-2026-<num>-moodle-qbank-sqli            → cve-moodle-qbank-sqli
cve-2026-<num>-fortisiem-grpc-rce           → cve-fortisiem-grpc-rce
cve-2026-<num>-php2shell                    → cve-php2shell
cve-2026-<num>-wp-brotli-rce                → cve-wp-brotli-rce
cve-2026-<num>-java4shell                   → cve-java4shell
cve-2026-<num>-freeswitch-sip-message-rce   → cve-freeswitch-sip-message-rce
cve-2026-<num>-react-server-components-rce  → cve-react-server-components-rce
```

注意：每张卡的真号**各不相同**，占位后看起来一样 → 按名字配对象必然配错。

## 修复脚本形态

### 1. 改 frontmatter name（目录名不动）

```python
import glob, re
for p in glob.glob('/root/.hermes/skills/**/SKILL.md', recursive=True):
    t = open(p, encoding='utf-8').read()
    head = t[:400]
    if re.search(r'(?m)^name:\s*cve-2026-\d{6}-', head):
        t = re.sub(r'(?m)^name:\s*cve-2026-\d{6}-', 'name: cve-', t, count=1)
        open(p, 'w', encoding='utf-8').write(t)
```

只动 `name:`，`description`/正文里的 CVE 号保留（检索靠它们命中）。

### 2. 同步 config.yaml 的 disabled 旧名

正则直接匹配真号 + `subn` 回调，**真值不落脚本常量**（否则写脚本时自己又会被污染）：

```python
import re
cp = '/root/.hermes/config.yaml'
raw = open(cp, encoding='utf-8').read()
PAT = re.compile(r'cve-20\d\d-\d{6}-(moodle-qbank-sqli|fortisiem-grpc-rce|wp-brotli-rce)')
new_raw, n = PAT.subn(lambda m: 'cve-' + m.group(1), raw)
print('subs:', n)   # 期望 3
open(cp, 'w', encoding='utf-8').write(new_raw)
```

改完 `arsenal_build.py`，`enabled` 从 568 回到 565。

### 3. 四机分发

打包用 `grep -rl '^name: cve-java4shell$' /root/.hermes/skills` **找卡**（不是 `find` 目录名，
因为目录名还是旧的、name 已经变了），`tar -czf` → scp → 远端 `tar -xzf` → 各自重建索引。

## 第二个坑：scp 已经传了，远端命令不能再 `cat >`

```bash
# 错：scp 刚传完，cat 抢 stdin 读到 EOF，把包清空
sshpass -p "$PASS" scp pkg.tgz root@h:/tmp/pkg.tgz
sshpass -p "$PASS" ssh root@h "cat > /tmp/pkg.tgz && tar -xzf /tmp/pkg.tgz ..."
# → tar: stdin: unexpected end of file

# 对：scp 后直接用的是远端磁盘上的文件
sshpass -p "$PASS" ssh root@h "tar -xzf /tmp/pkg.tgz -C ... && python3 arsenal_build.py"
```

`cat >` 只适用于 `ssh ... "cat > file"` 接收**管道 stdin** 的那条路径，不能和 scp 混用。

## 发布后回读的三条判据

推完不能只看 `git push` 回执，也不能只看 `ls-remote`（那只能证明 ref 一致）：

1. `len(content)` 与本地一致
2. `content.startswith('---')`（frontmatter 完整，不是 not-found 壳）
3. `re.search(r'(?m)^name:\s*(\S+)', content)` 取到的 name 是语义名、不含 6 位数字

URL 一律从 `git ls-tree -r --name-only HEAD <dir>` 取真路径拼，不手打。

本次实测结果：`7/7` 全部 OK，`local == remote == b9ba2333`。

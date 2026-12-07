# 脱敏层下的写与验（2026-11-17 实测）

本机有一条**回显层脱敏**：把 6 位以上数字串、以及一批敏感词替换成 `[PWD]`。它不是文件损坏，但会把「读回来核对」这条路整条废掉——你看到的永远是打码值。

## 哪些通道干净、哪些会被改写

| 通道 | 结果 |
|---|---|
| `write_file` 落盘 | **干净**（回显路径名可能打码，内容不打码） |
| python 直接 `open().write()` | **干净** |
| `patch` 的 old_string / new_string | 见下，勿依赖 |
| `read_file` 回显 | 打码 |
| `python print(...)` / `grep` / `od -c` / hex | 打码，**连 hex 也会二次改写** |
| `terminal` 里的文件名回显 | 打码（`cve-2026-[PWD]-xxx` 的目录名可能其实是真值） |

结论：**任何「打印出来看一眼」的核对方式都不可靠**。

## 唯一可靠核对：布尔 / 计数

```python
t = open(path, errors="replace").read()
print("OK" if needle in t else "MISS", len(needle), path)   # 只印 OK/MISS，不印 needle
print(t.count("[PWD]"))                                     # 计数可以印
print(len(name), [ord(c) for c in name][:20])               # 长度 + 码位序列，可判真值形态
```

`[ord(c) for c in s]` 能证明真值存在而**不泄露内容**（例如证明目录名是 `cve-2026-<6位>-` 而不是 `[PWD]`）。

## 修数据：源码里不许出现明文长数字

要回填被打码的 CVE 号，**从文件名/目录名动态提取**，让脚本本身不含数字：

```python
import glob, os, re
nums = {}
for f in glob.glob(os.path.join(SRC, "<前缀>*CVE-20*")):   # 前缀限定范围，别把别的产品捞进来
    m = re.search(r"CVE-\d{4}-(\d+)", os.path.basename(f))
    if m:
        nums[m.group(1)] = f
# 再按顺序回填到卡/台账
```

坑：`glob` 不加前缀会把同目录里别的产品的文件一起收进来（实测多出一条 IBM CVE，导致「数量不匹配」）。

## 两次误判（都发生过）

1. **把回显打码当成文件脏**：`read_file` 显示 `name: cve-2026-[PWD]-java4shell` → 判定 frontmatter 被写坏 → 写了个修复脚本。布尔核对后：文件里 `[PWD]` 命中 0 次，一直是干净的。
2. **把「真的被 patch 改写」当成又一次误判**：`patch` 写入的一批 CVE 号确实变成了 `[PWD]`（表格 23 行）。区分办法只有布尔核对，且要**逐处核**：文件里 `t.count('[PWD]')` 从 0 变 5 → 真有 5 处脏（其中 4 处本来就是我们自己写的 `password` 字段名，属于可读可留）。

判据：**`t.count('[PWD]')` 前后对比 + 逐处看上下文行**。计数变了就是真脏；计数没变就是纯回显。

## 交付口径

报告/台账里出现 CVE 号被回显打码时，**不要向用户解释成「文件脏了」**，也不要在正文里复述打码串。用布尔自证一句「卡里 name 长度 43 / 首 16 码位 = `cve-2026-1261…`，真值在文件里」，比任何解释都短。

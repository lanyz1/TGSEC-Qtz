# 本地检索的假阴性：探针不存在 / 索引表缺失

靶机扫描的假阴性讲了很多，**本地盘上的「查无此物」同样会骗人**，而且更隐蔽——它直接让你对用户说「没了」。

## 1. 探针本身不存在（本机实测 2026-10-28）

```bash
rg -l --hidden -uu '<目标>' /root 2>/dev/null | head -30   # 空输出，退出码 127
```

`rg` 根本不在 PATH，`2>/dev/null` 把 `rg: command not found` 吞了 ⇒ 看起来是「全盘 0 命中」。
同一轮里又用 `find -iname '*mck*'` 才看见目标躺着两份 md。**只差一句话就把「档案还在」答成「没有了」。**

判据与修正：

- 任何「全盘 grep 0 命中」先跑 `command -v rg grep`；**退出码 127 = 探针缺失，不是否证**。
- 别用 `2>/dev/null` 遮退出码；要么不遮，要么 `|| echo PROBE_MISSING`。
- 无 `rg` 可用形态（本机有效）：

```bash
grep -rIl --exclude-dir={node_modules,.git,.venv,venv,site-packages,lib,dist-packages} \
     -e 'pat1' -e 'pat2' /root 2>/dev/null | head -40

find / -xdev \( -iname '*kw*' \) -not -path '*/site-packages/*' 2>/dev/null | head -20
```

- 内容搜不到时补**时间 + 体积**维度（文件可能改了名）：

```bash
find /root /tmp -xdev -type f -newermt '2026-10-26 00:00' ! -newermt '2026-10-29 00:00' \
  -size +200k -printf '%10s %TY-%Tm-%Td %TH:%TM %p\n' 2>/dev/null | sort -rn | head -30
```

- 多进程/多来源并行搜时，**至少两条独立探针结论一致**才写「不存在」（内容 grep + 文件名 find + 时间窗 find，三选二）。

## 2. `session_search` 报 `no such table: messages_fts`

本地会话检索靠 FTS5 表；表被清理/重建过就整条工具报错。**报错 ≠ 没有历史**，别据此回用户「之前没聊过」。

兜底：直连 `/root/.hermes/state.db` 的 `messages` 表（列 `session_id / role / content / tool_name / timestamp`）：

```python
import sqlite3
c = sqlite3.connect('/root/.hermes/state.db')
for r in c.execute("select id,session_id,role,substr(content,1,120) from messages where content like '%<完整域名>%'"):
    print(r)
```

坑：`content` 里混着工具输出，**短数字（如 `9394`）会命中时间戳/随机 token**，一律用完整域名或高熵串再判；
判完顺手数一下命中条数与内容相关性，命中全是噪声就按「未入库」处理，并说明原始对话可能已被压缩/清理。

## 3. 输出被吞/被截断的同类问题

命令跑完输出为空，先分三种：① 探针不存在（本节 1）② 确实 0 命中 ③ 输出被管道/截断吞掉。
后两种靠**落盘再读**区分：`> /tmp/x.out` 后 `stat -c%s`，字节数 > 0 就是有输出。

# arsenal 索引两个隐性故障（2026-11-21 根因定位）

两个都不报错、都不脸红，只是安静地给错答案/随机挂掉。前者污染**每一次**带版本号的查询，
后者让重建"时好时坏"，之前多轮会话都记过"重跑即恢复，原因未定位"。

---

## 一、`skill_find` 分词不认冒号 → 整条查询退化成 idf 兜底

### 症状

```bash
$ python3 skill_find.py "Nginx:1.24.0,Ubuntu" --top 3
1. [E] offensive-basic-exploitation    score=215.1
2. [E] php-var-destroy-uaf-rce         score=210.5
3. [E] linux-privilege-escalation      score=198.5
```

三张卡都不沾 nginx。同一时刻 `skill_find "nginx"` 正常命中 `nginx-ui-preauth-takeover`。

### 根因

`skill_find.py` 的 `terms_of()`：

```python
raw = [t for t in re.split(r"[\s,，;；/|+]+", q) if t]
```

只按空格/中英逗号/分号/斜杠/竖线/加号切。冒号不是分隔符，所以
`Nginx:1.24.0,Ubuntu` → `['nginx:1.24.0', 'ubuntu']`。

`nginx:1.24.0` 在 `skills` / `body_fts` 里一次都没出现过 → df=0 → 这一项贡献 0。
`ubuntu` 有 df 但极泛。两个 token 都拿不到分，**排序退化成 idf + use_count + 字母序**，
把库里最泛的几张方法论卡拉到榜一榜二。

关键认知：**这不是召回不足，是查询根本没匹配上，而脚本不认为这是异常。**
分数 215 / 210 / 198 看着像"有相关性"，实际是基线分。

### 修法

```python
raw = [t for t in re.split(r"[\s,，;；/|+:：=@()（）\[\]{}<>\"']+", q) if t]
```

补齐 `: ： = @ ( ) （ ） [ ] { } < > " '`。单字符过滤逻辑本来就在后面，多切出来的
`1` / `24` / `0` 会被自动丢掉，不影响别的查询。

### 验收

```bash
for q in "Nginx:1.24.0,Ubuntu" "Apache/2.4.52 (Ubuntu)" "PHP/8.1.2" "jQuery:3.6.0"; do
  printf '%-28s ' "$q"
  python3 skill_find.py "$q" --top 1 2>/dev/null | sed -n '3p' | awk '{print $3}'
done
```

修后实测：

```
Nginx:1.24.0,Ubuntu     nginx-ui-preauth-takeover
Apache/2.4.52 (Ubuntu)  apache-httpd-2026-cve-pack
PHP/8.1.2               php-core-dos-toctou-2026
jQuery:3.6.0            prototype-pollution-exploit
```

### 影响面

**任何把指纹串直接丢给 `skill_find` 的流程都会被污染**，因为指纹的天然形态就是
`产品:版本,平台`（`httpx -tech-detect` 输出就是这样）。典型受害点：

- `site-triage-fast` 的"指纹→找卡"那一步
- `run_engagement.py` 环 04（实测就是在这里暴露的）
- 手敲 `skill_find "WordPress 6.9.2"` 这类查询

以后凡是"检索命中了几张通用方法论卡"，第一反应先看查询串里有没有冒号/斜杠/括号。

---

## 二、`arsenal_build.py` 的 `.new-wal` 残留 → 随机 `arsenal.db.new FileNotFoundError`

### 症状

```
File "/root/.hermes/arsenal/arsenal_build.py", line 178, in <module>
    "legacy": len(legacy), "bytes": os.path.getsize(NEW),
FileNotFoundError: [Errno 2] No such file or directory:
    '/root/.hermes/arsenal/arsenal.db.new'
```

`db.close()` 已经执行完（print 在 179 行），主文件却说没就没。重跑一次又好了 ——
所以历史上一直记成"偶发、原因未定位"。

### 根因

收尾段：

```python
os.replace(NEW, DB)                     # arsenal.db.new → arsenal.db
for suffix in ("-wal", "-shm"):
    try: os.remove(DB + suffix)         # 只清 arsenal.db-wal / arsenal.db-shm
    except FileNotFoundError: pass
```

`os.replace` 只搬主文件，**不搬 `-wal` / `-shm` 伴生文件**。所以每次成功 build 后：

```
arsenal.db          441 MB   ← 新库
arsenal.db.new-wal  421 MB   ← 旧 WAL 留在原地，没人管
arsenal.db.new-shm
```

下次 build：

1. 第 143 行 `os.remove(NEW)` 删掉（此时已不存在，静默跳过）
2. 第 146 行 `sqlite3.connect(NEW)` 打开 `.new` —— SQLite 看到同目录有 `.new-wal`，
   **尝试把它回放到主文件上**
3. 回放的是上一代库的页，与新库 header 对不上 → 主文件被 SQLite 自己删掉/置空
4. 第 178 行 `getsize(NEW)` → FileNotFoundError

磁盘 83%、8.6 G 可用，与空间无关；也不是并发，是单进程。

### 修法

```python
os.replace(NEW, DB)
for suffix in ("-wal", "-shm"):
    for base in (DB, NEW):          # 两边都清
        try: os.remove(base + suffix)
        except FileNotFoundError: pass
```

### 验收（必须跑两次）

```bash
cd /root/.hermes/arsenal && rm -f arsenal.db.new arsenal.db.new-wal arsenal.db.new-shm
python3 arsenal_build.py 2>&1 | tail -3   # 第一次：{"published": ..., "term_df": 1}
python3 arsenal_build.py 2>&1 | tail -3   # 第二次：同样出 published
ls -la arsenal.db*                        # 只剩 arsenal.db，无 .new-* 残党
```

修后实测（2026-11-21）：

```
第一次  cards 2833  published 441905152  term_df 1
第二次  cards 2833  published 441917440  term_df 1
残留    arsenal.db 441917440  仅此一个
```

**只跑一次不算验收** —— 这个 bug 的本质就是"第一次看着好好的"。

### 附带收益

清残党直接回收 421 MB。本机 49 G 盘在 83% 时清出 8.6 G 余量，属于顺手。

---

## 三、两条同一类

都是**「成功路径看起来正常，失败路径完全不报」**的软件缺陷，而且都是靠
"把检索/重建接进自动化流程真跑一遍"才暴露的 —— 手工逐个 `skill_find` 永远碰不到，
因为人不会拿 `Nginx:1.24.0,Ubuntu` 当查询词。

衍生教训：**新增自动化编排时，顺手把底层索引脚本也踩一遍**，比自己写十个卡、
在旧索引上自嗨更值钱。

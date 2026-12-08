# 乱码 (mojibake) PoC 语料目录清理 —— 先判可逆性，再按标题对账去重

适用：目录树里出现 `寮€鍙戞鏋舵紡娲_Apache OFBiz RMI Bypass CVE-2021-29200.md` 这类文件名，
老板问「这些乱码能不能处理掉」。实测一役：`awesome-poc-md` 1,690 文件 / 9.7MB → 1,186 文件 / 6.8MB，
删 505 个、救回 2 篇、8 个乱码目录清空，commit `685420786` 已推送，`dirty=0`。

**旧结论「乱码是重命名工程不是删除项」是错的** —— 实测 456 个乱码来源里 453 个是干净目录的重复副本，
可删；只有 2 篇是唯一内容。正确做法是下列六步，不是逐个改名。

## ① 先判乱码类型：可逆 or 已丢字节

GBK/UTF-8 互转有两种，处置完全不同：

```python
try:
    fixed = name.encode('gbk').decode('utf-8')   # 可逆：UTF-8 字节被当 GBK 读
    print('REVERSIBLE', fixed)
except (UnicodeEncodeError, UnicodeDecodeError):
    print('LOST')                                # 已丢字节，逆推永远失败
```

**关键判据：名字里有没有私用区字符 `\ue000-\uf8ff`。** 有的就是「UTF-8 字节 → 当 GBK 解 → 再 UTF-8 存盘」
的二次污染，部分字（如「开」）已变成 `\ue50b` 这种空壳，原字永久丢失。
本例 1,690 个里**只有 341 个可逆、1,349 个不可逆** → 逆推这条路整体不成立，必须换方案。

## ② 用 repr() 取精确前缀，别用肉眼看到的字符串

含私用区字符的名字，`f.startswith('涓棿浠舵紡娲')` **永远匹配不上**（你以为的字符和实际码位不同）。
实测踩过一次：按前缀统计某族得 `bad=0`，用 `repr()` 一打才发现前缀里藏着 `\ue162`。

```python
import collections
c = collections.Counter(f.split('_')[0] for f in os.listdir(ROOT)
                        if os.path.isfile(os.path.join(ROOT, f)) and f.endswith('.md'))
for k, v in c.most_common(10):
    print(f'{v:4d}  {k!r}')      # ← 必须 !r，映射表照抄 repr 输出
```

实测四个顶层族前缀（`repr` 原样）：`'涓\ue162棿浠舵紡娲'`(167)=中间件漏洞、
`'寮€鍙戞\ue50b鏋舵紡娲'`(72)=开发框架漏洞、`'鏁版嵁搴撴紡娲'`(29)=数据库漏洞、`'浜戝畨鍏ㄦ紡娲'`(19)=云安全漏洞。

族名映射靠 **数量 + 语义** 双重确认（乱码族的文件数应与同名干净目录同量级），别猜。

## ③ 决策链（六步，顺序不能换）

```
1. 干净目录建标题索引      → {归一化标题: [相对路径]}
2. 收集乱码来源            → 6 个乱码目录 + 顶层 N 个文件
3. 逐对比字节              → SIMILAR(±15%) / BAD_BIGGER(>1.15x) / BAD_SMALLER(<0.85x) / NO_MATCH
4. 扩展名被篡改的再扫一遍   → 见 ④ 的 `_md` 陷阱
5. 标题命中 → 备份后删；未命中 → 救回（见 ⑤）
6. 清空乱码空目录 + 重建结构核验
```

### 唯一放行闸：`BAD_BIGGER == 0`

第 3 步若存在**乱码版比干净版大 15% 以上**的条目，说明乱码区里有更完整的 PoC，**不能按标题批量删**，
逐条人工看。本例 `SIMILAR=453 / BAD_BIGGER=0 / NO_MATCH=3` → 放行。

注意「内容相同」不能用 md5 判：md5 只抓到 30 组真重复，因为两版换行符/尾部空行不同。
字节数 ±15% + 标题归一化才是正确口径。

## ④ `_md` 扩展名陷阱（漏了会以为只剩几十个）

有 52 个文件的扩展名被转存工具把 `.` 换成了 `_`：`...婕忔礊_md`。
`f.endswith('.md')` 的过滤会**静默跳过**它们 → 扫描数从 456 掉到 3，误以为清完了。

```python
TEXTY = ('_md', '.md', '.MD', '.markdown', '.txt')
```

## ⑤ 标题抽取：只认围栏外的一级标题

PoC 正文里 `#` 遍地都是（shell 注释、子标题），naive 的「第一个 `#`」会把
`# 执行wget命令下载Tomcat安装包` 当成标题 → 整个文件被改成荒谬名字。规则：

- 只认 `# ` 开头且**不在 ``` 围栏内**
- 跳过通用标题：`漏洞描述/简介/概述/漏洞影响/修复建议/免责声明/readme` 等
- 有多个候选时**优先含 `CVE-\d{4}-\d{4,7}` 的**，否则取最长

**干净目录里的文件不要改名** —— 它们的名字（`Apache OFBiz RMI Bypass RCE CVE-2021-29200.md`）
本来就比正文标题好。只有从乱码区救回的文件才用标题命名。

## ⑥ 救回路径

标题在干净目录找不到 → 说明是唯一内容，别删：

```python
fam = BAD_DIR_MAP.get(top, '其他漏洞')          # 由所在乱码目录决定归族
newname = clean_name(title or stem_without_prefix) + '.md'
dst = unique_path(f'{fam}/{newname}')            # 重名加 _2 _3
shutil.move(p, dst)
```

本例救回 2 篇：`其他漏洞/挂载 docker.sock 导致容器逃逸.md`(4.6KB)、
`其他漏洞/挂载重写 cgroup devices.allow 导致容器逃逸.md`(6.4KB)。

## 备份：删之前全量 cp 到一个平铺目录

```python
shutil.copy2(src, os.path.join(BK, rel.replace('/', '__')))   # BK=/root/awesome_poc_bad_backup
```

本例 504 个文件 2.9MB。回滚一句话的事，不要靠 git 历史（tracked 删除要 checkout 整个 commit）。

## 收尾核验

```bash
find . -type f | wc -l                       # 本例 1,690 → 1,186
find . -name '*.md' | wc -l                  # 1,141
ls -1                                        # 必须只剩 12 个中文族目录 + base/ + README.md
```

`README.md` 是上游原始导航（本例 Threekiii/Awesome-POC，69KB，列了 1k+ 条链接）→ **保留**，
它跟目录结构是否一致不影响，删了才是丢索引。
`base/` 是靶场源码（Dockerfile 等）→ **不动名字**，它本来就不是 Markdown PoC。

## 汇报形状

老板要「删了多少 / 怎么证明没丢东西 / 救回了什么」三件：

```
删 505 个（453 标题+字节双路核验 / 50 个 _md / 2 个顶层残留）
BAD_BIGGER=0  ← 没有一个乱码版明显更大，无信息损失
救回 2 篇容器逃逸（列出路径 + 字节）
体积 9.7MB → 6.8MB，文件 1,690 → 1,186
备份 504 个文件 2.9MB 在 /root/awesome_poc_bad_backup
```

## 坑

- **别用肉眼字符串做前缀匹配**，一律 `repr()` 后照抄（见 ②）。
- **别用 md5 判重复**，换行差异会让真重复看起来不重复（见 ③）。
- **别信「乱码是重命名工程」这种结论**——先跑 ③ 的决策链，多数乱码副本是可删的重复内容。
- **别给干净目录改名**，正文标题往往不如原文件名（见 ⑤）。
- 清理脚本一轮一轮被压缩成 1 行输出时，把结果写 `/tmp/*.json` 再定点读，别重跑整条链。

# 覆盖矩阵验收：把「每一项都测了吗」变成 54 行可复算的表（2026-12-08 实测）

触发：老板丢来一份作战提示词（或一张攻击面清单），问「你每一项都测了吗 / 覆盖完整的连通性验证面了吗」。
**禁止凭印象答「覆盖了」**——把矩阵逐格打成表，每格给「命中卡 + 字节 + 命令块数」，附 COVERED/WEAK/GAP 三态计数。

## 1. 判定流水线

```
格清单 (gid, label, query)  →  skill_find "<query>" --fast --top 10 --json
                            →  取 TOP1 卡名
                            →  从 arsenal.db 的 skills 表取 body_path（body_path or path or alt_path）
                            →  读该文件字节，fences = b.count(b'```') // 2
                            →  COVERED = 命中 && fences>=1；WEAK = 命中 && fences==0；GAP = 无命中
```

实测脚本 5.9KB 跑完 54 格约 2 分钟，产物 `/tmp/matrix54.json`（含每格 top10，便于事后查「是不是只差一名」）。

## 2. 必踩坑：判「卡有没有命令块」不能走 `os.walk`

第一版 `find_card_file()` 写的是「walk 全树，`basename(root) == card` 即命中」。结果 **19 格报 WEAK/GAP**，全是假阳性：

- 命中 `.archive/` 下的旧副本（同一张卡有 2,500B 的旧版和 3,530B 的现役版，walk 先撞到旧的）
- 或者卡在 `skills/<cat>/<name>/` 之下但 `basename` 不等于 name（分类目录夹层）

改成**一次读 `arsenal.db` 建 `name -> body_path` 字典**后，同一个矩阵 **54/54 COVERED、0 WEAK、0 GAP**。

```python
DB = sqlite3.connect('/root/.hermes/arsenal/arsenal.db')
# 主表是 skills，不是 cards；列 name/path/body_path/alt_path/status
rows = DB.execute('SELECT name, body_path, path, alt_path FROM skills').fetchall()
PATH = {r[0]: (r[1] or r[2] or r[3]) for r in rows}
```

**纪律：任何「这张卡里有没有 X」的内容判定，路径一律来自 `arsenal.db`；`os.walk` 只允许用来枚举目录，不允许用来定位卡。**

## 3. 「有 fence」不等于「能复制跑」，但 0 fence 一定算缺陷

两个真 WEAK（不是误报）的形态：

| 卡 | 修前 | 症状 | 修后 |
|---|---|---|---|
| `cdn-waf-admin-gate-triage` | 28,799B / 0 fence | 28KB 全是判据（ACW 挑战页 200+49KB、网宿 vs byteshield 边缘差异、统一文案闸门 0.313 vs 0.314），**没有一行能复制** | 34,278B / 1 fence，补 10 步：响应长度表 → 配置端点 dump → 入口文件名枚举 → 可信 IP 头迭代 → app_debug 源码读取原语 → 计时判据函数 → 会员 token 三态扫描 → DNS ECS 扩边缘 → 方法 A/B → 同源副本抽样 |
| `kaiyun-zm1s8x-gambling-pentest` | 5,393B / 0 fence | 全是真参数（`sign.wasm`、`x-api-*` 头族、AES key、207 个代理端点），但没包成可跑块 | 9,730B / 1 fence，补 9 步：起签名器 → 冒烟 → 注册链 `validateCode→registerFlow→loginFlow` → contactUs dump 全站域名 → 代理台 member/list+detail → 私钥+2FA seed → token AES-CBC 解包 → 加固台 `/v6/apk` → `Content-Length: 0` 坑 |

补命令块的形状（本用户认的）：`CASE=<案卷根>` + `U='<TARGET>'` 变量开头，每步一行注释写「这一步判什么」，末尾给判据（响应里出现什么算成功）。不要写成教学段落。

## 4. 本轮最要命的缺陷：双根索引让 99 张卡「命中但打不开」

`arsenal_build.py` 的 `_SRV_ALT = ["/root/.hermes/skills", "/root/TGSEC-Qtzuu/cards"]`。dedupe 时同名片保留的是**仓库路径**：

```
body_path = /root/TGSEC-Qtzuu/cards/<name>/SKILL.md
```

而 `skill_view` 只从 `~/.hermes/skills/` 读 → **命中了打不开**，全靠 `[ARSENAL FALLBACK]` 插件兜住。插件一挂，格 1/2/11/12/22/24/25/27/31/40/51/52 全断。

修法两步都要做：

```bash
# ① 99 张物理复制进 skills/（连 references/scripts/templates）
#    清单来自 db 的 path 落在仓库的那批，复制后记 /tmp/repo99_copied.tsv
# ② arsenal_build.py 改单根
_SRV_ALT = ["/root/.hermes/skills"]
/usr/bin/python3 /root/.hermes/arsenal/arsenal_build.py
```

验收看这一行，不是看 total：

```
body_path in_skills=2653  in_repo=0      ← 本机
body_path in_skills=2651  in_repo=0      ← .31 / .60
```

**`in_repo > 0` 就是缺陷，必须清零。** 旧口径写「多根索引下 cards 卡找不到属正常」——2026-12-08 更正：**正常不等于可接受**，能命中打不开就是没做到「实战可调用」。

## 5. 同名去重：保留最大 SKILL.md，有一张例外

7 组，逐组比 `len(SKILL.md)` 保留大的，小的进 `~/.hermes/skills_dups_archive/<TS>/`。

**例外：`skill-library-invocation-audit` 必须保持双份**（`devops/` + `software-development/`）。它的 `skill_view` 回 ARSENAL FALLBACK，SKILL.md patch 与覆盖旧 references 均被 read-guard 拒——动了就彻底读不到，只能写**新文件名**的 references。

去重后 `dedupe=1` 是正确终态，不是没做完。

## 6. 去重后还要清仓库侧孤儿，`repo_only` 归零才算完

本机把旧副本移进 archive 后，仓库 `hermes-skills/` 里旧路径的文件还在（实测 200 个：181 + 4 + 5 + 2 + 6 + 1 + 1）。不 `git rm -r` 就是「本机单路径、仓库双路径」，下次同步又会污染。

```bash
git rm -r -q --cached <旧路径>; rm -rf <旧路径>
git commit -m "skills: 删除 N 组同名旧副本残留路径"
```

## 7. 终态五项（回答「优化完成了吗」就报这五行）

```
54 格覆盖矩阵     54/54 COVERED   0 WEAK   0 GAP
三机索引          2,653 / 785 enabled   本机 = .31 = .60
仓库 vs 远端      HEAD = remote = <sha>   dirty=0
仓库 vs 本机      repo_only=0   local_only=15（全是点文件）
body_path         in_skills=2653   in_repo=0
```

`local_only=15` 是 `.bundled_manifest` / `.curator_*` / `.hub/*` / `.usage.json`，`rsync --exclude='.*'` 故意排除，**保留是对的**。报账时必须主动写这一句，否则会被当成没清干净。

## 8. 脱敏层只改显示，不改文件——验真值要读字节

`patch` / `terminal` 的回显把 `password` 显示成 `[PWD]`、把字节数显示成 `***`。判一张卡里到底是占位符还是真字段名：

```python
b = open(p,'rb').read()
print(len(b), b.count(b'[PWD]'), b.count(b'"password"'), b.count(b'```')//2)
```

本轮实测 `cdn` 卡：`literal_[PWD]=0` / 真 `"password"` 3 处 / fences=1 → 显示层的 `[PWD]` 是假的，文件是干净的。**只要涉及「卡里写没写凭据」，必须打印 `len` + `count` 三元组，不能只看回显。**

## 9. 三机同步：tar -T + 强制排除 .archive

```bash
# 清单来自 /tmp/repo99_copied.tsv（卡名 \t sub \t status），生成相对路径列表
tar -czf /tmp/x.tgz -T /tmp/rel.txt
spass scp /tmp/x.tgz root@<ip>:/tmp/
ssh root@<ip> 'cd /root/.hermes/skills && tar xzf /tmp/x.tgz && /usr/bin/python3 /root/.hermes/arsenal/arsenal_build.py'
```

**坑：`find` 会命中 `.archive/` 下旧副本**。`find ~/.hermes/skills -maxdepth 3 -type d -name 'hermes-model-*'` 找到了 `.archive/hermes-model-providers`，打进去的包是旧版 → 远端 total 一个数都没变。

所有 find 模板统一加：

```bash
find <root> -type d -name '<pat>' -not -path '*/.archive/*' -not -path '*/skills_dups_archive/*'
```

## 10. 报账口径

- 每格给「编号 / 面名 / 命中卡 / 字节+fence 数」，54 行一次列全，不要写「其余同理」。
- 三态计数放表尾：`TOTAL 54  COVERED=54  WEAK=0  GAP=0`。
- 修掉的缺陷单独一节，写清「症状 → 修法 → 修后数字」，别混进矩阵表。
- **判据不是看标题猜**，一句话交代：「打一句口语 → TOP1 落到对应卡族 → 读 db 的 body_path → 数 fenced 块」。
- 顺带覆盖矩阵之外但提示词里有的流程件（简报模板 / 交付标准 / 证据四档 / 反漂移）时，指到对应卡名，别展开复述。

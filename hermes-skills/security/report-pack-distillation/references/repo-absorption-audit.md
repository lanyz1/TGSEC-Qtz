# 点名仓吸收审计：方法 + 2026-11-21 实录

触发：主人丢一串 GitHub 链接问「都吸收蒸馏过没有」。交付形态是**逐仓判定表**，不是把所有仓重读一遍。

> 本文只留方法。带 6 位号段的 CVE 号不写进正文（会被脱敏管道打成 `[PWD]`，§7.3）；号段映射以各仓 `SKILL.md` 的 `tags:` 为准。

## 1. 三层核查（缺一层就把 clone 当蒸馏）

```bash
# L1 语料层：仓在不在
find /root/TGSEC-Qtzuu/domains/0day-exploits -maxdepth 2 -iname "*<CVE尾号>*"

# L2 卡片层：有没有卡承接（tags/正文/target-cve-map 任一命中都算线索）
grep -rl "<CVE尾号>" /root/.hermes/skills
grep -n "<词>" /root/.hermes/skills/security/exploit-target-router-2026/references/target-cve-map.md

# L3 索引层：vuln.db 条目 / 哪几个 id
cd /root/.hermes/arsenal && python3 vuln_find.py "CVE-2026-<尾号>"
sqlite3 vuln.db "select ..."   # 已知 id 时直查映射行
```

判档：

| 判据 | 档位 | 结论话术 |
|---|---|---|
| L1+L2+可执行细节（参数/偏移/命令） | A | 已吸收，给卡名 |
| L1+L2 但正文只一句 | C | 已吸收但薄，可当场补 |
| 只有 L1 | — | **未蒸馏**（仓在、没人认领） |
| 三层全空 | — | 未吸收 |

## 2. 假阳性：5–6 位数字不是 CVE 的唯一形态

实测三类同名噪声，grep 命中必须看上下文：

- **内存偏移**：某卡里 `129474` 是结构体偏移，不是 CVE
- **手机号段 / uid 段**：`99491` 直接是号码片段
- **工具输出里的坐标/端口**

收紧办法：① 先匹配 `CVE-20XX-<尾号>` 全文形态；② 目录名用「CVE + 尾号」双条件；③ 命中后只认 `<60 字上下文里出现 vuln/rce/lpe/cve 词>`。

## 3. 回显脱敏下的读回法（必用）

6 位以上数字在 stdout 里变 `[PWD]`，肉眼比对必错。把号段拼成单词再打：

```python
WORDS = {str(i): w for i, w in enumerate(
    'zero one two three four five six seven eight nine'.split())}
def spell(n):                      # '129474' -> 'one-two-nine-four-seven-four'
    return '-'.join(WORDS[c] for c in str(n))
print(f"hit={bool(hits)} nid={len(ids)} cve={spell(cve_suffix)}")
```

比较、去重、取 id 全在 Python 内部做（变量里是真实值），只把布尔/长度/拼写打出来。

## 4. 本轮实录（6 仓 / 5 CVE）

| 仓 | 号段尾 5 位 | 审计前 | 处置 |
|---|---|---|---|
| oOSH4rpZOo | 70229 | 已吸收 A（`ldap-same-record-relay`，工具 788 行在 ad/ 语料，vuln.db 双 id） | 不动 |
| LLCForge | 1xxxx9（PHP-FPM） | 已吸收 A（`php-fpm-unread-body-smuggling` 整卡 + toolkit + nuclei） | 不动 |
| LLCForge | 1xxxx4（PHP 8.5 UAF） | 已吸收 C（`php-2026-11-critical-wave` 只留版本检测，官方无 RCE 演示） | 标 C 档 |
| nexxus67 | 123633 | **未吸收**（三层全空） | 新卡 `nginx-h2-reusable-conn-uaf` |
| woshigenm | 99491 | **未吸收** | 与下一行合并成 `android-wacom-uhid-lpe` |
| Yunnijian | 99491（6.18 移植） | **未吸收** | 同上，正文给两版偏移表 |

## 5. 同 CVE 多仓 → 一张卡 + 版本偏移表

两个仓分别是 5.15 上游与 6.18 移植，**不开两张卡**。合并卡的写法：

- 正文只写一次原语（谁给写、谁给 leak）
- 偏移表两列并列：`uhid+0x58`(5.15) vs `+0x50`(6.18)、leak index 2288/2289 vs 2286/2287、共享 `vals@0x5f0`、`sizeof=0x640`
- references 记**弃用路线**（如「砸 `selinux_state-6` 命中 `sel_netport_hash` → panic」），8 条都留：下一步不会再试第二遍

## 6. 路由图回填（这一步最容易被漏）

`target-cve-map.md` 里 `| **?** |` 行 = 仓已入语料、但没人映射到产品/卡。审计时必须扫一遍：

```bash
grep -n '| \*\*?\*\* |' target-cve-map.md
```

- 有卡的回填产品 + 卡名
- 没卡的回填产品 + 「未建卡」+ 一句理由（如「PowerStore 命令注入：要已认证」「DCMTK 堆溢出：无公开 PoC」）
- 本轮回填 5 行 `?` + 新增 2 行新卡映射

## 7. 验收

```bash
cd /root/.hermes/arsenal && timeout 580 python3 arsenal_build.py   # total/enabled/disabled/legacy 四数
python3 skill_find.py "<新卡的口语触发语>" --fast --top 1           # 每张新卡必须 TOP1
python3 vuln_find.py "CVE-..."                                     # 每个新号必须能命中
```

- `arsenal_build.py` 报 `FileNotFoundError: arsenal.db.new`（并发写锁）→ 原样重跑一次
- `vuln_build.py` 的 entries 增量应 ≥ 新 clone 数；不涨 = 没入库
- 仓同步：新卡 `cp` 到仓库镜像 → `git add` → commit → push；语料 clone 若在 `.gitignore`（如 `gh-2026-batch`）只留本地，回执里要说明，否则会被当成漏推

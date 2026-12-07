# 壳 / 全文两级存储：机制、全量对账、同步判据

2026-11-21 全库实测（`/root/.hermes/arsenal/arsenal.db`）。

## 1. 机制

技能库不是一层，是**两个独立文件**：

```
~/.hermes/skills/security/<卡>/SKILL.md                        ← 壳：触发词、索引、被编辑的那份
~/.hermes/skills/security/<catalog>/references/legacy/<卡>.md  ← 全文：[D] 卡 load: 行真正读的
```

- 实测 inode 不同、无 symlink：壳 1034569（2844 B, 11-21 00:44）、全文 1033118（2612 B, 10-21 18:50）。
- 全库 `references/legacy/*.md` 共 **1856 份，symlink 0 份** —— 全是实体副本。
- `skills` 表字段：`path`（壳）/ `legacy`（全文路径）/ `body_path`（多数 disabled 卡指向全文）。

所以「改了卡」有两种含义：改壳（影响 `skill_view(name)`）和改全文（影响 `skill_find` 的 `load:` 行）。
**只改壳 = 检索到的东西没变。**

## 2. 全库账（2026-11-21）

```
SKILL.md 总数          2833 张 / 24.2 MB
legacy 全文            1856 份 / 20.4 MB
status=enabled           589
status=disabled         2200（其中 1816 张有 legacy）
```

1816 张逐张 diff 结果：

| 类别 | 数量 | 含义 |
|---|---|---|
| 内容一致 | **0** | 一次都没被对齐过 |
| 壳比全文大 | 44 | 壳被改厚，全文停在 10-21 的快照 |
| 全文比壳大、壳独有 >3 行 | 112 | 壳里补了新打法，全文（load 实际读的）没有 |
| 全文比壳大、壳独有 ≤3 行 | 1658 | 正常：壳是指针，全文是正文 |

最典型的几处（壳独有行数）：`bug-bounty` 70、`crypto-mev-platform-pentest` 58、
`qavlixor-marketplace-ops` 53、`tg-bot-webhook-hijack` 45、`osint-methodology` 40、
`qqlink-wallet-pentest` 33、`information-gathering` 31、`deserialization-testing` 31、`idor-testing` 30。

最大断差：`ssti-server-side-template-injection` 壳 19,534 B / 全文 12,100 B。
壳里独有 82 行，开头是「## Thymeleaf 3.1：属性被清洗后走文本内联 + ACL 黑名单绕（2026-09 实战）」
—— 一条真实的实战绕过，全文版里一个字都没有。

## 3. 三类断差判据

```
壳 > 全文  且  全文独有行 ≤3（均为 "archived from …" / "归档卡：…" 注记）
    → 壳整体覆盖全文（cp）

全文 > 壳  且  壳独有非空行 >3
    → 全文末尾追加 "## 壳层新增（<日期> 同步）" + 壳独有行；不覆盖

全文独有 >3  且  壳更大
    → 同样只追加；这类人工过一眼（全文里有壳没有的内容，可能是壳重构时删掉的）
```

为什么追加而不是覆盖：**丢内容比版本不同步更糟**。追加后全文 = 旧全文 ∪ 壳新增，两边都不丢。

## 4. 执行与验证

```bash
python3 scripts/legacy_sync.py --check     # 三类各多少张
python3 scripts/legacy_sync.py --sync      # 对账 + 自动重建 FTS
```

本次执行结果：42 张覆盖 + 112 张追加 + 2 张 AD 卡（`active-directory-certificate-services` +30 行、
`active-directory-kerberos-attacks` +3 行）单独处理 → `--check` 复跑 **覆盖 0 / 追加 0 / 人工 0 / 已同步 1816**。

验证必须走 load 链路，不能只看 size：

```
skill_view(name='security-archive-index', file_path='references/legacy/lateral-movement.md')
→ 返回内容含 "先跑这三条" + nxc smb / impacket -hashes / evil-winrm  ⇒ 同步生效
```

同步后一定要重建 FTS（`body_fts` 是按 `body_path` 读的，全文变了索引不变等于没同步）：
`delete from body_fts` → 逐张 `insert(rowid, text)`（rowid = `skills.id`）→ `insert into fts(fts) values('rebuild')`。
本次重建 2789 条。

## 5. 判读：用户说「仓库还是残缺不全」时

先分清三种“缺”：

1. **缺卡** —— 用 34 个 kill chain 动作关键词逐个 `skill_find`，看 top5 是否 0 张可用。本次 34 个全部有卡（29 现役 + 5 归档）。
2. **缺全文** —— `[D]` 卡有 `legacy` 且文件存在、体积 70–170 KB 级。有就不是缺。
3. **缺同步** —— 壳里有、全文里没有（本文档的主题）。**这才是常态性残缺，且不 diff 看不出来。**

口径：不要用「卡很多」证明完整，要报三个数：`34 动作 / 29 现役直达 / 5 归档带 load 行`、
`1816 张归档 0 张对齐`、`同步后 0 待处理`。

# 仓库吸收实做数据 — 2026-11-04（三仓库）

配套 `untrusted-poc-repo-audit` §0.5 / §9。场景：主人连续丢来 GitHub 仓库问「有没有吸收蒸馏的地方」。

## 1. 开工顺序（四步）

```bash
# 1) 克隆 + 先量体量再读内容
cd /tmp && git clone --depth 1 <repo> /tmp/<name>
du -sh /tmp/<name>/* | sort -h | tail
find /tmp/<name> -name '*.md' -not -path '*/.git*' | xargs wc -l | sort -rn | head -30

# 2) 双 grep 查库内覆盖（编号 + 全部别名 + 产品）
grep -ril "CVE-XXXX-XXXXXX\|<别名1>\|<别名2>" --include=SKILL.md /root/.hermes/skills | head

# 3) 读结构 + 抽 2–3 段正文验密度
grep -n '^#\{1,3\} ' <主文件> | head -40
sed -n '<起>,<止>p' <主文件>

# 4) 外部核验（advisory / 独立复现 / KEV）
```

密度判据：满屏「why this matters」「you must understand」而无一条可跑命令 = 灌水；有真实命令、精确版本、行号才算可吸。

## 2. 台账骨架

```markdown
# N 仓库吸收台账 — YYYY-MM-DD
体量核对（git clone --depth 1 后实测）| # | 仓库 | 体量 | 文件形态 | 处置 |

## 一、<大仓库>（M 行：逐块处置）
### 1.1 吸收（N 卡）   源 / 行数 / 落点 / 为什么吸
### 1.2 判等价         源 / 行数 / 本机已有卡 / 判据
### 1.3 不落卡         源 / 行数 / 为什么不落
> 口径：写清「不做整包入库是刻意的，不是漏」

## 二、每个 CVE 一张表
编号公告 / 类型 / 影响版本 / 修复 / oracle·机制 / 武器化 / 落地 / 真实度 / 去重

## 三、落地清单与自证
文件 / 索引变化（arsenal.db 卡数、vuln.db 条数）/ 检索自证（逐条 score）/ 外部核验表 / 边界
```

## 3. 本次实做数据

| 仓库 | 体量 | 处置 | 结果 |
|---|---|---|---|
| The-BlackHAT-roadmap | 45,210 行 md / 364MB | 部分吸收 | 只有 `phases/PHASE_-1.md`(4,361) + black-bag 两篇(606 / 3,039) 不可替代 → 1 卡 `operator-opsec-anonymity-stack`；Phase 5 补丁差分/fuzz/triage、Phase 6 物理/社工/ADCS、payloads(25+148 行) 全判等价；TSCM / 量子 / 剧本 / exploit 市场不落卡 |
| CVE-2026-102578 (Moodle) | PoC 2,477 行 | 全量吸收 | 1 卡 + PoC 入 `/root/p2s/`；官方 MSA-26-0031 核对通过；官方口径是「有认证 + 题库 web service 权限」，PoC 的游客流只在站点开游客时成立 |
| CVE-2026-111497 (Brotli) | 8 脚本 + 517 行 payload 生成器 | **改定位** | 库内 3 张卡已覆盖 Node/Bun 通用面（别名 Node2Shell），新卡只写 WordPress pingback 专链 + 卡首「两条面」对照表 |

索引自证样例：

```
vuln_find "CVE-2026-102578"  → [CARD] cve-2026-102578-moodle-qbank-sqli  score=1438
vuln_find "CVE-2026-111497"  → [CARD] cve-2026-111497-wp-brotli-rce       score=1438
skill_find "Moodle 题库 SQL注入 布尔盲注" --phase injection → TOP1 score=2916.5
skill_find "匿名 OPSEC 三身份 Tor Whonix" --phase recon     → TOP1 score=2319.1
```

## 4. 三个仓库里真正值钱的东西（可复用结论）

- **OPSEC 层的真空**：本机原有出口轮换卡只解决「被封换 IP」的战术层，缺「操作者身份层」的系统栈（失败金字塔 / 七层匿踪 / 三身份分舱 / 七步验证 / 断链错误表）。看到 OPSEC 类内容先比这两层，别把战术卡当全部。
- **错误差异做布尔 oracle**：Moodle 那条卡值钱的不是 SQLi，是「TRUE 走 codingerror / FALSE 走 dmlreadexception，两点校准后 10 请求/字节」。同类自研系统可套。
- **解码器损坏 → 相邻函数指针覆写**：111497 的真正范式；payload 只对一个 pinned 构建有效，机制可以迁移。byte offset 单 bit 语义控制（走到重试但不回显）也是可复用技巧。
- **repo 声称 vs 外部确认必须分栏**：Wordfence 的「PHP 8.3.36 可执行 / 8.3.35 只崩」是外部反证，直接支撑「不可移植」的结论；没有这条，卡里只能写作者的自我声明。

## 5. 坑

1. 别名漏搜 → 差点在已有 3 张卡的主题上新起第 4 张。
2. `vuln_find` no hit 被误读成「假 CVE」——本地库只是没收录。
3. 卡建在 skills 根目录再 mv 进 `security/`：多一步且归属容易错，create 时直接带 `category='security'`。
4. 台账写完要重跑 `arsenal_build.py`（卡内容改过），否则检索摘要还是旧版。

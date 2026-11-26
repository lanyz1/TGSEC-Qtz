# 案例：minecraft2shell 单仓双卡（2026-11-25）

源：`github.com/bikini/minecraft2shell`（2026-11-22 建仓，README 9.4KB + poc.py 17.8KB + bootstrap.py 12.4KB + resource-pack.zip 289 项）。

## 判值：为什么建两张卡而不是一张

- 机制层可跨产品复用：FreeType `Ins_SHZ` 边界 bug（<2.15.0），影响浏览器字体、桌面文档渲染、Minecraft 等所有 FreeType 消费者。
- 投递层是产品工程：Minecraft 资源包格式、服务端 `server.properties`、RCON 逐 face 触发时序、客户端信任开关。
- 合成一张会让 description 同时抢「FreeType」与「Minecraft」两组检索词，且版本矩阵/内存布局/投递链互相淹没。
- 结果：`freetype-shz-oob-write`（机制 + 补丁差分 + 利用原语 + 扫描器）、`minecraft-resource-pack-rce`（pack 解剖 + 投递 + 检测）。

## 逐字节验证改掉的 README 说法

| README | 字节层实测 |
|---|---|
| glyph 4「两个组件」 | 1 个组件 → glyph 2；51B 指令里两次 SHZ |
| — | glyph 1（100 点）不被任何复合引用，只用于把 `maxp.maxPoints` 撑到 100 → 104 点/`0x340` 分配 |
| — | glyph 2 = 1 点（README 未提）；glyph 3 = 64 点；加载 glyph 6 时 `start_point=65`、`cur=P+0x208` |
| 144 face | 144 个 TTF 逐字节同 `fpgm`，只差 `head`/`name`；纯堆喷概率 |

## 根因与 CVE 分层

- 上游：FreeType commit `1803559c4ee4`（2026-04-22），`Ins_SHZ` 旧代码 `limit = contours[n_contours-1]+1`，2.15.0 改为 `n_points-4U`；#1419/#1420、oss-fuzz 499455833、Project Zero 505355061（Mateusz Jurczyk，2026-06-05 公开，当时无 CVE）。
- 浏览器：Mozilla 2032043 / 2038537，Firefox CVE-2026-10701，151.0.3 修复。
- 产品：Minecraft 1.20.5–26.2 中招；26.3 于 2026-11-24 换库，26.4-snapshot-10 仍是 2.14.3；Minecraft 本体无 CVE。

## 扫描器（scripts/scan_ttf.py）

- 输入单 TTF 或 `--pack resource-pack.zip`；输出 fpgm 大小/md5、IDEF 目标 opcode、`maxp` 关键字段、复合字形里的 SHZ 计数、score 与 SUSPICIOUS/clean。
- 正样本：144 个 face 全 `score=13 SUSPICIOUS`（fpgm 10,426B、IDEF 0x36、maxStorage 16384、maxStackElements 8192、SHZ×2）。
- 负样本：DejaVuSans / DejaVuSans-Bold = `score=2 clean`（maxStorage>0 但无 IDEF/SHZ）。

## 索引

- `arsenal.db` 2,915 → **2,917**（enabled 715 → 717）；`vuln.db` 22,220 → **22,240**（卡正文带 CVE-2026-10701）；`triggers.json` 83 → 85。
- `skill_find` 六个查询全 TOP1：`Minecraft 资源包 RCE` 3488.5、`minecraft2shell` 479.4、`FreeType 字体 越界写` 3514.7、`TrueType hinting RCE` 1401.3、`CVE-2026-10701` 480.2、`服务器资源包 actionbar 字体` 2967.9。

## 交付

- 技能库：两张卡 + 3 references + 1 script。
- 语料：`domains/0day-exploits/_auto-poc/minecraft2shell/`（368K，gitignore 命中）。
- 台账：`/root/absorb/mc2shell/CARDS-mc2shell.md`。
- 仓库工作区：两张卡复制进 `hermes-skills/security/`，untracked；commit/push 等指令（老板要求 commit/push 先点头）。

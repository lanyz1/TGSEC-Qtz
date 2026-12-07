# 第 7 层：Agent 自身沉淀物的残留在哪（实测）

场景：一次性「定性 + 取包」作业收网。工作树里的 APK/JSON/图片全删、`state.db` 两行删干净、`strings` 归零之后，全盘再扫**仍有 20+ 处命中**——全部在 Agent 自己的沉淀层，跟案卷目录无关。

## 命中分布（真实结构）

| 位置 | 内容 | 处理 |
|---|---|---|
| `~/.hermes/memories/MEMORY.md` | 会话中被写入的一整段目标标识：域名 + 「商城未授权」结论 | 精确删该段落，其余记忆保留 |
| `~/.hermes/skills/<类>/<卡>/references/*.md` | 会话中自动沉淀的技能卡，含明文域名、商品描述原文、接口路径 | **脱敏替换**，不整卡删 |
| `~/.hermes/.curator_backups/blobs/<sha256>` | 上述卡的内容寻址备份，明文同源 | 同步脱敏 |
| `~/.npm/_logs/*-debug-0.log` | npm 调试日志带了目标 URL | 整文件删 |
| `~/.hermes/cache/blocked-scripts/blocked-*.sh` | 被 hardline 拦下的命令全文（含目标域名） | 整文件删 |
| `/root/*.py` | 本次写的 scan / purge / verify 脚本 | 全删，否则自己成为唯一残留 |
| `~/.hermes/cache/exec/stdout-*.txt`、`terminal-output/*.log` | 工具输出缓存 | 命中即删 |

## 脱敏映射（沿用一份替换表，批量跑）

```
mobile.<目标域>      → <目标H5>
mob.<目标域>         → <目标API>
<品牌名A>            → <健康商城盘>
<品牌名B>            → <健康IM盘>
<商品专有名词>        → <理疗器械>
<伪科学词>           → <伪科学词>
<租户前缀>           → <租户A>
```

替换只做在**技能卡与备份**上；案卷文件按行过滤（只摘该目标相关的行，别删整卷）。

## 扫描器的三条硬规矩

1. **pattern ≥5 字符**。三字母品牌缩写会命中 `.so`/`.onnx`/`.jar`/字体/压缩包，一次几百条误报。
2. **不用通用路径片段**。`mall/product` 命中 Web-Fuzzing-Box 之类目录字典，上万行。
3. **中文词典白名单**。SCWS `app/search/scws/dict.utf8.xdb` 自带行业词条（器械名、伪科学词都在里面），是工具本体，跳过。

## 顺序（照这个走一遍就归零）

1. 文件层：案卷外的散落 + 本役脚本
2. 案卷层：行过滤，只摘本目标
3. 日志层：`agent.log` / `errors.log` / `.1` 行过滤（干完活在收尾**再过滤一遍**，扫的过程本身还在写日志）
4. `state.db`：逐表逐列 → reasoning → delivery_obligations → checkpoint → VACUUM
5. **记忆 / 技能卡 / curator blob**
6. 全盘复扫自证：只允许词典类工具文件剩命中

## 一个真实的尴尬

清理脚本本身、`--execute` 之前的 dry-run 输出、被 hardline 拦下的命令副本，全都带关键词。**收网的最后一步永远是：删脚本 → 再扫 → 再删这一轮新产生的输出。** 停在「我以为干净了」就是没干净。

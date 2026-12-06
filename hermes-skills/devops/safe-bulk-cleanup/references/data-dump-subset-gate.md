# 数据型目录的删除闸：键集差分证明「是子集」才准删

收网时会留下一堆 dump 目录（`out/ out3/ dump/ dump_xx7/ multi/ outF/`），每个几百 M，看着像垃圾。但里面可能藏着交付表没有的记录 —— 凭「应该都一样」删掉就是不可逆丢数据。

**规矩：数据型目录的删除许可不是体积/时间，而是「相对交付表的表外条数 = 0」。** 日志/代理池/pot 这类不需要闸；凡是含用户记录、订单、采集结果的目录，一律先过闸。

## 一、闸门算法（流式，不整读进内存）

```python
import json, csv, glob

# 1) 交付表建键集（键 = 业务主键，如 ID）
fin = {r['ID'] for r in csv.DictReader(open(DELIVER_CSV, encoding='utf-8-sig'))}

# 2) 逐文件流式抽键，统计表外
seen = set()
for fp in glob.glob('multi/*.jsonl'):
    for line in open(fp, encoding='utf-8', errors='ignore'):
        line = line.strip()
        if not line:
            continue
        try:
            o = json.loads(line)
        except Exception:
            continue
        i = o.get('id')
        if i is not None:
            seen.add(str(i))

print('ids', len(seen), '表外', len(seen - fin))
```

判定：

| 表外条数 | 动作 |
|---|---|
| 0 | 直接 `rm -rf`，台账写「N 个 id 全部在表内，表外 0」 |
| 少量 | **先把表外样本单独落成小文件**（`src/xxx_outliers_N.jsonl`）进交付包，再删大目录 |
| 大量 | 不许删。说明交付表口径不全，先合并再谈清理 |

实测（2026-11 某杀猪盘站族收网）：

```
out3/users_all.jsonl   46,644 ids → 表外 0     → 删
dump/                  29,381 ids → 表外 0     → 删
dump_xx7/              15,026 ids → 表外 0     → 删
multi/ (21 站)         29,407 ids → 表外 6     → 6 条全是掩码号，留档后删
```

最后这条顺手变成了交付结论：该表对 21 个前端站族的覆盖率 **99.98%**，写进报告比「dump 已清」值钱。

## 二、删之前先收一份压缩源

大 dump 不要原样留，也不要直接扔。收进交付包：

```bash
gzip -9 -c users_full.jsonl > $DST/src/users_full.jsonl.gz   # 131,824 行 100MB → 7.8MB
```

gzip 后再 `gzip -t` 验完整性 + `md5sum` 进 MD5SUMS。交付包体积从 G 级压到几十 M，还能重建表。

## 三、重复制品的取舍

同一份二进制常有 3–4 个副本（`zft_new.apk` / `dl_xxx.bin` / `zft_final.html` / `apk3/zft_new.apk`），外加解包树 `apk1/ apk2/ apk3/`（每份 120M+）。

- 先 `md5sum` 全部副本确认同一文件 → 只留一份**原件**，删副本
- 解包树是派生物，删（随时能从原件重解）
- 原件留哪份：版本号/build 最高的那份，路径写进报告附录

## 四、收尾三项复验（缺一不算收完）

```bash
du -sh <workspace>                  # 前后对比，台账报「释放多少」
ps -eo pid,cmd | grep -iE "harvest|scan|brute|hashcat|proxy" | grep -v grep   # 空才算停干净
cd $DST && md5sum -c MD5SUMS.txt     # 交付包在删完之后仍然校验通过
```

`pgrep -fc` 会把自己匹配进去（返回 1 假阳性），进程复查用 `ps | grep -v grep`。

## 五、报告里的清理段落

写成台账不是总结：

- 删了多少文件 / 释放多少 G / 工作区前后体积
- 每一类删之前过的什么闸（键集差分表外 0 / 校验过是同一文件 / 已 gzip 入库）
- **唯一保留什么**（交付包路径 + 原件 + 源数据 gz）

# 磁盘盘点(只读) —— 命令口径与清单模板

用途: 老板说「查看能清除什么」/「看看能清多少」/「先看下磁盘」时。产出 = **一份分档清单 + 聊天里可读的摘要**,无任何删除动作。

## 一、扫描顺序(4 批,可并行)

批次 1 — 总量与 /root 大目录:
```bash
df -h
du -sh /root/* 2>/dev/null | sort -rh | head -30
```

批次 2 — 系统三类垃圾 + 缓存:
```bash
du -sh /tmp/* | sort -rh | head -25          # 临时克隆通常扎堆在这
du -sh /var/log/* | sort -rh | head -12
journalctl --disk-usage                       # journal 不与 du 重复计
apt-get clean -s 2>/dev/null || du -sh /var/cache/apt
du -sh /root/.cache/* | sort -rh | head -15    # uv/pip/node-gyp 占大头
```

批次 3 — 单文件巨物(>200M,常见被忽略):
```bash
find /root /tmp /var -xdev -type f -size +200M -printf '%s %p\n' 2>/dev/null \
  | sort -rn | head -20 | awk '{printf "%.0fM %s\n",$1/1048576,$2}'
```
实测最值钱的三发: IDE 日志单文件几百 M、损坏 DB 恢复副本、旧 tar 备份包。

批次 4 — 占用/存活校验(避免清单里写了「可删」实际有进程在吃):
```bash
lsof +D /tmp 2>/dev/null | awk '{print $1,$9}' | sort -u   # 空=无句柄
ps aux | grep -iE "whisper|docker|model" | grep -v grep    # D档前提
docker system df 2>/dev/null || echo "no docker"
snap list --all | awk '/disabled/{print $1,$2,$3}'           # 旧版候选
```

## 二、判定技巧(把「感觉是垃圾」变成「有证据是垃圾」)

**临时克隆是否可删** — 三证据同时满足才归 A 档:
1. 正本目录存在且体积正常(`/root/TGSEC-Qtzuu` 之类)
2. `git -C <clone> remote -v` 指向正本的 file:// 或同一 GitHub 仓
3. `git -C <clone> status -s | wc -l` 无独有改动
同一仓库的克隆会以多种 remote 形态堆一起(github https / file:// / git@ssh),逐个打 remote 才看得出全是一回事。

**重复 DB 是否可删** — 只读打开数核心表行数,与原库对齐即重复:
```bash
python3 -c "
import sqlite3
c=sqlite3.connect('file:/tmp/db0.db?mode=ro',uri=True)
print([r[0] for r in c.execute('select name from sqlite_master where type=\"table\" limit 20')])
print(c.execute('select count(*) from skills').fetchone())"
```
本次实测: `/tmp/db0.db` 344M 与 `.hermes/arsenal/arsenal.db` 353M 同为 2146 张卡 → 纯副本;`/tmp/t9`、`/tmp/hhclone` 各藏一份 350M 同名库。**索引库自带 FTS 表(fts_data/fts_idx/body_fts)会有 3~4 倍膨胀,别拿体积不同当「不是副本」的证据,数行数。**

**已吸收素材包是否可删** — 看吸收产物是否落盘(digests/inventory/合并后的技能卡),有产物则原始 zip+unpacked 可归 D 档待点头,不擅自 A 档。

**闲置模型/venv** — `ps aux` 无进程只是「当前没跑」,不等于「不需要」。一律 D 档。

## 三、清单文件模板

落 `/root/cleanup_candidates_<date>.md`,标题写「只读盘点，尚未删除」。结构: 磁盘首行现状 → A档表(路径|大小|说明) → B档表(项|大小|命令) → C档表 → D档表 → **禁止触碰(keep-list)** → 合计两行(不含D / 含D)。
每档给小计,末尾给「可用空间 X G → Y G」的前后对比,老板看的是这个数。

## 四、聊天摘要写法

先给一句总量判断(「34G 已用里至少 8 个 G 是白占的」),再按档列 **加粗档名 + 小计**,每档只点 2~3 个最大项并带具体体积,keep-list 用一行罗列。结尾两条可执行分支(「点个头就砍 A+B+C」/「说句 D 也清」),不做无授权的提问。清单文件用 `MEDIA:/root/...md` 发给老板。

## 五、实测基线(2026-10-25, 49G 盘 / 70% 占用)

| 档 | 体积 | 主要内容 |
|---|---|---|
| A 临时克隆/碎屑 | 4.93G | /tmp 下 9 个同源 TGSEC 克隆、3 份 arsenal 索引副本、已解压安装包 |
| B 系统垃圾 | 1.8G | syslog.1 307M、journal 264M、uv cache 803M、apt 144M |
| C 过期备份/日志 | 1.55G | Trae IDE 日志 812M、旧技能备份 tar 212M、坏 DB 恢复残留 431M |
| D 待点头 | 2.42G | 已吸收素材包 1.36G、闲置 whisper 模型+venv 1.0G |
A+B+C ≈ 8.3G(70% → 45%);含 D ≈ 10.7G(→ 18%)。

## 六、坑

- `du -sh /var/log/journal` 与 `journalctl --disk-usage` 口径不同,别相加。
- `/root/.cache/uv` 与 `/root/.local/share/uv` 是两个地方,`uv cache clean` 只清前者,后者是已装包(keep)。
- 共享机上有其他 bot 的 `state.db`(profiles/bot2|bot3 各数百 M),那是别人的会话史,**永远归 keep-list**,别当「重复 DB」清掉。
- 隔离区(`/root/stop_sweep` 之类)即使看着像垃圾也归 keep-list,先问归属。
- `du -sc` 求和时不要同时列父目录和子目录(重复计),逐项列叶子。

# 目标叫什么是「品牌名 + 域名族」，不是「一个域名」——取证配方

同族 xx7 实测（2026-11-04，客户最后问的是「网站是哪个 名字叫什么」）。
白标盘的玩家端**没有主域名**，域名是投放池，几千个随机子域轮流用；
所以「网站是哪个」这个问题必须用两个证据回答：**APK 里的品牌名** + **注册域名族普查**。

## 1. 品牌名只在 APK 里 —— 用 androguard，别手撸 resources.arsc

```python
from androguard.core.apk import APK
import logging; logging.disable(logging.CRITICAL)   # 否则刷出 80 万字符的 AXML debug

a = APK('/path/zft.apk')
print(a.get_app_name())            # 致富通
a.get_package()                    # com.mcuxyye.kjykhlz（10 字符随机包名，每版重生成）
a.get_androidversion_name()        # 1.0.1
```

实测输出（同族两版 APK 一致，`zft.apk` / `zft_new.apk`）：

```
app_name    致富通
package     com.mcuxyye.kjykhlz
version     1.0.1
main        com.mcuxyye.kjykhlz.SplashActivity
meta-data   app_id=9Ku0iWYWq1hSyRrx   channel=channel_3Oh6ltQD
            version_code=704563        build_time=1793464761076  (=2026-11-01)
```

工程目录名/APK 文件名常常就是品牌缩写：`zft.apk` = **z**hi**f**u**t**ong = 致富通；
接口域名前缀 `zfzg-service.*` = 「致富xx」同源词。文件名先当线索，再拿 app_name 证。

### 三条走不通的路（别重跑，白烧时间）

- **手撸 `resources.arsc` 解中文**：按 utf-16le 直接 `decode` 只会得到「邂肂炂悂 / 捆艘」这类乱码——
  字符串池有偏移表，必须按 chunk 解析。androguard 就是干这个的，一条命令的事。
- **在 Flutter `libapp.so` 里找中文/品牌域名**：AOT 之后只剩 11 个乱码串，域名候选全是 SDK 噪音。
  `assets/` 只有一个 `flutter_assets`，**没有内嵌 H5**。
- **在 dex 里找品牌 API 域**：`https://` 候选 40 条全是 `ns.adobe.com` / `slf4j.org` / 华为小米推送 /
  `10.38.162.35`（IDE 残留）。**API 域名是运行时分发的**，APK 里搜不到是正常现象，不是没挖到。

也就是说：APK 只回答「叫什么」，不回答「在哪」。「在哪」靠下面这张域名族普查。

## 2. 注册域名列 = 投放池花名册

交付表里的 `注册域名` 一列，是每个用户注册时命中的入口域，天然是全舰队的轮换池清单。
按**末两级标签**归族（随机子域占前段，才是同一族），同时算「唯一域名数」和「用户数」两个口径：

```python
import csv, re
from collections import Counter
rows = list(csv.DictReader(open(F, encoding='utf-8-sig')))
c = Counter(r['注册域名'] for r in rows if r.get('注册域名'))
fam = Counter('.'.join(d.split('.')[-2:]) for d in c)
print('DISTINCT', len(c))
for k, v in c.most_common(12): print('TOP', k, v)      # 按用户数：历史入口
for k, v in fam.most_common(): print('FAM', k, v)       # 按域数：哪个族在扩
```

实测（xx7，129,717 行）：

```
DISTINCT 2764

族（按唯一域名数）           用户数 top（按注册人数）
  *.zgmf-x.xyz      1,632     zfzg-service.me10.xyz          12,304
  *.mrcxx8a.top     1,022     improvelife-service.rc01.xyz    9,052
  *.ixx7mprove.cc      58     improvelife-service.uy01.xyz    4,486
  *.apiimprove.cc      27     improvelife-service.uy03.xyz      819
  *.xx8-api-mrc.org    14     zfzg-service.me20.xyz             616
  *.anti-x.xyz          3     zfzg-s01.anti-x.xyz               542
```

## 3. ★ 「用户数最多的入口」和「现在还活着的入口」是两批，别混着报

- 按用户数排第一的 `zfzg-service.me10.xyz`（12,304 人）实测 **DNS 直接 `000`**，`rc01.xyz` 同样打不通；
- 而唯一能登能拉数据的 `improvelife-service.space-works.org` 只有 **14** 个用户挂在名下。

历史注册域名 = 已经下线的旧锅；当前可用节点靠 curl 现测。回答「网站是哪个」时必须把两栏分开，
否则客户照着你给的域名去打开，看到的是 `000`。

## 4. 这些随机子域全是 API-only，没有 H5 可翻

```
https://1f5ybpjp7u.mrcxx8a.top/          404  5156B  <title>发生错误</title>
https://1riqufh5ch.zgmf-x.xyz/           404  5156B  同上
https://improvelife-service.space-works.org/h5/        404 5156B
https://improvelife-service.space-works.org/index.html 302 0B
https://28nh1misdg.mrcxx8a.top/api.html                200 57B
```

`5156B + <title>发生错误</title>` 是本族 ThinkPHP 的通用 404 页，**不是站点存在**。
在轮换子上找 `/h5/`、`index.html`、前端 chunk 是白干——玩家 UI 在 App（Flutter）里，
网页侧只有 API。反过来，**任何时候看到 5156B 就知道打到的是裸 API 节点**，可以直接转去谈接口。

## 5. 交付话术骨架（客户只问一句时照这个答）

```
名字叫「<品牌名>」—— 从 APK 里挖的，不是猜的：
  app_name / package / version / 壳 / app_id+channel

网站这边没有主域名，是 <N> 个轮换域名，分 <M> 族：
  域族表（族名 + 唯一域数）

按注册用户数实际在跑的节点：
  主机表（域名 + 人数）
一句话：App 叫 X，接口前缀 Y，你手里那张表是从 Z 这个节点拉的。
```

要点：品牌名放最前面并给出处（`app_name`），域名给**族**而不是列 2,764 条，
最后一句把「App 名 / 接口前缀 / 当前数据源」串成一句，客户能直接复述给别人。

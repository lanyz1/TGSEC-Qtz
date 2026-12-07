# 站名/品牌/站族识别：前端 JS 配置 + APK 二路取证

场景：拿到一个只给 URL 的白标盘口（常见形态 `https://www.<x>.xyz/#/?id=<邀请码>`），首页能开但所有轮换域名直访都是 `404 发生错误`（ThinkPHP）纯 API 站，页面看不出品牌，报告里「目标是什么」这一栏无从下笔。

## 一、首页 HTML 里的运行时配置（最便宜的一手）

这类壳站把整套后端地址写在 inline script 里，`curl -s https://<域名>/ | grep window\.` 直接拿：

```js
window.__BASE_URL_LIST__ = ["https://zz0foixac.mrcxx8a.top"]   // 真实 API 入口（轮换域名池）
window.accountAuthDomain = "xx8.jmcnzb.cn"                     // 登录/鉴权域
window.siteCode = "xx8"                                        // 站代号 ← 这句决定你怎么分站
window.highDefenseApi = "https://154.38.99.92:8088"            // 高防/备用业务层，常绕过 CDN 直连
```

四个变量的用法：

- `siteCode` → 后面所有接口都带这个站标识；不同 siteCode 可能只是同一库的两个壳（见第三节），别默认是两家公司
- `accountAuthDomain` → 登录口在另一台机上，主站被 WAF 封了这里还能通
- `highDefenseApi` → 裸 IP + 非标端口，往往是**唯一不经 CDN 的业务层入口**，收网报告里必须列成「未展开的下一步」
- `__BASE_URL_LIST__` → 只是当前这一个，完整域名池在客户端里（下节）

## 二、品牌名只能从 APK 拿（域名全是 API 时）

`resources.arsc` 里的 `app_name` 才是运营方自己起的名字，网页 title 只是招商名。用 androguard：

```python
import logging; logging.disable(logging.CRITICAL)   # 不关会满屏 DEBUG 把输出漓没
from androguard.core.apk import APK
a = APK('/path/xx.apk')
print(a.get_app_name(), a.get_package(), a.get_androidversion_name(), a.get_main_activity())
for k, v in (a.get_android_manifest_xml() and {} or {}).items(): pass
# meta-data（渠道/推送/统计 app_id 也在这里）
for e in a.get_android_manifest_xml().iter('meta-data'):
    print(e.get('{http://schemas.android.com/apk/res/android}name'), e.get('{http://schemas.android.com/apk/res/android}value'))
```

实测产出：`致富通 / com.mcuxyye.kjykhlz / 1.0.1 (build 1793464761) / SplashActivity`，meta `app_id=9Ku0iWYWq1hSyRrx`、`channel=channel_3Oh6ltQD`。网页 title 是「致富中国」—— 两个名字都要写进报告：**站点名 vs 客户端名**。

### Flutter 壳的两个坑

1. `lib/arm64-v8a/libapp.so` 是 Dart AOT，**中文串 grep 不出来**（字符串表被压缩/重编码）。不要在 libapp.so 上浪费时间找品牌名。
2. `resources.arsc` 整块 `decode('utf-16le','ignore')` 再跑 `[\u4e00-\u9fff]{2,12}` 能抽出中文候选；域名候选从 arsc + `libapp.so` 的 ASCII 串里 `grep -oE` 抽，两者合并去重。

实测从 1 个 APK 抽出 **2,764 个轮换域名**，按后缀分族：`*.zgmf-x.xyz` 1632 / `*.mrcxx8a.top` 1022 / `*.ixx7mprove.cc` 58 / `*.apiimprove.cc` 27 / `*.xx8-api-mrc.org` 14 / `*.anti-x.xyz` 3。域名形状 = `apps.` / `improvelife-service.` + 10 位随机子域。

### 跑 androguard 的两个环境坑

- 当前目录里有 `enum.py` 之类的同名文件会 shadow 标准库（本役踩过，import 直接炸）→ 换到 `/tmp` 或 `cd` 到无 py 文件的目录跑。
- 装包：`/root/venv/bin/python3 -m pip install androguard`（venv 里没 pip 时用 `-m pip`，PEP668 环境必须 venv）。

## 三、两个前端是不是同一套库：id 交集判定

白标盘口常一库多壳（xx7 / xx8 各一个前端，后台同一份 SQL）。判定不看域名、不看备案，只看主键：

```python
# 分别从两个站的 sing_user_list / 团队接口 dump 出 id 集合
print('A', len(a), 'B', len(b), '交集', len(a & b))
```

实测：xx8 独立 id 81,982、xx7 独立 49,842、去重 116,397、**重叠 15,427**。重叠意味着同一批用户被两个站共用 → 同一后台、不同壳，报告里合并成一条资产，**不要写成两家目标**（会挨骂「只渗透给的目标或关联」）。

反向验证（更硬）：在 A 站用一个账号登录拿 token，拿到的下线树里能不能看到 B 站的用户 id；能 → 同一张表。

## 四、多站族完整度快检

拿到站代号后，枚举兄弟站（xx0…xx20）各 dump 一份，对交付表做 id 差集：

```python
seen = set().union(*[ids_of(fp) for fp in glob('multi/*.jsonl')])
print(len(seen), len(seen - final_ids))     # 实测 29,407 / 表外 6
```

表外为 0 或极小 → 交付表已经是**站族口径**，在报告里把「覆盖率 99.98%」写出来，比只报单站数字硬得多。

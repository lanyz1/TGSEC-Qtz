# PXWeb 全库 + 官方 PDF 取数链路

回答「把 X 数据给我」这种请求，顺序固定：**PXWeb → 官方出版物 → 交付口径**。

## 1. PXWeb 三层入口

```
GET  /api/v1/{en|vi}/                     库列表
GET  /api/v1/{lang}/{dbid}                表列表（dbid 是越南语带空格，需 urlencode）
GET  /api/v1/{lang}/{dbid}/{tableid}      变量 + 取值（看年份跨度）
POST /api/v1/{lang}/{dbid}/{tableid}      取数（query 体）
```

表 ID 形如 `V02.11.px`（API 口径）或 `E02.11.px`（网页口径），同一张表两个前缀。

**关键坑：API 只暴露配置里的一部分库。** 实测 `/api/v1/` 只列 7 个库，网站菜单有 28 个
（15 个国家级 `E 01..E 15` + 13 个省级 `PLE01..PLE14`）。

全量拿法（网页老 UI）：

```
GET /pxweb/{lang}/                       → 解析 href="/pxweb/{lang}/XXX/?rxid=..." 得到库列表
GET /pxweb/{lang}/{db}/                  → 解析含 ?tablelist=true 的子库链接
GET /pxweb/{lang}/{db}/{db}__Px_{code}/?tablelist=true
                                          → 正则抓 ([A-Za-z0-9._-]+\.px) 与 <a> 标题
```

注意 `rxid` 是会话参数，去掉也能访问；库名里的空格要 `%20`，逗号要保留。

## 2. 判断「有没有你要的那个数」

抓完所有库的 `.px` 标题后按关键词过滤（本例 `sinh|birth|trẻ|newborn`）。
实测结论：**只有出生率类指标（CBR/TFR/出生性别比/5 岁以下出生登记率），没有"出生数"表**，
更没有月度出生数。所有表的时间变量都是「年」，跨度 20-25 年。

所以「月度/近三个月出生数」在 PXWeb 里**结构性不存在**，不要硬找。

## 3. 官方出版物才是细数字的来源

政府统计机构把最细的数字放在年度 PDF，且挂在自家 WP 媒体库里：

```bash
# ① 用 WP media REST 搜（未认证即可）
curl -k 'https://<host>/wp-json/wp/v2/media?per_page=20&search=<urlencode 关键词>'
#   响应头 X-WP-Total 给总数；数组里 source_url 是直链

# ② 下载
curl -k -o x.pdf '<source_url>'

# ③ 抽文本（保留表格列对齐，必须 -layout）
pdftotext -layout x.pdf x.txt
```

本例两份权威件（都在 `wp-content/uploads/` 下）：

| 文件 | 内容 | 发布 |
|---|---|---|
| `Bao-cao-Quoc-gia-ve-dang-ky-va-thong-ke-ho-tich-nam-YYYY.pdf` | 民事登记与生命统计：出生数/性别比/登记及时性/分省 | 次年 11 月 |
| `Sach-ket-qua-chu-yeu-dieu-tra-bien-dong-dan-so-YYYY.pdf` | 人口变动调查：12 个月内的生育妇女数、CBR/TFR、分省 | 次年 8 月 |

## 4. 表格解析套路

- `pdftotext -layout` 后，列之间是 **2 个以上空格** → `re.split(r'\s{2,}')`。
- 越南数字格式：`.` 千分位、`,` 小数 → `s.replace('.','').replace(',','.')`。
- 「-」表示 0/无数据，要当 0 处理，否则整行正则匹配失败（实测 5 个省因此漏掉）。
- 解析完**必须对总数**：分省合计 == 全国公布数（本例 34 省 = 904,143，差 0）。

## 5. 交付形态

xlsx 五个 sheet：`0-说明`（来源 URL + 颗粒度 + 发布日 + 并存口径）/ `1-全国汇总` /
`2-按地区` / `3-按省市` / `4-趋势`；再配一份 csv。

说明页必须写死三句：
1. 公开颗粒度上限是什么（年度）；
2. 数据是哪天发布的（满足"近三个月内"这类约束）；
3. 两套口径（登记 vs 抽样）**不能相加**，差异来自抽样与时滞。

实测数字（2025，可直接引用）：活产 1,172,300（男 614,237 / 女 558,063），SRB 110.1，
CBR 11.5‰，TFR 1.66；调查口径 2024.4–2025.3 生育妇女 904,143。

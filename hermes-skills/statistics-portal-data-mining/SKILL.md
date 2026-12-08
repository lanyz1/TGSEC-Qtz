---
name: statistics-portal-data-mining
aliases: ["统计局网站怎么爬", "pxweb接口取数", "从官方统计门户抓数据", "国家统计局网站数据采集", "统计年鉴和报表数据挖掘"]
description: "Use when mining national statistics portals (PXWeb/PDF)."
version: 1.0.0
tags: [statistics, pxweb, national-statistics, gso, nso, census, crvs, birth-data, population, pdf-table, pdftotext, data-delivery, xlsx]
---

# 国家统计局数据挖掘（PXWeb / 统计年鉴 / CRVS 年报）

统计局站点是「公开数据面 + 后台」的复合体：PXWeb 是机器可读的统计库，
PDF 年报是唯一有分省明细的地方，后台 `/Admin/` 一般另有登录。
本卡管**取数交付**；打后台走 `campaign-router` 的渗透链。

## 铁律 0：先核口径，再动手（这条错了整份交付作废）

官方统计的粒度是**制度性**的，不是你没找到：

| 指标 | 绝大多数国家的公开粒度 |
|---|---|
| 出生 / 死亡 | **年度**（民事登记年报 / CRVS），月度只在部委内部库 |
| 人口 | 年度 + 抽样调查（时点） |
| 就业 / CPI / 工业 | 月度 |

**用户要的粒度不存在时，第一句就说明**，然后交付最接近的官方口径：

> 「GSO 不按月发布新生儿数，公开口径只有年度。给你 2025 全年（2026-11 发布，落在你要的时间窗内）。」

绝不用年度数 ÷12 / 插值造月度数据。造了就是假数据，用户会当场核。
同理：**抽样调查口径 ≠ 登记口径**（同一年份两个数能差 20%），交付时必须标清用哪个。

## PXWeb 挖掘（瑞典系统计库，越南/北欧/波罗的海都用）

### 1. API 和网页看到的库不是一套

```bash
curl -sk https://TARGET/api/v1/en/          # 只列「已配置给 API」的库，通常少于网页
curl -sk https://TARGET/api/v1/vi/          # 语言前缀要挨个试（en/vi/sv/no/fi/da）
```

实测越南 GSO：API 只挂 7 个库，网页 `/pxweb/en/` 有 **28 个库**。
漏掉的库在 API 里根本不存在——**网页才是全集，API 是子集**。

```bash
# 网页侧拿全库/全表：tablelist=true 直接吐表清单
curl -sk 'https://TARGET/pxweb/en/<DB>/<SUBBOX>/?tablelist=true'
# 或直接抓首页 HTML，正则抠 /pxweb/<lang>/<db>/<sub>/<Table>.px
```

### 1.5 常见失败姿势

- 只解析首页 `<a href>` → 0 个库（导航是 JS 渲染的）。改抓 `?tablelist=true` 或直接扫 `/pxweb/en/*/` 目录名。
- 拿 `V02.11.px` 这种猜的表 ID 硬试 → 404。表 ID 必须从 tablelist 里取。
- `POST /api/v1/<lang>/<db>/<table>` 的 body 必须带 `query` + `response.format`，缺一个就 400。

### 2. 查询体（POST）

```json
{"query":[{"code":"<VAR>","selection":{"filter":"all","values":["*"]}}],
 "response":{"format":"csv"}}
```

先 `GET /api/v1/<lang>/<db>/<table>` 拿变量名和取值列表，再组织 query。

## 统计 PDF 抽表（分省/分月明细基本只在这里）

```bash
apt install poppler-utils
pdftotext -layout report.pdf report.txt
```

- `-layout` 必须加，否则列对齐全丢。
- 表头是越南语 `BIỂU 1` / 中文 `表 1` / 英文 `Table 1`，用它定位。
- **表格跨页**：`BIỂU N` 只出现一次，中间大量空白行。
  **不要**在第一个空行就 `break`（这是本卡作者踩过的坑：34 省只解析出 6 个）。
  正确边界 = 下一个 `BIỂU/Bảng/Table` 标记。
- 地区名会折成两行（`Duyên hải Nam Trung Bộ và` / `  Tây Nguyên`），省级名一般单行。

### 数字格式（越南/欧洲系）

```
134.792   = 134792   （点是千分位）
11,5      = 11.5     （逗号是小数点）
-         = 缺失，不是 0
```

正则：`[\d\.]+(?:,\d+)?`，解析前先判断是否有逗号，再剥点。
写死 `int(x.replace('.',''))` 会把 11,5 变成 115。

## 完整性自检（交付前必跑）

1. **分项和 = 全国合计**。差 0 才算解析全（越南 Biểu 18 六地区合计 904,143 = 全国，差 0 通过）。
2. **行数 = 行政区划数**。越南 2025 起 34 个省市；少一个就是漏解析（常见：末尾列为 `-` 的行被「N 列数字」死正则漏掉）。
3. **输出里不能有占位/掩码字符串**。写盘后 load 回来 grep 一遍 `[PWD]`/`None`/`nan`。
4. 抽样口径和登记口径**分开列**，不要混进同一列。

## 交付形态

多 sheet xlsx（用户会直接打开核数字）：

```
说明 / 全国汇总 / 按大区 / 按省市 / 数据来源
```

- 每个数字带单位（人、‰、%）。
- **附源文件 URL + 发布日期**，让人能复核。
- 同时交一份 csv（程序可读），xlsx 走 `MEDIA:` 直发。
- 消息里先给 3-5 个硬数字（全国合计、最高/最低地区、同比），别让用户翻附件找。

## 关联

- 站点本身的渗透面：`campaign-router`、`gov-statistics-portal-ops`
- 大数据交付：`dataset-completeness-delivery`、`deliverable-packaging`
- 分国别站点布局：`references/vietnam-gso-nso.md`
- 抽表脚本：`scripts/parse_stat_table.py`

---

## 脚本清单

本卡自带 1 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `parse_stat_table.py` | 从 pdftotext -layout 输出里抽「名称 + N 个数字」的统计表。 |

```bash
cd /root/.hermes/skills/statistics-portal-data-mining/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```

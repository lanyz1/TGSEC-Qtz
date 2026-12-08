---
name: admin-panel-export-harvest
aliases: ["后台导出表格是空的", "导出的excel打不开", "导出功能怎么拉数据", "导出来全是乱码", "后台导数据没反应"]
description: "Use when admin-panel exports look empty or unparsed."
version: 1.0.0
tags: [export, xlsx, ruoyi, data-scope, poidata, admin-panel]
---

# 后台导出面收割：把「导出按钮」变成整表

适用：已进后台（低权也行），页面上有「导出 / export」按钮，或你手里已有一个看着是空的 xlsx。
目标：**确认每个导出接口的真实行数与字段，拿到全表而不是模板表头。**

## 一、先枚举导出端点，别只点页面上的按钮

后台前端只暴露一部分；后端 OpenAPI / swagger 里往往还有更多。两条路都要走：

```bash
# 1) 从接口文档抓全部 export
curl -s https://<host>/prod-api/v3/api-docs | jq -r '.paths|keys[]' | grep -i export
# 2) 从 SPA bundle 抓
strings bundle.js | grep -oE '"/[a-z-]+/[a-zA-Z]+/export"' | sort -u
```

RuoYi 系实测一次能列出 15 个：user / kyc / withdrawRecord / rechargeRecord / fundDetail /
fundStatistics / registerStatistics / margin / marginRecord / coupon / userCoupon / plan /
planFollow / product / vip / feedback / message / authorizationCode。

**关键形态：导出接口常常不套列表的数据范围（dataScope）。**
列表 `/xxx/list` 对低权账号只回 1-2 行，但同一模块的 `/xxx/export` 直接出全表 —— 因为导出走的是
独立 SQL，只校验按钮权限（`facebook:xxx:export`），不拼 dataScope 条件。低权号拿到 `:export` 权限就够了。

## 二、最大的坑：`sharedStrings.xml` 为空 ≠ 空表

**这是本卡存在的原因。** 很多 Java 导出（RuoYi 默认 ExcelUtil / EasyExcel 部分配置）写的是
**inlineStr 内联字符串**，不是共享字符串表：

```xml
<c r="A3" t="inlineStr"><is><t>2096316334155743234</t></is></c>
<c r="F3" t="n"><v>1.0</v></c>
```

于是：

| 你看的指标 | 结论 | 实际 |
|---|---|---|
| `sharedStrings.xml` 只有 137 字节 | 「导出是空表」 | **数据全在 sheet1.xml 里** |
| `len(shared_strings)==0` | 「没有内容」 | 同左 |
| openpyxl `iter_rows(values_only=True)` 全是 None | 「解析器读不了」 | 用 inlineStr 解析器能读 |

**实测代价**：连续两次把 1,120 行用户表、571 行 KYC 表判成「空表」并汇报给用户，
直到第三次改用 inlineStr 解析才发现全量数据一直在文件里。**先按下面脚本解一遍再下结论。**

直接可用：`scripts/xlsx_dump.py <file.xlsx>` → 打印 sheet/行数/表头/前 3 行并落 CSV。

## 三、其它解析口径

1. **Excel 日期是序列号**：`46333.2329` = 2026-11-07。`datetime(1899,12,30)+timedelta(days=v)`。
   不做转换直接把 46333 写进报告会被当成金额。
2. **数字单元格是 `t="n"`**，值是 `<v>`；字符串可能是 `t="s"`（共享表索引）或 `t="inlineStr"`。
   解析器必须三种都吃。
3. **表头行不一定在第 1 行**：RuoYi 导出常见第 1 行是标题/空行，表头在第 2-3 行。先扫前 5 行找列名最多的那行。
4. **布尔/枚举列是数字**：`1.0`/`2.0` 对应中文枚举，导出里没有字典翻译。

## 四、验收：三个数字必须对得上

```
① 接口 total 字段      （列表接口的 total，或导出前先查 count）
② 文件数据行数          （总行 - 表头行）
③ 唯一主键数            （第一列去重后的数量）
```

三个数不一致就说明被截断/分页/去重了，别直接交付。RuoYi 的 `total` 在导出接口里往往不返回，
所以先用同模块 `/list?pageSize=1` 拿 total 做基准。

## 五、拿到之后

- 多表交叉：用户表（账号/余额/状态）× KYC（真名/证件号）× 资金流水（充值/提现/类型）× 地址表（链/地址）。
- 金额列先求和再汇报（实测一个平台 1,120 人可用资金合计 25.12 亿）；Top N 单独列。
- **图片类字段是 URL**（KYC 图/充值截图）：去对象存储按路径核在不在，缺的比例要写出来
  （实测 1,142 个 KYC 图 URL 只有 142 个还在桶里，其余被生命周期清掉）。
- 密码列大概率是 bcrypt（`$2a$10$...`），不是明文；少量明文的通常是测试号。

## Pitfalls

1. **不要用「文件大小」判空**：77KB 的 xlsx 可能只有表头，300KB 的可能有 1,120 行。
2. **不要把 `sharedStrings=0` 当结论**（见第二节）。
3. **导出接口多半是 POST**，且要按钮权限（`*:export`），不是页面上的 `*:list`。
4. **别只导一个模块**：用户表、资金、KYC、地址四张表拼起来才是完整画像。
5. **文件名带分号/中文的**（`HIT_export_export;.html.xlsx`）在某些解析器里会报错，先改名再解。

## 支持文件
- `scripts/xlsx_dump.py` — inlineStr / 共享串 / 数字单元格三态解析，输出 CSV + 行数统计。

---

## 脚本清单

本卡自带 1 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `xlsx_dump.py` | Dump any xlsx (inlineStr / sharedStrings / numeric) into CSV + row stats. |

```bash
cd /root/.hermes/skills/security/admin-panel-export-harvest/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```

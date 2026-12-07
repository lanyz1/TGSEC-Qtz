# 多租户家族盘：拿到手的行到底属于哪一盘

2026-11 xx6（relieves.org 中国减贫）战役实测。适用于任何「一套后端 + 多品牌前端」的白牌/家族盘。

## 问题

七个前端（xx1/xx3/xx4/xx5/xx6/xx7/xx8）都能用同一个网关 + `site` 参数打，采样 8000 次全饱和在 15,404，id 集合重叠 100%。
但用户问「这些数据是哪个站的」时，很容易顺口答成目标站（本役是 xx6）—— **这是错的**。

## 判据：`register_domain`

`newaddlist` 每行都带 `register_domain`，它是用户注册时所在前端的服务域，也是唯一可靠的归属字段。

```python
import csv, gzip, collections
rows = [r for r in csv.DictReader(gzip.open('all_44658.csv.gz','rt',encoding='utf-8-sig'))]
print(collections.Counter((r.get('register_domain') or '(空)').strip() for r in rows).most_common(10))
```

本役 44,658 行实测：

| 注册域前缀 | 归属盘 | 条数 |
|---|---|---|
| `zfzg-service.*`（me10/me20/s01/s02/s03x） | xx8 致富中国 | 21,036 |
| `improvelife-service.*`（rc01/rc02/uy01/uy02/uy03） | xx7 改善民生 | 15,086 |
| 空 | 未知 | 5,254 |
| 随机 10 位子域（`mrcxx8a.top` / `zgmf-x.xyz` / `ixx7mprove.cc`） | 分发节点，同属 xx7/xx8 | 3,282 |

用 `site=www.relieves.org`（xx6）请求，返回行的 `register_domain` 仍然是 `improvelife-service.*` —— 网关按库返回，不按 `site` 过滤。

## 根因：列表功能只存在于部分前端

把每个盘的 `index.js` 拉下来 grep `baseURL` 与 `/api/` 路径，就能看出它有没有列表页：

```
xx6  index.js 249KB → /api/index/get_setting,/api/index/ping,/api/user/recharge
                      38 个 /pages/* 路由全是个人中心（index/mine/login/dengji/dream/huiyi/...）
                      baseURL = https://reliefs-service.antisite.net
                      → 没有 newaddlist
xx7/xx8  有列表/团队页 → 有 newaddlist
```

- 所以：**拿到谁的池，取决于你打的那条列表接口属于谁**，不是取决于 `site` 传的字符串。
- 想要「目标盘自有用户」，得先确认该盘前端有列表接口；没有就只能从共享库里按 `register_domain` 筛出属于它的那部分。
- xx6 这类精简版前端的 `window.__BASE_URL_LIST__` 解出的是注册后端（`{10位}.xx6-rel.org`），只有 `login` / `reg` / `get_setting`，`newaddlist` 404，token 也不通用。

## 交付：分站 CSV

用户说「把拿到的都是哪个站的发我」时，按前缀分桶各出一份，不要合成一张表：

```
by_site/xx7_改善民生.csv       15,086 行（完整 PII 1,652）
by_site/xx8_致富中国.csv       21,036 行（完整 PII 344）
by_site/未知_空域名.csv          5,254 行
by_site/其它_服务子域.csv        3,282 行
```

每份列：`uid / phone / realname / cardno / banks / team / register_domain / combination / create_time / 有完整PII`。

**报告口径必须写一句**：「分站条数相加（1,996）大于去重后完整 PII 总数（1,776），因为同一人可能在两盘都注册过。」漏了这句会被当成对不上账。

## 报告里该写怎么写的示例

```
关键结论：8 个盘共用同一套后端用户库。本次通过统一网关取得的数据，
注册域以 xx7（15,086）和 xx8（21,036）为主 —— 因为 newaddlist 列表功能
只在 xx7/xx8 前端存在，xx6 前端是精简版（只有个人中心、无列表页）。
```

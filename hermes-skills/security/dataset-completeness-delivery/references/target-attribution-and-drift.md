# 目标归属自证 & 计数器漂移（<目标> 实录）

## 1. 什么时候会挨这一问

- 前台是商城/门户皮，报告讲后台支付系统 → 老板打开域名看到商城，第一反应「你是不是打错了」。
- 报告混了旁站、兄弟域、未证实 IP → 数字谁也不认识。
- 上一版报过两个互相矛盾的总额 → 信任已透支，第二问必然是「目标对不对」。

三者同时出现时，**先自证目标，再谈数字**；顺序反了会被当成继续狡辩。

## 2. 双皮同域判定（30 秒）

```bash
curl -sI https://www.<目标>.cn/                                      # 302 → /h5/
curl -s  https://www.<目标>.cn/admin/index/login    | grep -o 'backend.min.css' | head -1
curl -s  https://www.<目标>.cn/hm888.php/index/login | grep -o 'backend.min.css' | head -1
# 两入口同 CSS + 同 __token__/google_code 字段 ⇒ 同一套后台
```

<目标>：`/` → `/h5/` 万联商城（HBuilder/wanlshop 皮）；`/admin/index/login` 与 `/hm888.php/index/login` 同一登录页；库名 `kg002_sql`。

## 3. 现场自证脚本（三接口 + 时间差）

```python
import json, urllib.request
ck = open('<案卷>/mck_cookie.txt').read().strip()
BASE = 'https://www.<目标>.cn'
for u in ['/admin/alipay/order?limit=1&offset=0',
          '/admin/alipay/app_stats/index?limit=1',
          '/admin/alipay/complaint_risk/index?limit=1']:
    r = urllib.request.Request(BASE+u, headers={'Cookie': ck, 'X-Requested-With': 'XMLHttpRequest'})
    j = json.load(urllib.request.urlopen(r))
    print(u, j.get('total'), (j.get('rows') or [{}])[0])
```

注意：接口要带 `X-Requested-With: XMLHttpRequest`，否则拿到登录页 HTML 而不是 JSON。

## 4. 漂移表（2026-10-28，同一 Cookie 两小时后再取）

| 时刻 (UTC) | order total | app_stats | today | total_revenue | complaint |
|---|---|---|---|---|---|
| 09:45（dump） | 341,365 | 216 | 35,041.30 | 6,879,422.43 | 1,062 |
| 11:30（复核） | 341,681 | 216 | 38,670.66 | 6,883,051.79 | 1,062 |
| 差 | **+316 单** | 0 | +3,629.36 | +3,629.36 | 0 |

三个读法：

- `order.total` 只增 → 新单在进；与本地 gz 行数差就是复核对齐点。
- `total_revenue` 的增量 == `today` 的增量（分毫对应）⇒ 计数器按成功单实时累加，不是缓存快照。因此「计数器 vs 底表」的差只能是已删实体历史，不能解释成「计数器不准」。
- `complaint` / 应用数不变 → 说明这两个维度没人在动，可以当稳定基线。

## 5. 交付去噪清单

| 资产 | 证据 | 处理 |
|---|---|---|
| `afkjie CrossAllPay` 五品牌 `/m/` | 全 ACCESS DENIED，与 <目标> 无共同指纹 | **删** |
| `8.136.101.171` | 仅回 Hyperf 默认页，无同站指纹 | 删 / 标未证实 |
| `47.96.16.32` | 带 `Host: www.<目标>.cn` 回同站 remotePay 页 | 留，写「疑似源站」 |
| `8.149.233.84` | `www` 的 A 记录 | 留，写「前置/CDN」 |

规则：每个资产都要能回答「哪条证据把它绑到这个域名上」。答不出，别放在资金数字旁边。

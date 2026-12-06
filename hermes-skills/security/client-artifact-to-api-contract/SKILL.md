---
name: client-artifact-to-api-contract
aliases: ["只有个APK怎么找接口", "从H5包里还原接口", "前端包里扒接口清单", "产物里翻后端地址"]
description: "Use when 只有 H5 bundle/APK 等客户端产物，要复原可调用的后端 API 面。"
---

# 客户端产物 → 可用 API 契约

适用：拿到一个 SPA/H5/App 的 bundle 或包，要在**不靠字典爆破**的前提下把后端接口面完整摊开，并判清每个接口的数据解锁条件。

**核心判断：字典猜路径是最后手段，不是第一步。** 一个 Vite/webpack bundle 里，真实调用的接口是**有限且可枚举**的；264 条字典路由全 404、而 bundle 里一次抽出 66 个真调用，是常态而不是巧合。

## 一、从 bundle 抽「调用」，不是抽「字符串」

1. 定位请求封装。找 `axios.create` 的实例名、`request(`、`fetch(`、以及被 minify 后的单/双字母封装（形如 `ve("/v3/...")`、`Ze.get(...)`）。
2. **抽调用点全量**，正则按封装名匹配，而不是在全文里 grep 路径字符串：
   ```python
   calls = sorted(set(re.findall(r'\b[A-Za-z_$]{1,3}\(\s*["\'`](/[^"\'`]{2,80})', js)))
   ```
   漏掉的关键是**二次确认 base**：抽出的可能是相对路径（`/me/team`），真地址 = `base 常量 + path`。
3. 找 base：grep `baseURL`、`/api/v1`、`/api`、`prod-api`、`VITE_`；Vite 项目还要看 `<script type="module">` 里内联的 env 与 `runtime` chunk（常见 `registration-runtime-*.js` 单独一块）。
4. 同时抽三样高价值残留：**前端路由表**（`path:"/team-income"` 一类）、**i18n key**（文案能反推字段语义）、**内联的备用/防封域名**。
5. sourcemap 先看一眼：`sourceMappingURL` 为 `[]` 就是删了，别在 `.js.map` 上耗时间。

配方与完整正则：`references/bundle-request-wrapper-mining.md`。

## 二、路径参数类型要实测，不要猜

同一个对象常有两套键：**数字自增 `id`** 与 **对外 `publicId`/UUID**。列表接口回 `id`，但详情路由只吃 `publicId` —— 用数字 id 打详情恒 404，会让人误判「没有详情接口」。
- 拿到列表后，先打印一行的全部键名和值形态，再决定路由拼哪个字段。
- 404 不等于不存在：先用**已知合法**的对象（自己所在的、刚创建的）打一次，通了再换参数。

## 三、数据面按照「成本从低到高」推进

1. **browse / list / search 变体**（`?page=&q=&keyword=`）：一次列表胜过万次爆破。把 `members/users/orders/investments/teams/communities` 各配 `browse` 后缀跑一遍，命中一个就够本。
2. **详情接口**：通常只对「关系内成员」可见 → 先建立关系再读。
3. **写入型 join/apply**：很多会员制/社区制平台对 `POST /{res}/{id}/apply` **空 body 自动通过、无人工审核**，加入后详情立刻回 `officers`（真名 + 数字 uid）。这是最便宜的真名来源。
4. 字典爆码：只在前三步都封死时用。

## 四、判清「解锁闸」，别把闸当成洞
data surface 常带三重闸，判错会重复投入：

| 闸 | 指纹 | 处理 |
|---|---|---|
| **固定预览池** | 每资源都回同样 15 条，换资源不换人；N 个资源 × 15 槽只去重出 ~1 个固定集合 | 这是全站核心池抽样，**不能按资源累加**，覆盖率会虚高几个数量级 |
| **角色闸** | `isFounder` 恒 false；`role-candidates` 403「仅发起人可设置」 | 批量赋值塞 `founder/role/owner`、PUT/PATCH 全部无效；别在提权上反复试 |
| **付费/权益闸** | join 回 422「每位成员至少需要 N 天有效权益」 | 这是业务前置条件，不是漏洞；换别的面 |

- 三态 oracle 很常见：`422 不存在 / 409 已解散 / 200 成功并回全员`。用它枚举比枚举错误页信息量大。
- 分页参数（`page/limit/per_page/size/take/preview`）在「固定预览」接口上**全部无效**——先证明它有反应，再依赖它。
- 解散态、下架态的资源通常是**物理无数据**（GET 也 404），别计入缺口。

## 五、限流：实测窗口，不信响应头

- `X-RateLimit-Limit: 10` + `Retry-After: 1` 可能对应**实际 12 秒窗口**。以实测为准：发到 429，记录时间差。
- 429 循环必须有**上界**（最大重试次数 / 最大等待），否则扫描器会静默空转把整轮跑废；退出前把已完成结果 flush 落盘。
- 限流键通常是 **IP**：换出口（socks 池）立刻恢复，且能并行。并行收割器要能按稳定键（publicId 之类）**resume**，单个出口掉线只丢一条。

## 六、源站直连与 SNI

高防/CDN 下面那台真机常见**不校验 Host**，但**校验 SNI**：
- Python/requests 连 IP 时 SNI 发的是 IP → 400 / SSL EOF。必须让 SNI 带域名：
  ```bash
  curl --proxy socks5h://127.0.0.1:9050 --resolve '<域名>:443:<源站IP>' 'https://<域名>/api/v1/...'
  ```
- **`code=000` + 有 body = 上一次请求的残留文件。** `-o /tmp/o.txt` 前先 `rm -f`，或直接 `-o -`；否则会把旧内容当成命中，得出「源站不校验 Host」的错误结论。判连通看 `%{http_code}` 与 `%{size_download}`，不看文件是否有内容。
- 源站管理面（`/admin`、`/telescope`、`/horizon`、`/_ignition`、`.env`、`.git`）要单独扫一遍：高防下可能全 404，也可能全开。

细节：`references/origin-sni-probing.md`。

## 七、交付口径：先验 ID 空间再相加

客户端产物里同时存在多套 ID 是常态：自增用户 uid（小整数）、文件/对象存储键（8 位随机）、雪花 ID（18–19 位）。**永远不能相加。**
- 每套先打 `Counter(len(str(v)) for v in ids)`；长度集合非单值就是两套体系。
- 混算指纹：**交集恰为 0**、**max 跳一个数量级**、**p99 断崖**。出现任一条，先怀疑体系不同，不要报「新增 N 万」。
- 分母与分子同源：平台用户数用**同一接口自增 id 的 max/p99** 估，不用文件键数量。
- 交付件里显式写一行「两套 ID 禁止相加」，并把作废版本改名 / 标 `SUPERSEDED`，不要就地改数。

## 八、坏 ZIP / 加固 APK

APK 打不开先分诊，别急着断定「加固需要脱壳」：
- `Range: bytes=0-0` 比对远端总大小 → 证明下载完整。
- 扫 EOCD / 中央目录签名：**全无** 而局部文件头 `PK\x03\x04` 连续 → 这是被故意做成无中央目录的包。
- 按 LFH 顺序手工遍历（读 name/compressed_size 后 `zlib.decompress(data,-15)`）可完整解出，`classes.dex` 出来即为合法 Dalvik。
- 解出后先看加固指纹：`assets_ijiami.dat` + `lib*libexec*.so` = 爱加密（VMP，成本高）；`libtmessages.*.so` = Telegram 分支。so 里的域名命中常是**符号名误报**，需确认是 C 字符串常量再采信。

配方：`references/broken-zip-apk-extraction.md`。

## 交付前自检
- [ ] 接口清单来自 bundle 调用点，不是字典猜的；base 前缀已二次确认
- [ ] 每个 404 都用「已知合法对象」做过阳性对照
- [ ] 固定预览池已识别，未按资源累加
- [ ] 角色/付费闸已判明，没有当成可提权
- [ ] 限流窗口是实测的，循环有上界
- [ ] 源站结论来自 `%{http_code}`，不是残留文件
- [ ] 多套 ID 已验长度分布，分母与分子同源

## 支持文件
- `references/bundle-request-wrapper-mining.md` — 封装调用抽取、base 重建、Vite/runtime chunk、正则与去噪
- `references/origin-sni-probing.md` — `--resolve` + socks、SNI 校验、残留文件陷阱、源站管理面扫描
- `references/broken-zip-apk-extraction.md` — 无 EOCD APK 手工 LFH 解包、加固指纹分诊

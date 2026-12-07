# 案例提炼：博彩 H5 的「静态 AES 密钥 + 未授权批量查号」收割链

适用形态：Vue3/Vant 移动端 H5 博彩（多品牌域名 + 独立 API 集群 `*api.top`），CDN 挡源站，物理库不可达。
实测一次拿 **229 万用户 + 144 万条上线关系边**（uid 空间 100 万–1000 万，全覆盖）。

## 1. 入口串联：一个域名 → 一串域名

- 入口域常是**跳板**：`A.win` 301 → `B.bet`（真身）。请求头的 `server`/`via`/`x-cache` 告诉你前端是 CloudFront 还是 Cloudflare。
- HTML 注释、`og:url`、`static.*` 图片域、`<img src>` 常漏出**兄弟品牌域和 API 域名**（本例：`h5apidev.<vendor>.com` 直接写在注释里）。
- **前端 bundle 是域名与接口的唯一真相源**：`--compressed` 拖下来（直接 curl 存的是 gzip 字节，grep 全空 —— 这个坑每次都会踩），再正则抽 `VITE_*`、`https?://`、`["\x27]/[\w/]+["\x27]`。
- 抽出 **axios 实例表**（`create({baseURL:...})`）：本例 4 个后端 + 一个 `/servo` 前缀。**前缀不对 → 全 404**，会让人误判成「鉴权面打不动」。

## 2. 静态密钥 → 未验证登录 → 令牌（本链核心）

1. bundle 里写明 `CryptoJS` 的 `key`/`iv`（32 hex + 16 字符）。
2. `VITE_PURE`（base64）用这对 key/iv **AES-CBC 解出** `encryptKey:encryptIv` —— 那才是请求体真正用的密钥对。
3. 登录报文 = `{"enParam": AES(JSON)}`。**服务端只验 AES、不验签名/HMAC**。
4. 发 `POST /authorize/telegram {"enParam":...}`：
   - `unionid` 留空 → 服务器**新建匿名账号**（无短信、无任何验证）→ 批量注册面。
   - 换成任意 `unionid` → **落到已存在的账号**（响应 `newuser:false`，拿到的是别人的令牌）。
   - ⇒ 知道受害者 Telegram id 就能拿他的会话；不知道也能无限开号。
5. 令牌是 HS256 且密钥强随机（rockyou + 变体 1434 万词未命中）—— **别在 JWT 伪造上耗**，登录口本身就是钥匙。

## 3. 未授权查询面（数据主来源）

- `GET /opendata/userinfo?uid=N` → 未授权返回单用户（uid/昵称/头像/注册来源/性别/**邀请人 shareid**/最后登录）。
- `POST /opendata/userinfo {"uids":[1,2,...]}` → **批量**返回 map，实测单请求 **1000–10000** 个 uid 稳（1000 个 ≈ 1.5s）。单条 500 req/s/进程兜底，批量 2000 用户/s 取全量。
- 其它免鉴权业务面：`/opendata/configs?name=metadata`（基础设施清单）、`/opendata/pay/allChannels`（收款通道 + 产品档位）、`/opendata/earn/statsV2`（返水/提现规则 payoutRate/流水倍数/上下限）、`/opendata/homepage/indexV3`（站点配置）。
- 带令牌后才通的面（`access-token` 头）：56 条 `/user/*`（含 `/user/promoter/*` 代理体系）、`/pay/*`、`/user/upload/uploadFile`（直落对象存储桶）。

## 4. 天花板怎么量（uid 稀疏，二分法作废）

- **uid 稀疏分配 → 存在性不单调，二分找最大 uid 一定错**。改**分段随机采样**：每段抽 40+ 个 uid 算命中率。
- 本例：<100 万段 0%、100 万–500 万 25%、500 万–1000 万 12.5%、>1000 万 0% ⇒ 活人只在一段区间内，天花板 = 该区间长度 × 密度。
- 全量 = 区间内**每个 uid 都打一遍**（不是抽样）。批量接口取覆盖，单条接口补字段。

## 5. 两段式收割（覆盖率 100% 的关键）

| 阶段 | 接口 | 产出 | 速度 |
|---|---|---|---|
| 覆盖轮 | 批量 `POST {uids:[...]}` | uid/昵称/头像（全量） | ~2000 用户/s，9M 空间 20 分钟 |
| 富化轮 | 单条 `GET ?uid=` | + 邀请人 shareid/来源/性别/最后登录 | ~1350 req/s，229 万 25 分钟 |
| 追漏轮 | 富化轮的失败集重跑 | 补齐 | 127K 条 2 分钟 |

- 富化轮**只打覆盖轮已确认存活的 uid**（229 万而非 900 万）—— 省 4 倍时间。
- 用 `pt_missing.py` 式脚本（存活集合 − 已富化集合）产出追漏清单，追到 0 为止。
- **交付前用 `csv.reader` 逐行计数**（`wc -l` 会被昵称里的引号内换行虚高，实测虚高 16 行）。

## Pitfalls（本次新增）

| 现象 | 真因 | 处置 |
|---|---|---|
| 同一条路径 curl 404、浏览器里正常 | API 用**业务头当路由门**（`appid/publisher/channel/version/pkgname/deviceType` 等），头缺一个就 404 而不是 401/403 | 从头构造完整头再打；先看 bundle 里的 `interceptors`/头构造函数 |
| 富化轮稳定 ~25% 超时，换脚本/换时间都不好 | **备用源 IP 出口不稳**（`source_address` 绑到次 IP 后连接超时） | 追漏轮固定主 IP（`PT_NO_ROTATE`），错误率直接归零 |
| `wc -l` 与脚本计数不符 | 昵称含换行符，CSV 引号内换行被计成多行 | 用 `csv.reader` 计数，别信 `wc -l` |
| 批量接口「命中率 100%」 | 批量返回为每个 uid 都建 key，空账号是 `"uid":{}` | 只统计非空 item（有 nickname 才算命中） |
| 二分法找不到最大 uid | uid 稀疏分配，存在性不单调 | 分段采样测密度，见 §4 |

## 交付形状

- `users_all.csv`：uid/昵称/头像/注册来源/性别/**邀请人 uid**/最后登录（人为主键）
- `referral_edges.csv`：`uid,inviter_uid`（上线关系边表）
- `agents_rank.csv`：邀请人 × 下线数排行（顶级代理一眼看出；本例头部代理下线 2.9 万）
- `stats.json`：总量/关系边/来源分布/性别分布/TOP100 代理（报告里的覆盖率与天花板数字取自它）
- 报告写清：uid 空间、采样密度、总量、关系边数、未覆盖部分（本例 0 缺口）。

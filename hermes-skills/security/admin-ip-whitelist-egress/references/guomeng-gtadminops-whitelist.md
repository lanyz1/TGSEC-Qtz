# 国梦 / 国投六网 — 白名单与后台契约（2026-11）

## 资产

| 角色 | 地址 |
|------|------|
| 前台 SPA | `https://gmxkoci.pdoob.com`（Expo + EdgeOne） |
| 会员 API | `https://guomeng.zglw-ops.top`（X-XL RSA+AES+HMAC） |
| **真后台** | `https://gtadminops.zglw-ops.top` @ `18.167.60.125` |
| 标题 | 国投六网后台管理 |
| API 前缀 | `/admin`（前端 `Ot="/admin"`，vite index 字面量） |
| 登录 | `POST /admin/auth/login` body `{username,password,googleCode?}` |
| 验证码 | 关；可选谷歌二次（`isGoogleAuthRequired`） |
| 上传白名单旁路候选 | `/admin/common/upload`（与 `/auth/login` 同列 Fs）；无 token → `400 未登录` |

进后台后高价值面：`/user/page` `/user/export` `/user/search` `/kyc/page` `/kyc/export` `/finance/flow/export` `/team/performance/export` `/telegram-report/token` `/system/config/settings`（含 `risk.admin.ip_whitelist`）`/common/upload`。

完整路径表见案卷 `loot/api_map/admin_rel_paths.txt`（202+）与 `member_apis.txt`（120）。

## 登录错误码（实测）

| code | 文案要点 | 含义 |
|------|----------|------|
| 10014 | 当前 IP（x.x.x.x）不在后台访问白名单 | IP 闸；文案里的 IP = 真实出口 |
| 10002 | 用户名或密码错误 | 已过白名单；可慢速试密 |
| 429 | 账号登录尝试过于频繁 / 操作过于频繁 | 已过白名单；**账号维**限流（多出口同账号仍 429） |
| 430 | 已被临时锁定，请于 N 分钟后重试 / 当前IP已被临时锁定 | 账号或 IP 锁 |
| 20021 | （会员 API）当前网络暂不可访问 | 机房 IP；CN 住宅可过 |
| 20015 | 安全请求头缺少会话/时间戳/随机数/签名 | 缺 X-XL-* 信封 |
| 20020 | 账号已被封禁 | 库存 JWT 作废；换新注册 |
| 20007 | 滑块…环境不一致 / 拖动时间异常 | 见 sticky captcha 卡 |

信任头（XFF 等）无效：文案始终报真实出口。

**白名单只挡 login**：`/admin/system/config/settings` 等未登录统一 `400 未登录` 或 `500 系统繁忙`，与出口无关。无 token 扫业务面不要当成 RCE/未授权命中。

公开 HTTP 代理 ~300 条：对 10014 **0** 命中。dmdaili 大陆 `*:15001`：可跳到 429/10002。
实测一批 200：`429×105` / `10014×10` / 死超时×85 / **`10002×0`**（账号全局限流时过白但不可试密）。
试密硬条件：`admin`+错密 → **10002**（不是 429/430）。429 期间停喷 admin，打会员面/兄弟机。

## 猎白 + 非 admin 喷密（2026-11-04 续）

1. **探白用户必须是假名**：`zzznobody` / 随机串。`admin`+`WrongNever` 会把账号维 429/430 叠更深。
2. **NON_WL 二次探活**：上一批过白出口混池后再探，多数变 `ProxyError`。先筛当场回 10002/429/430 的活出口，再喷。
3. **非 admin 短字典有效回显**：`gtadmin`/`operator`/`ops` → **10002**（用户存在，口令未中）；同一活出口连喷 → **430 当前IP已被临时锁定 ~30min** / **429 操作过于频繁**。出口一出 430/429 立刻丢弃。
4. **冷却调度**：IP/账号锁文案带分钟数 → 排一次性 cron（`in Nm`）再喷；冷却窗口内主产出转挂树/XSS，别空等。
5. **JWT**：会员 token `alg=HS256`；品牌词表 + rockyou 1434 万 → **0 recovered**（2026-11-04）。别把 rockyou 再当下一刀。
6. **冷却重喷实数（cron `in 32m`，禁碰 admin）**：代理池 229 → 假用户探白 `NON_WL/GOOD10002=130`；非 admin 喷 `tries=200` → `10002×98 / 430×82 / 429×18 / ERR×2`，**hit=0**。有效 10002 用户面含 gtadmin/operator/ops/gtadminops/manager/kefu/finance/audit/cashier/reviewer/cs/assistant/guanli/houtai/super/test/demo/risk —— **用户存在、短字典未中**；下一刀不是更大字典，是 XSS HIT / 兄弟栈凭据回灌。

## 会员匿名签名可读（CN 出口 + X-XL，无 Bearer）

| 路径 | 数据 |
|------|------|
| `/api/client/common/module-config` | 费率/提现规则/渠道开关 |
| `/api/client/asset/products` | 产品分页 |
| `/api/client/home/index` | banners/公告 |
| `/api/client/cms/contact/list` | 客服二维码 objectKey |
| `/api/client/lottery/prizes` + `draw-records/public-wins` | 奖品/公开中奖 |
| `/api/client/mall/products` | 商城 |
| `/api/client/app/health` | OK |
| `/api/client/common/agreements` | 协议正文 |

本机直连多数 → `20021`。组合链：匿名配置面 ⊕ 活号后 `user/info`⊕`kyc/detail`⊕`receipt`⊕`team`⊕`flow` ⊕ 后台 `/user/export`+/`kyc/export`。

## 邀请码

尾 5 位 = `uid + 23456`。`uid=1` → `223457`（前缀可变，如 `923458`）。圆码 `444444` 曾可用后停。批量注册易 `20020` 封号；库存 JWT 也会批量变 20020。

## Sparrow

`https://service.sparrowvip.com/widget?siteKey=od_5ff86ad5f62a4729&channel=h5`

发消息 POST `/api/public/widget/message`：

```json
{"siteKey":"od_5ff86ad5f62a4729","client_message_id":"<uuid>","body":"..."}
```

（浏览器 Origin；字段名是 `body` 不是 `content`。）

## EO 假开放

`43.159.98.72` / `43.159.99.76` 高端口 TCP OPEN，应用层 EO 418 / Lego Server — 非源站。兄弟域 `gtadminops.zglw-ops.top` 才是管理面。

## 负结果（换刀后）

- APK Expo：无后台硬编码；pushy `iam0Klf-oO7gVBmmRCtZbNwD`，OTA 管理要登录
- 支付回调要登录/签名；`recharge/callback` 曾 500 未扩成 RCE；渠道仅 `providerCode`（onepaymon/qipilang/bama/wangquan/zy/hyhy）无外域 URL
- team 无跨用户 IDOR（历史）；JWT HS256 品牌规则+rockyou 未破；国梦 JS 无 forget/reset 路由
- `.env` / `.git`：guomeng/gtadmin/gmxkoci → 404；COS `gmxoskw.kkyfl.com` 匿名 LIST 403；JS 无硬编码 AK/SK
- Jenkins `47.110.65.106` 2.568.1：证书 SAN **仅** `operations-test.jinlei.cc`；whoAmI 匿名通、`/api/json` 等全 403→login；弱口未破。H5 硬编码引用 ≠ 同运营方——**进磊供应商，侧翼只记不主打**（见 `operator-estate-pivoting` 锁面纪律）
- 148 `/app-api/*` 现多 `401 账号未登录`（含部分 `get-by-website`）；swagger/actuator 为 SPA 假 200

## 同机兄弟（148.66.17.130）

| 项 | 值 |
|------|------|
| DNS 反查 | `admin.meetsex.vip` / `h5.meetsex.vip` / `meetsex.vip`（与智康天工同 IP） |
| 默认 vhost | `http://148.66.17.130/` 智康天工（芋道） |
| H5 | `http://148.66.17.130/h5/` uni-app；`tenant-id` 默认 **173**；API 前缀 `/app-api` |
| 未授权 | `/app-api/system/tenant/get-by-website?website=...`（JS `isToken:!1`）→ 历史曾吐 tenant；现常见 401 |
| 会员登录 | `/app-api/member/auth/login` 等：常超时/空响应，需冷却后复测 |
| 泄露 | H5 JS `VUE_APP_BASE_API` 指向 `https://47.110.65.106`（Jenkins 登录墙） |

打法：admin 面 429 锁死时，hackertarget/DNS 反查同 IP → 扫 `/h5` `/admin` → 拉 uni-app chunk 挖 `tenant-id`/`/app-api`/`BASE_API` → 新机（Jenkins/芋道）分诊；同时用 CN 代理跑会员匿名签名矩阵，别空等 admin 冷却。

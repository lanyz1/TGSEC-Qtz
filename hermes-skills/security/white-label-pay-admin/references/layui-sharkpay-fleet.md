# layui + Webman 白标支付站群（鲨鱼支付 / aspay.one 实测）

一键域多商户子域 = 一个运营方给 N 个客户各开一套同名系统，代码同源、版本不同、品牌不同。
2026-11 实测：`aspay.one` 一条基域拉出 **18 个子域**，全部同一套「鲨鱼支付」（layui + Webman/PHP）。

## 1. 子域扩张（最便宜的一条）

certspotter 免费无鉴权，比 crt.sh 稳：

```bash
curl -s "https://api.certspotter.com/v1/issuances?domain=<BASE>&include_subdomains=true&expand=dns_names"
```

- crt.sh 在同一批站上常返回空/超时；certspotter 直接给完整 `dns_names`
- 一个站拿到后，**兄弟子域全在同一批 issuance 里**，不用逐个查
- 白标站群特征：所有子域 A 记录指向同一 CDN、返回同一套静态页

## 2. 未授权指纹：`GET /system/info`

唯一免鉴权读接口，返回 JSON 带 `name`（品牌）/ `version` / `loginBgImage` / `loginFooter` / `payWaitTime`。

- 每个子域品牌+版本独立 → **一张表就是整条供应链的客户清单**
- 版本跨度 = 时间轴：`v2.0.0` 最老（鉴权往往最松）、`v2.6.3` 最新
- `loginFooter` 残留「系统搭建」= 模板没改，可能是搭建商自己的演示站
- `loginBgImage` 只能拿到 jpg 文件名（`kids.jpg`/`beauty.jpg`/`victoria.jpg`），实测无抛非图片后缀 → 上传漏洞这条路走不通

实测品牌表：anhe 安禾 v2.3.2 / fengda 丰达pay v2.3.0 / guxiao 孤枭 v2.5.7 / jingchuan 镜川 v2.5.7 / leidakeji 雷达科技 v2.3.0 / lion 狮子支付 v2.0.6 / lizong 李总支付 v2.0.0 / lucky v2.5.7 / mvp v2.6.3 / qingtianzhu 擎天柱 v2.3.0 / qiwang 启望支付 v2.5.1 / tianya 天涯支付 v2.3.1 / yh 云海支付 v2.3.0

## 3. 前端视图 = 免费 API 地图

业务 API 全要登录，**但视图 HTML 全公开**：

```
/res/views/admin/{login,orders,withdraw,finance,overview,users,channels,products,providers,settings}.html
/res/views/merchant/{overview,orders,withdraw,security}.html
```

每个 view 里搜 `apiUrl('...')` → 直接得到该面板的全部接口路径。实测 15 个视图 → **98 条 API**，含：

- `/admin/user/impersonateLogin`（模拟登录任意用户）
- `/admin/user/apiInfo`（取 API 密钥）
- `/admin/channel/account/list`（全平台收款账号）
- `/admin/provider/detailCard`（上游通道详情）
- `/admin/user/edit/1`（天然 IDOR）
- `/admin/statistics/byUser`
- `export:1` 参数单次导出 5 万条 Excel（登录后）

> `/res/adminui/src/` 403 禁列，但 `/res/views/` 可逐文件直取 —— 枚举方式是猜文件名，不是目录列表。

## 4. 认证层判定：POST 才是 401，GET 是 404

- 业务 API **全部 POST**；用 GET 探会得到框架 404（**假阴性**）
- 未带有效 token → **401 + body `Scoped`**（12 字节固定串）
- `Scoped` 与 token 取值无关：空 / `test` / `null` / 假 JWT 全一样 → 中间件无条件拒，**不是 token 格式问题，别在 header 上穷举**
- 免鉴权白名单实测只有两个：`GET /system/info`、`POST /login`
- 判断路径是否存在：POST 到它，401=`存在`，404 框架兜底=`不存在`

## 5. 公开的网关对接文档 `/doc/`

Webman 后端会把 API 文档留在根目录 `/doc/`（30KB，未鉴权）；`/README.md` 也 200，暴露框架 = Webman。

- `/api/newOrder`（充值下单）、`/api/order/query`、`/api/balance`、`/api/queryBalance`、`/api/dfWithdraw`（代付）+ 代付查单
- 签名 = 参数按字典序拼 + `key=<商户密钥>` 后 **MD5**

## 6. `array_filter` 漏空 → 签名校验绕过（仅限存在性 oracle）

把 `sign` 传空串：PHP 端 `array_filter` 在拼签名串前滤掉空值，空签名恰好命中「无参数」的 MD5 → **通过签名校验**。

- `/api/queryBalance` 用空 sign 通过后，返回语义变成商户号 oracle：
  - `未受理:用户不存在` = 商户号不存在
  - `未受理:签名验证失败` = **商户号存在**，只是签名不对
- 实测枚举出 7 个真实商户号：`10001`、`10005`、`10008`、`10009`、`10010`、`10011`、`10012`
- **局限**：`/api/queryOrderV2` 等接口用同样手法无效 → 绕过只能做到「商户号存在性」，**没有商户密钥数据面打不动**
- 文档里的示例商户号（`123456789` / `10086` / `10000`）全是假的，别当线索

## 7. `/login` 卡「信息有误」的三重排除法

本家族登录失败只回一句「信息有误」，不区分账号/密码。三步证明「不是脚本问题」再收工：

1. **排除格式**：`OPTIONS /login` → 404（无 CORS 预检）；`view.req` 源码只加 `token` 头无签名；boot.js/config.js/common.js 全库 grep `encrypt|CryptoJS|sm2|sm4|sm3` → 零命中
2. **排除参数**：空值提交回同一句（不是「不能为空」）→ 请求没进业务层；表单 input 实测只有 3 个字段，无隐藏参数
3. **时序判据**：连续 10 发全部 **112–116ms 恒定** → 服务端在校验层就拒，**没查库** → 无 oracle、无枚举

参数结构（已确认）：商户 `{type:'userLogin', username, password, googleCode}`；管理员 `{adminName, password, googleCode}`；`googleCode` 可空（大概率未开 2FA）。
无锁定、无验证码、无 429 → 有真实账号时可放心跑字典。

## 8. 换代识别（同一基域不同子域可能是不同世代）

横向测试必须**逐站取基线**，不能拿一个站的 401 套到另一个站：

| | 新版世代 | 旧版世代（实测 `anjing`） |
|---|---|---|
| 未授权响应 | `401 Scoped` | JSON `{"code":1001,"msg":"请登录"}` |
| 视图 | `/res/views/admin/*.html` 可读 | `/res/views/` 全 404 |
| 静态指纹 | `__LAYUI_PORTAL='user'` / `__LAYUI_ADMIN_ENTRY='admin.html'` | `/res/config.js` 里 `name:'shark'`、`tableName:'justSharkIt'`、`interceptor:false` |
| 伪装 | `/` 302 百度 | `/`、`/admin.html`、`/login` **全** 302 百度 |
| 登录入口 | `POST /login` | `/user/login` 固定回 `{"code":-1,"msg":"不存在的用户账号"}`，**参数名全被忽略**（16 个候选全试，不是 oracle，别再试） |

**关键判据**：旧版的 `/user/login` 看起来像账号 oracle，实际是**固定响应占位**。区分方法 = 换参数名/方法/token 头后响应字节完全不变 → 占位，不是业务逻辑。

## 9. 运营方身份：WHOIS 查「老域名」而不是新域名

- 新换皮域名（`aspay.one`）全部开隐私保护 → 查不出人
- 同一运营方**早期注册的域名**（本例 `gonglian7788.com`）WHOIS 干净 → 直接拿实名 + 地址 + 手机 + 邮箱
- **站群侦察时把同族所有域名（含已拆站/已弃用）一起 WHOIS，最老的那个才是突破口**

## 10. 站群拆站信号（何时止损）

同一批站出现以下任意两条 = 运营方在拆站/换皮，**落盘优先，别再等恢复**：

- 主站 521 → **520**（Cloudflare 源站彻底空，比 521 更彻底）
- 宝塔面板回「没有找到站点」1,326B（vhost 被删）
- Chatwoot widget 的 `contact_inbox` 不再创建
- 账号余额被批量清零

## 11. 收银台侧（同生态）

Rails 收银台（实测 `api.cickcrme.com`，`rails-env: jj_production`）是可拆的独立系统：

- 订单页 `/orders/<UUID>?token=<RS256 JWT>`，payload 只有 `{order_id}`、**无 exp = 永久有效**（伪造不了，但单 token 长期可用）
- `/vite/assets/app-*.js` 有 **sourcemap** → 55 个源文件全还原（43 种支付方式组件）
- 订单数据走 ActionCable `wss://.../cable` 的 `OrderChannel`，订阅 `{channel, order_id, token}`；认证边界严密（只对自身订单有效）
- **`get_order` 返回的 `return_url` 是挖新域名的金矿** —— 实测由此顺藤摸出 `datong.aspay.one` 及整批 18 子域

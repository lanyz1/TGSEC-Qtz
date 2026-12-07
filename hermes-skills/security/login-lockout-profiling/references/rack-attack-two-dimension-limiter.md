# Rack::Attack 双计数器实测：IP 维度 + 主体（email）维度（Chatwoot 4.17.1）

## 为什么单独记这篇

绝大多数锁定/限速卡都默认「限流键 = 出口 IP」，于是把换代理当万能解。Rails `Rack::Attack` 这类栈常同时挂 **两个独立计数器**：一个在源 IP 上，一个在**被攻击的主体**（email / phone / username）上。**换出口只能解第一个。**

## 实测数值

目标：Chatwoot 4.17.1 平台级后台 `/super_admin/sign_in`（Devise 登录）。读上游 `config/initializers/rack_attack.rb` 取权威值，再用实测验证：

| 规则名 | 阈值 | 维度 |
|---|---|---|
| `super_admin_login/ip` | **5 次 / 5 分钟** | 源 IP |
| `super_admin_login/email` | **5 次 / 15 分钟** | 提交的 email |
| `req/ip` | 3000 次 / 60 秒 | 源 IP（全局兜底） |

## 判据一：429 的 body 直接告诉你拦在哪一层

- `Rack::Attack` 默认 429 body 是纯文本 **`Retry later`**（无 JSON、无品牌页）
- 看到这句 = **请求已经进了 Rails**，是被应用层限的。CDN/WAF 的 cache-bypass、header 游戏、路径变体全部无效
- 反例：边缘拦截往往是厂商自己的 HTML 页 / `cf-mitigated` 头 / 大段混淆 JS。**先用一发请求看 body 形态，再决定要不要折腾绕过**

## 判据二：区分两个维度

1. 固定 email，换一个出口重放 → 仍然 429 ⇒ 不是（只是）IP 维度
2. 固定出口，只换 email → 能继续打 ⇒ 主体维度独占瓶颈

对 Chatwoot 实测：代理 IP 也照样 429；而换成不同的 email 后同一分钟内可以继续提交 —— 两个计数器确实独立。

## 预算后果（算清楚再开打）

- 主体维度 5/15min ⇒ **每个邮箱每小时只有 20 次猜测**
- 加代理 = **零收益**，因为瓶颈不在 IP
- 加大字典 = 更慢地撞同一个墙
- 可行解只有两个：① 每窗口挑 **≤5 个最高价值口令**（运营方姓名/品牌/域名/生日组合）；② 找 **更多真实主体** 分摊（更多邮箱/手机）。后者只拓宽覆盖，**不加速单个主体**（同主卡 Step 5 的定律）

## 与「账号枚举」的关系

Devise `paranoid = true` 时：

- `sign_in` 对「邮箱不存在」与「密码错误」返回**完全一致**（都 302 回登录页、flash 相同）
- `/auth/password`（忘记密码）同样不区分 → **两条枚举路一起封死**
- 此时限流器是唯一的信号源，而它是盲的：**你无法从计数行为反推账号是否存在**

结论：确认 paranoid 后立刻停止枚举尝试，转去**带外找真实主体**（运营方老域名 WHOIS 邮箱、历史泄露邮箱、同族面板的管理员名）。

## 附带收获：这类后台的注册面往往双封

同一个实例上：

- `POST /auth`（devise_token_auth）缺参时回 **422** 并吐完整 User schema（`otp_secret` / `otp_backup_codes` / `pubsub_token` / `otp_required_for_login`）—— 看起来像信息泄露金矿
- 但 `name` 被 devise_token_auth 的**参数白名单**过滤，顶层/嵌套/form-encoded 三种写法全试仍停在 `Name can't be blank` ⇒ **422 ≠ 可注册**
- 真注册端点 `POST /api/v1/accounts.json` 在 `ENABLE_ACCOUNT_SIGNUP=false` 时直接 404

所以「429 打不动 → 去注册个号」这条退路，在同一套系统上经常也是关的。预算表里不要把它算成备选项。

## 通用化清单（任何「登录打不动」的现场）

1. 读上游限流配置（有这个条件就读，比黑盒测准十倍）
2. 一发看 429 body 形态 → 判应用层 vs 边缘层
3. 换出口重放 → 判是否只有 IP 维度
4. 换主体重放 → 确认主体维度独立
5. 把「每窗口 N 次」代进 `attempts/day = per_window × windows/day × n_subjects`，算出真实工期
6. 工期不可接受且无乘数 → 明说，把力气挪到结构面（别拿「多几个代理」假装在推进）

---
name: api-contract-mining
description: Use when probing an unknown API; mine the bundle first.
---

# API 合约挖掘（前端单包 → 精确请求构造）

## 何时用
- SPA / TG Mini App / 混合 App(webview) 的接口契约未知，只能靠猜路径与字段名
- 出现批量 `404 page not found` / `invalid xxx request` / `参数无效` —— **典型症状是猜错了，不是「没有这个功能」**
- 需要判断某功能的**闸门顺序**（必填 → 金额 → 币种 → PIN → TOTP/2FA → 余额 → 归属 → 人工审核）
- 需要客户端侧的攻击面地图：权限枚举、二次确认(step-up)白名单、危险渲染点

## 铁律
1. **先取证再判定。** 任何「路径不存在 / 字段不对 / 接口无校验 / 这里没有功能」的否定结论，必须先拿到 bundle 里的调用点再下。
2. **一次猜错 = 一个假结论。** 真实教训：连续三条结论作废，起因只是端点复数形式（`/transfers` vs `/transfer`，前者 404 打空）与字段名（`to` vs `recipient`）猜错。
3. **404 ≠ 路由不存在。** gin/echo/chi 等方法不匹配默认也回 404；换 POST/PUT/DELETE 再试，或用 bundle 确认 method。
4. **上游契约优先级：bundle 源码 > 历史流量 > 猜测。** 拿不到 bundle 才退到猜测，并标注为「未取证」。
5. **完美复现 ≠ 能登录。** 协议全对（握手 200 + cookie + 加密正确）但登录仍被业务层拒（如 `4011 会话已失效`）、而真实浏览器 UI 能登进去 ⇒ 源站会话绑定的是**它自己看到的东西**（客户端 IP / 挑战期登记），脚本无法满足。此时**停止重造会话，改用真浏览器当「会话工厂」**（UI 登录取 session/token 再给脚本用），并钉死出口让浏览器与脚本同 IP —— 见 `references/spa-crypto-session-protocol-recipe.md` §4–5。


## 全文导航（已拆分）

主卡保留前 2 节；其余 5 节在 `references/full.md`：

- 步骤
- 探针纪律（避免自伤、避免假结论、避免伤第三方）
- 工程纪律（长批次探针）
- 支持文件
- 报告落点

加载：`skill_view(name='api-contract-mining', file_path='references/full.md')`

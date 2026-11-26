# 公开密钥正则语料的盲区审计

## 对象

流传最广的那条「Generic keys」正则（gist `h4x0r-dz/be69c753...`，481 star / 129 fork）被 Burp Bounty 的 `ghsec/BurpBountyProfile` 原样内嵌成 `Generic-keys.bb`（`IssueSeverity=High`、`IssueConfidence=Tentative`），RExpository 等正则库里也有衍生版。**大家不是读懂它，是从别人的 payload 目录里 `cp` 过来的。**

## 结构

四段：

1. 键名词表（约 170 个）
2. 后缀 `[a-z0-9_ .,\-]{0,25}`
3. 分隔符 `(=|>|:=|\|\|:|<=|=>|:)`
4. `.{0,5}` + 引号 + 值 `[0-9a-zA-Z\-_=]{8,64}` + 引号

## 实测盲区

同一批样本（JS bundle + config.json + .env，含 AWS / Stripe / GitHub / Telegram / Sentry / Google Maps）：**原版中 1 条，重写版中 11 条。**

1. **JSON 带引号键全漏**：`{"api_key":"..."}` —— 键名与冒号之间隔着 `"`，第 2 段字符类不允许 `"`。
2. **无引号 env 全漏**：`DB_PASSWORD=xxx` —— 值必须被引号夹住。
3. **驼峰命名全漏**：`stripeSecret`、`googleMapsKey`、`accessToken` —— 词表只有下划线写法。
4. **值字符集过窄**：`Qwerty!@#12345` 被 `!@#` 截断。
5. **泛键名制造误报**：`config` / `credentials` / `dotfiles` / `app_id` 都在词表内。

## 怎么用才对

当**键名词表**用（喂给自写扫描器做候选名），别当检测器。

公开语料里另一条路子是对的：用词根代替枚举 —— `((key|api|token|secret|password)[a-z0-9_ .,\-]{0,25})(=|>|:=|...).{0,5}['"]([0-9a-zA-Z\-_=]{8,64})['"]`。词根 + 值形态 + 熵，才是可迁移的部分。

## 标定数据

- 干净语料：jQuery 3.7.1 + Bootstrap 5.3.3 + Vue 2.7.16（min，约 250KB）→ **0 命中**
- 恶意样本：**重写版 11/11，原版 1/11**

新目标开扫前跑一遍干净语料，命中不为 0 就先修过滤器。

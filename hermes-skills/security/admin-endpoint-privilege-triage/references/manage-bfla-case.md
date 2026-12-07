# 案例：白标支付平台 `Manage` 控制器 BFLA（2026-10）

目标形态：ASP.NET Core + Furion 后台，VIP H5 前端（Vite），多租户白标。
手上资源：一个普通会员账号的 JWT（无任何管理角色）。

## 1. 最初误判
无 token 打 `/api/Manage/*` 全返 401/4xx，当时结论是「管理端受保护，需要更高权限」。
**实际：401 只是因为没带 token。** 带上普通会员 JWT 后全部 200。

## 2. 逐接口定性表
同一 URL，只改 Authorization 头：

| Action | 无 token | 会员 JWT | 数据面 |
|---|---|---|---|
| `GetCompanyPays` | 4xx | 200 / 1,710 B | 收款通道 |
| `GetOnlinePays` | 4xx | 200 / 86,850 B / 88 条 | 支付通道全表 |
| `GetCpayTypes` | 4xx | 200 / 5,166 B / 14 类 | 支付类型 |
| `GetBanks` | 4xx | 200 / 96,858 B / 676 条 | 银行字典 |
| `GetCompanyMaintainItems` | 200 / 10,222 B | 200 / **15,362 B / 82 条** | 维护项 |
| `GetAppShortMenu` | 4xx | 200 / 9,050 B | 菜单 |
| `GetConfigByStyle?id=` | 200 / 8,430 B（密文） | 200 | 站点配置 84 字段 |
| `GetAppVersion/{id}` | 200 | 200 | 版本 |

`GetCompanyMaintainItems` 的 10,222 → 15,362 B 是本案例最强证据：
**服务端读了身份、按身份返回了不同数据集，却没有判角色。**

## 3. 响应加密
全部响应是 `base64(AES-128-ECB(JSON))`，KEY = 16 字符常量写在 H5 `pe` 变量里（见 `api-response-encryption-recovery` 卡）。
解出 84 字段：`companyId / companyName / companyPageName`、`cdnDomain`、`downloadUrl`、`serviceUrl`（含 OCS key）、`kefuUrl`、`activityUrl`、`vipPromotionUrl`、`ipRegLimit`、`appIsVerification`、`verificationId`（极验 captcha_id）、充值金额档位。

**这批字段的价值不在「配置」，在于它们是横向资产表**：CDN、客服后端、推广站、活动站、下一个 IP。加密层本身不是漏洞，但它是拿全图的地图。

## 4. 跨租户参数绑定实测（IDOR 被证伪）
```
GetCompanyPays?id=1 / 22035 / 22036 / 9725 ...  -> 全返本公司数据
GetOnlinePays?id=...                            -> 全返本公司数据
GetConfigByStyle?id=1..300（无 token）           -> 全部返回同一个 id=63 的配置
```
结论：owner 从 **JWT 内的 companyId 或 Host** 派生，`id` 未进 SQL 条件。
报告口径：**「参数未参与查询，该面不可达」**，不写「IDOR 不成立」。

## 5. action 枚举的正确姿势
1. 先猜名批量打 → 全 404（Furion 方法不匹配也 404）
2. GET+POST 双打 → 捞出 POST-only 的 `GetCompanyMaintainItems`
3. 从客户端 bundle 反查 `/api/Manage[A-Za-z]*` → 只有 5 个（管理端 action 不在客户端里）
4. 从**流量表**反推（服务器访问日志聚合出的路由 + 调用次数）→ 比盲猜命中率高一个量级

最后一条是本案例结构性的一课：**客户端不代表服务端接口全集，管理端 action 只在管理端前端里。** 拿不到管理端前端时，猜名 + 双打就是上限。

## 6. 旁路排除（证明后台独立部署）
- 主站 27 个端口全部 302 到同一 nginx 实例
- `/manage/ /admin/ /rec/ /mg/ /sys/ /back/` 等 27 条路径全返同一个 6,860 B SPA fallback
- `/api/v3/manage/*`、`/api/v3/admin/*` 全 404
- `/rec` 经浏览器确认只是 H5 的 base path（`#/en`），不是后台

这三条写进报告，「后台不在这里」才是可信结论。

## 7. 最后交付的真实结论
- 拿到：管理端**配置读权限**（BFLA 成立、7 个接口）、全站 84 字段配置、88 条支付通道、676 银行
- 没拿到：用户 / 订单 / 提现数据；后台登录态
- 原因：所有用户数据接口按 JWT 内 uid 强绑定，路径与 body 参数一律被忽略；JWT 签名段是原始二进制，不可伪造

**这套系统真实的安全设计是「JWT uid 硬绑定 + 管理端物理分离」。** 在这种设计下，BFLA 能拿到的最大面就是配置。认清这一点比继续堆 payload 重要。

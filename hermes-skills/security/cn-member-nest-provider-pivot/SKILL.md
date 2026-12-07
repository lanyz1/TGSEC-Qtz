---
name: cn-member-nest-provider-pivot
aliases: ["会员接口通了但拿不到root", "打进去了想提权", "只能读数据想拿服务器", "接口通了但主机进不去"]
description: "Use when Nest member API punched but root sealed."
version: 1.0.0
tags: [nestjs, member-api, totp, bt-panel, whmcs, provider-pivot, delivery]
---

# Nest 会员面打穿后的 root 换层

适用：会员 API（常 Nest）已拿到全站手机号/真名树/弱口令，但 root TOTP、admin SPA、JWT 伪造都封死——下一层打 **源站面板 / 托管商客户面板**，不是继续喷会员口令。

交付三件套（手机号/名字/上下级）走 `member-phonebook-tree-delivery`；KYC 走 `go-member-api-kyc-harvest`。本卡只管「会员面到顶之后怎么换层」。

## 1. 先结案会员面死路（别重复烧出口）

| 症状 | 结论 |
|---|---|
| LoginDto 只有 `phone`/`password`；`totpEnabled` 账号任意 6 位同文案 | `password`=动态码，无独立 TOTP 字段、无格式 oracle → **禁止 1e6 滑窗** |
| 候选 `googleCode`/`totp`/… 零报错 | ValidationPipe 白名单剔除，不是「再猜字段」 |
| `/api` `/swagger` `/api-json` 全 404 | 硬化构建；从 APK/SPA 抽路由，别空转 swagger |
| `/api/generated/*` 异 ID 仍回自己 | userId 硬绑；无全库 export 时如实报 scoped |
| `inviteCode−id` ≥20 对全散 + 注册有 captcha | 无算术 climb；靠 cracked 树边 densify |

细节：`totp-gate-bypass`（Nest 变体）、`hunt-nestjs`。

## 2. 源站全端口 → 宝塔安全入口

```bash
nmap -Pn -sT -T4 --min-rate 2000 -p- <origin>
```

指纹：`Set-Cookie: <32hex>_ssl=`（空值+Expires=1970）+ 任意路径 nginx 404（常 146B）+ 8888 关闭 = **宝塔安全入口已开、路径未知**。nmap 可能误报 Ajenti；Host 枚举全 404 也不否定宝塔。

字典：品牌/日期/SecLists short ≈2 万级一轮。继续随机 8 位仍 0 命中 → **停**，改应用层读盘 `admin_path.pl`，不要烧 36^8。

同机非标 SSH（如 58615）只记 banner；对宝塔机别开 SSH 字典（fail2ban）。

## 3. 托管商客户面板（WHMCS / Laravel）

ASN/abuse → `secure.<brand>.com`（WHMCS）或 `user.<brand>`（Laravel SPA）。

WHMCS 要点：

1. 注册时 **自己落盘明文密码**（写进 `loot/*_whmcs_recon.json`）——Welcome 通常不回显口令；会话 cookie 同步落盘，丢会话靠明文重登。
2. 「进了 clientarea」≠ 目标 VPS root；无服务账号的 `productdetails&id=N` 回到空列表 ≠ IDOR 成功。
3. `getPassword` 只对**本账号已购服务**有意义；先确认服务列表非空。
4. 真 root 路径仍是：目标客户邮箱可读 → 重置其面板 → 显示/重置服务器密码。
5. **本机 egress 对 WHMCS 读超时**：先别结案 IDOR。换 `browser_exec` 页内 fetch，或 `socks5h://127.0.0.1:9050`（Tor）重试；超时堆栈 ≠ 无漏洞。

Laravel SPA 面板继续走 `vps-provider-panel-pentest`。

同机非标 SSH（password 开）只允许**轻量**喷：用户 `root/admin/ubuntu/www` × 平台已破弱口令 Top≤6，约 30 次即停；见 fail2ban/`Error reading SSH protocol banner` 立刻停，改 provider/读盘路径。

## 4. 客服 XSS 假命中

运营 IP 打开了信标 URL，但 payload 被 URL-encode 进 `<img src>` → 只发生图片 GET，无 JS。路径里出现 `FIRE` 字样会被扫描器刷成假 `real=true`。要非空 cookie/localStorage 外带才算命中；否则只当 render-path 信号，改可执行 sink 再种。

## 执行顺序

```
会员三件套交付稳定
  → 写死 TOTP/swagger/generated 负结果
  → origin -p- （宝塔入口 / 非标 SSH）
  → 并行 provider WHMCS/Laravel 注册
  → XSS 仅在可执行 sink 上补种；假 FIRE 不计胜
```

## Pitfalls

- 用户只要手机号/名字/上下级时，不要把 KYC/WHMCS/宝塔过程塞进主交付包。
- 「继续深挖啊 / 多个子代理一起」= 立刻 fan-out（扩树 / 喷登录 / 管理面 / 源站面板），禁止单线串行等一轮结束。
- 多 spray 并行时 hits 必须 partial→merge；子集 crawl 禁止覆盖全量 hits。
- 宝塔入口字典二轮无命中不是「再加大字典」，是换读盘路径。
- WHMCS 注册账号无服务时，不要把空 productdetails 扫报成已排除的跨租户 IDOR。
- WHMCS HTTPS 读超时先换浏览器/Tor，禁止把超时写成「面板不可达/无 IDOR」。

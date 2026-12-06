---
name: attack-surface-mapping
aliases: ["就看到一个登录页", "登录框后面还有啥", "先把攻击面画清楚", "只给个登录口怎么下手"]
description: "Use when 只见登录页/要画攻击面：先业务面后探测。"
---

# 攻击面测绘（业务平面视角）

来源 yaklang/hack-skills。与 `attack-surface-recon`（工具流：amass/subfinder/httpx/nuclei）互补：那张管资产枚举，本张管**从一个 URL 里把应用自己暴露的面全部抽干**。

**成功标准**：portrait + 主机/API 清单 + 密钥表 + 响应分类 + 对象图。**不是请求数量。**

## 快速路径
```
Portrait（3-5 句）
  → 找业务面（登录页只是壳）
  → 从应用内生清单（JS / 流量 / 文档），抽路径也抽密钥
  → 探测前先分类响应
  → 从响应里长对象图
  → 同皮肤 / 同闸门折叠
  → surface-done → 交接
```
**禁止**把目录爆破、全模板扫描、密码喷洒插进这个循环。

## 1. Portrait（任何请求喷洒之前必做）
3-5 句话：谁用（消费者/商户/运营）· 核心对象（订单/工单/优惠券/文档/租户）· 哪些字段装钱/权限/状态 · 未认证调用者已经能碰什么。
写不出来 → 先抓一个真实页面的流量，别对着空白肖像扫。
小程序、原生 App、GraphQL、WebSocket、批量导出、带工具的 agent、模板预览、文件转换、命令 RPC **都是这个站的面**，不是旁注。

## 2. 找业务面（登录页是壳）
不登录就找：
- 参数：`service=` / `redirect_uri=` / `callback=` / `returnUrl=` / `jumpUrl=` / `next=`
- 客户端：`env.js` / `baseURL` / `apiHost` / `/prod-api` / `VUE_APP_*` / `REACT_APP_*`
- 传输：302 `Location`、`X-Frame-Options: ALLOW-FROM`
- 命名：同产品的 `api` / `admin` / `gateway` / product host

别人的 SSO/CAS/OAuth 页不要去审计身份产品，顺着回**本产品**的业务面。判定：登录页的归属不是这家业务。

死活判定：401/403/登录墙/管理挑战 = 活；超时/停放页/无业务响应/空静态壳无脚本 = 死。

## 3. 从应用内生清单
有前端：打开业务页 → 收脚本（含 async chunk 和 sourcemap）→ 抽 API **和密钥** → 抓流量补漏。
每行写值或写 `none`：

| 抽取项 | 为什么是面 |
|---|---|
| `/api/` 路径、RPC cmd 编号、GraphQL operation | 端点表 |
| 签名 salt、硬编码 key、不需要 cookie 的 `sign` | 无会话重放 |
| 密文 id + 前端公钥（`modulus` / JSEncrypt） | 邻居 id 可加密 |
| 路由里的隐藏/管理路由、未发布 chunk | UI 不展示的 API |
| 硬编码演示账号、测试租户、体验入口 | 是钥匙，不是登录框字典 |
| 命令/模板/表达式/文件转换/带 exec 的 RPC/agent 工具 | 执行面；没有参数就不要凭空造 |

无前端/JS 被挡：Swagger、OpenAPI、抓包、HTML 内联、已知网关前缀。**前端在但清单空 → 不准去目录爆破。**

## 4. 探测前先给响应分类
| 响应 | 类别 | 动作 |
|---|---|---|
| 一句「请登录」/`NotLogin`，无 list/total/roster/detail | 登录闸 | 不标注入面 |
| 有 list/total/业务字段，即使 `total=0` | 差分 | 留在测试表 |
| 报错/500/超时/长度或时间偏离基线 | 差分 | 留；不稳定差只比一两次就停 |
| 缺一个参数就吐 roster 或 detail | 未认证例外 | **最高优先未授权面** |

空列表 = 「结构返回了，数是 0」，不是登录闸。

## 5. 对象图就是面
任何字段名里的标识符（`id` / `userId` / `tenantId` / `fileKey` / `openid` / 密文 PK）都是面。走一遍：
```
list → detail → attachment / export / preview / approval
```
父级授权了，子级往往没有。列表过了，下一个面是附件，不是新主机。
响应里新出现的任何东西（id、下载 URL、token、内网 host、角色字段）**立刻进本站队列**。

## 6. 同皮肤 / 同闸门折叠
指纹相同（标题、骨架、构建 hash、API 前缀、登录链）→ 取 2-3 个代表，兄弟站只瞥一眼：新路径/新端口/新应用/另一个 `jump`/`service=`/`moduleId` 业务面。没有新面就不开全矩阵。

同闸门四条全中才停：① 业务路径已抽 ② 未认证例外已探 ③ 剩余业务端点返同一登录码族 ④ 无未认证他主体数据且无缺参转储。

**同主机不是同皮肤**，同主机多出来的路径永远要扩。

## 7. surface-done（然后交接）
六条全中才算完：portrait 有 · 端点清单有（完整或降级）· 密钥表有值或 `none` · 响应已分类 · 对象图已记 · 同皮肤同闸门已瞥过。

| 画出来的面 | 下一张卡 |
|---|---|
| 未认证他主体数据、对象 id | `api-authz-idor-testing` |
| 发会话/重置/换绑/ticket-swap | `authbypass-authentication-flaws` |
| 差分过滤、URL 抓取参数、模板 | `injection-checking` |
| 上传/预览/转换 | `upload-insecure-files` |
| 钱/券/库存/审批 | `business-logic-vuln` |
| REST/GraphQL/网关文档 | `api-sec` |

## 反模式
开局目录爆破 / 磨验证码 / 见登录页就换资产 / 只抽了路径没抽 salt 和密文 id / 把 401-403 当死 / 往同一登录码族灌全矩阵 / 首页返 200 就宣布测绘完成。

## 附件
- `references/yaklang-original.md` — 原文全文 10.4KB
- `references/surface_patterns.md` — SURFACE_PATTERNS.md 5.8KB（面到底藏在哪的现场模式）

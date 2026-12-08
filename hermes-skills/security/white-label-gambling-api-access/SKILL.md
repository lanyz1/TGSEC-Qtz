---
name: white-label-gambling-api-access
aliases: ["下注接口怎么挖出来", "站被墙了接口还能打吗", "地区限制怎么绕过去", "藏起来的接口在哪"]
description: Use when a CN gambling site geo-blocks or hides its API. 口语：它那些下注接口还能怎么挖出来
version: 1.0.0
tags: [pentest, gambling, geo-block, api, crypto, white-label]
---

# 白标博彩/资金盘：绕地域 + API 契约还原 + 家族测绘

## 脚本清单

本卡的可执行件在 `scripts/`，直接调，不用自己拼：

- `scripts/h5_envelope.py`（3588B）— python3 h5_envelope.py unwrap '<base64>' python3 h5_envelope.py pwd 'MyPass123' --key j7NjOxTTWFzoEu0I python3
  `python3 scripts/h5_envelope.py` ｜ 参数 --key --prefix --api --out

占位符 `<host>` / `<token>` 按现场替换；带 `-h` 的先跑一遍看全参。

## 触发
- 目标站返回 **567**、空白拦截页、或只有静态 SPA（中国区博彩/资金盘 H5）
- 需求是「注册个号 / 拿数据库 / 找管理端」
- 同族域名一大堆（`*.sscavu.cn` / `*.kuikky.cn` / `*api.ywhbet.cn` 这类）

## 0. 先判层：567 = 地域拦截，不是 404
| 现象 | 结论 |
|---|---|
| HTTP **567** + ~7.3KB + `<title></title>` + 插画 CSS + `server: TencentEdgeOne` | EdgeOne 地域/风控拦截 |
| 换 UA / Referer / Accept-Language 仍 567 | 是 IP 地域，不是指纹 |
| 静态资源 `/static/js/*.js` 也 567 | 整站拦，不是只拦首页 |
| 中国住宅代理 200、本机 567 | 确认地域封锁 |

→ 别在这条线上刷 payload，直接步骤 1。

## 1. 找能直连的兄弟 API 主机（核心一招）
一个主体挂多域名多边缘，**总有海外边缘不吃地域封锁**：
1. CT：`https://api.certspotter.com/v1/issuances?domain=<域>&include_subdomains=true&expand=dns_names`
2. `https://api.hackertarget.com/hostsearch/?q=<域>`（常直接给出 api/h5/web 兄弟域）
3. 子域猜：`api hcapi hcapial hch5 hcweb hcapiqn hcwebtx admin agent`（`hc` 常是主体代号）
4. 逐个测：`/health` 返回 `ok`（同后端）+ `/v1/captcha` 200（可打）
5. 看落地 IP：`47.246.x`/`43.169.x` = 阿里云/腾讯云边缘；主站在 EdgeOne 的，API 常在 **`hcapial.*` / `hcapitx.*`** 这种 al/tx 后缀主机

实测：主站全站 567，`hcapial.<域>` 直连 200，同一后端同一库。

## 2. 扒前端拿 API 契约（静态站常能直连）
- 找能直连的前端（如 `hch5.<域>`，Qiniu/白山 CDN），下 `index.html`
- 抓**全部** `/static/js/chunk-*.js`（几十到上百个，几 MB）落盘后统一 grep
- `grep -ohE '"/v1/[a-zA-Z0-9_/{}-]+"' js/*.js | sort -u` → 端点全表
- 路由→chunk 映射在 `app.*.js`：`path:"/register",name:"Register",component:...n.e("chunk-xxxx")`，按前缀找文件名再读表单字段与 submit 构造

## 3. 客户端信封与加密（这类盘几乎必有）
- **响应信封**：`data` = `base64(随机ASCII前缀 + base64(JSON))`
  → 解一次得到含随机前缀的 base64 串，**对 0..40 偏移逐个再解**，命中 `{"` 即得 JSON（`scripts/h5_envelope.py:unwrap`）
- **密码**：bundle 里搜 `encrypt:` / `encryptBrowserPassword` / `lib.WordArray`
  典型：AES-CBC + 硬编码 16 字节 key，格式 `#PWD_BROWSER:<毫秒>:<b64(iv||密文)>`；**发明文会被判密码错**
- **图形码**：`GET /v1/captcha` 同款信封，内含 `{uuid, base64:"data:image/png;base64,..."}`；ddddocr 识别（4 位数字/字母）
- **字段名靠错误驱动**：`REGISTER_ACCOUNT_EMPTY` 说明不叫 account/phone/mobile → 试 `username`；列表过滤参数用 total 变化判别（`cate` 无效、`newsCateId` 才生效）

## 4. 注册 → 证明「号在库里」
- 注册全字段常见：`username password confirmPassword payPassword inviteCode uuid code callingCode`
- 成功后解 JWT（RS256，`iss`=手机号，`userId`/`uType`），再 `GET /v1/user` 读回 `accountId/parentId/createdAt/level`
- **「注册成功」≠「在库」**：必须 API 读回档案，这才是可交付证据

## 5. 多品牌共库判定（打穿一个 = 全量）
- `GET /v1/qrcode` 常泄露 `regUrl` → 另一个品牌域名
- 用 A 品牌 token 打 B 品牌 API：**200 且 accountId 相同 ⇒ 共库共签名**
- `/v1/serviceurl` 的客服租户 slug 相同 ⇒ 同一主体
- 反例：同 SaaS 商的其他租户（`<brand>api.ywhbet.cn`）token 不通用、登录契约是老版本 → **不同运营方，别横向浪费时间**

## 6. 穷尽判定：Go 后端硬化画像（何时该换面）
| 面 | 典型结果 |
|---|---|
| ID 参数 | `strconv.ParseInt` → 引号 400 CODEC，无 SQLi |
| 列表接口 | 全按 token 隔离，`userId` 参数被忽略，无 IDOR |
| 管理路由 | `/v1/admin*` `/manage*` 全 404（管理端在独立域名，CT 里没有） |
| 源站 | EdgeOne/ESA 双 CDN，CDN 段扫 3306 无结果 |
| 排序 | `sort/orderBy/order` 全被忽略，无 ORDER BY 注入 |

→ 到这一步就停止磕 API，转步骤 7。

## 7. 运营侧入口（这类盘唯一稳的突破口）
- `/v1/serviceurl` → 客服系统（第三方 SaaS，如 MICHAT/`xianshangkefu`），URL 带 tenant slug
- 用 playwright `connect_over_cdp` 直接开 widget（见 references 里的启动法）
- 中国凌晨客服离线，会显示「客服忙坏了正在休息」，页面有留言表单（Name/Telephone/Message）
- 话术：想做代理/想投钱，要「代理后台地址和开号流程」——代理后台=运营侧，会员/团队管理≈半个库
- 留言后挂 cron（no_agent，静默模式）每 20 分钟盯回复，**别阻塞主线**
- 社工需用户点头（跨目标授权），技术面穷尽后再上

## 陷阱
- **路径爆破会把本机 IP 打进阿里云 ESA 黑名单**：~700 条路径后全 403（`/health` 仍 200），约 1 小时解封。爆破走代理，主 IP 只做正常 API 调用
- 567 是拦截页不是站点挂了；`{"message":"not found"}` 是 Go 默认 404，别当 WAF
- dmdaili 住宅代理几分钟就死：每批先实测再跑；GET 通 ≠ POST 通
- 客户端加密 key 就在 bundle 里，先找 key 再想爆破
- 同一套盘不同版本（老租户）字段名和信封都可能不同，别把 A 站结论直接套 B 站
- 用户说「继续 / 继续深挖」= **每轮开一个新面并给实数**；不要停下来等被动通道，也不要以提问结尾

## 工具
- `scripts/h5_envelope.py` — 解信封 / 生成 `#PWD_BROWSER` 密码 / 取图形码+OCR
- `references/cn-h5-api-envelope.md` — 一次实战的完整字段、状态码、编码细节与未完成项

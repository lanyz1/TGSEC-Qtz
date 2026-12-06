---
name: hotel-pms-unauth-surface
aliases: ["酒店PMS网关没鉴权", "酒店房费系统裸奔", "PSB报送接口能进吗", "旅业系统验签能绕吗"]
description: 打国内酒店 PMS/CRS 云平台：网关零鉴权、PSB 报送面、验签软门。
version: 1.0.0
author: TGSEC
license: MIT
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [hotel, pms, crs, unauth, psb, foxhis, beyondh, wfpms, jintiane, zhuzhe, qtels, greencloud, multi-tenant, oem-list, 短码, 备份环境, bak, 鉴权边界矩阵, 844, groupCode]
    related_skills: [signature-gate-bypass, api-authz-idor-testing, web-api-auth-surface-audit, spa-js-api-mapping]
---

# 酒店 PMS / CRS 云平台未授权面

国内酒店 SaaS 的共同结构：**浏览器后台 → 业务网关 → 微服务**，网关负责路由不负责鉴权。
86 篇实测报告（2026-10 ~ 11，西软/鹿马/别样红/麦田/金天鹅/住哲/钛合云/绿云/盟广九家族）收敛出的
不是"九套打法"，而是**同一组判据 + 同一组端点形态**。按判据表走，家族只影响端点前缀。

## 0. 为什么这个行业特别肥

1. **网关是纯路由**：`namespace`/`method`/`version` 三元组直接映射到后端方法，鉴权写在客户端。
2. **PSB（公安住宿登记）是一条法定的第二数据面**：每个省一个适配器，配置里带对接凭据，
   数据是**真实姓名 + 证件号 + 房号 + 入离时间**。适配器普遍独立部署、独立鉴权（常常没有）。
3. **多租户靠域名白名单**，白名单失败会返回**可区分的错误页** → 租户枚举 oracle。
4. **前端密钥复用**：登录 AES key 常被直接复用为 PSB 适配器的 `encodeKey/encodeIv`。

## 1. 家族指纹表

| 家族 | 判据 | 网关入口 | 版本串 / 特征 |
|---|---|---|---|
| 西软云 XMS（Foxhis/中软好泰） | `Ver 4.6.0(Release:...)` 出现在页面 | `POST /WebXMS/specaction`、`/xmsopen-web/rest` | 契约命名空间 `webxms.*`、`xmsopen.{common,pos,reservation,rsp,xdmp,sysfunc}.*` |
| 别样红 Next PMS（beyondh） | 434 页含 `别样红PMS-您的域名不存在` | `/API/{Room,Order,CheckIn,Checkout,Bill,Log}/Query` | `Next PMS 5.2.4.2`、openresty + ASP.NET、Geetest `/tools/gt.js` |
| 麦田云（wfpms） | `{"State":201,"ErrMsg":"非法请求","Encrypted":false}` 信封 | `POST /api/Get*`（全大写 G） | `sso.wfpms.com`、`admin.booking.wfpms.com`、openresty + ASP.NET MVC |
| 金天鹅（jintiane） | 云 PMS 前端 + STOMP | 前端全量逆向取 destination | `groupCode` 横向扩量、生产 STOMP 消息总线 |
| 住哲（zhuzhe） | `Api Is Running...` | `api.b.<tenant>.wfpms.com` 白标托管 | 门店机器网关、`psb` 旅业接口、发票服务 |
| 钛合云 Qtels | APK 逆向出 `/manager/` | `/manager/*` 无登录拦截 | 四区域生产集群 |
| 绿云（ihotel.cn） | 开放平台文档站 | 文档里列出的开放接口 | 文档接口未授权 |
| 盟广 H-World / ChatKnowHub | Nacos 明文凭据 | MCP STDIO、`execute_sql` | XPMS 前台、自助机 |

## 2. 响应判据矩阵（本卡最值钱的部分）

一个 `POST` 出去，按返回文本直接定性质，不要猜：

| 响应 | 含义 | 下一步 |
|---|---|---|
| 200 + 业务字段 | **未授权可取** | 记字段清单，停手不扩量 |
| `401` / `当前登陆已过期，请重新登陆` | 有 `[Authorize]` | 换动作，别硬刚 |
| `500` / `An error has occurred.` | **缺 `[Authorize]`，鉴权前先执行业务**，空会话抛错 | 只需造出会话上下文即可越权 → 找会话/租户参数 |
| `404` **空正文**，且 `GET` 也 404（不是 405） | 应用层主动 404 = **软门** | 补 `Referer: https://<host>/<网关目录>/` 复测 |
| `404` / `该接口不存在` | 路由不存在 | 换命名空间 |
| `434` / `您的域名不存在` | 多租户域名门 | 枚举租户，见 §5 |
| `{"State":201,"ErrMsg":"系统出现小问题了，程序猿在加班处理中"}` | **验签被跳过，已进业务层**，只是缺会话 | 见 `signature-gate-bypass` |
| `签名错误` | 验签生效 | 回去逆签名 |
| `INVALID TOKEN` / `请重新登录` | **签名已过**，只剩 token | 签名层不用再碰 |
| `未知错误` | 签名没过 | 逆算法 |

**软门陷阱**：西软 `/WebXMS/specaction` 裸 POST 返回 404，正文为空、GET 也是 404。
很多人到这里就写"已修复"。实际只需 `Referer: https://<host>/WebXMS/`。`Origin`、`X-Requested-With`
单独补**都无效** —— 说明服务端只读 Referer。

```bash
curl -sS -k "https://<host>/WebXMS/specaction" \
  -H "Content-Type: application/json" \
  -H "Referer: https://<host>/WebXMS/" \
  --data '{"ver":"2.0.0","loc":"zh_CN","method":"xmsopen.sysfunc.xopgetteaminfobydate",
           "params":[{"hotelid":"<HOTELID>","date":"<YYYY-MM-DD>"}]}'
```

## 3. 端点形态三型

### 3.1 网关型（三元组路由）
西软 `specaction` 是原型：body 里 `ver` / `loc` / `method` / `params`，`method` 是点分的
`命名空间.类.方法`。**探测空间 = 从 JS/静态资源里抽 method 字符串**，不是猜 REST 路径。

可读类目（生产实证）：房态汇总（`avail`/`arrivalrooms`/`occ`/`teamnum`）、团队信息、宴会排期
（`min_num`/`degree`）、屏蔽清单 `blocklist`。

命中命名空间后的扩量顺序：`sysfunc`（系统函数，鉴权最松）→ `common`（配置/字典）→
`reservation`/`rsp` → `pos`/`xdmp`。

### 3.2 REST 型（`/api/Get*`、`/API/{Entity}/Query`）
麦田：`/api/Get*` 30+ 条，全大写 G，语义直白：`GetsysUserList`（系统用户）、
`GetsysUserRuleRefUserList`（用户-权限规则映射）、`GetsysChainList`（连锁）、
`GetsvStoreActivitiesList`（储值活动）、`GetCouponTypeList`、`GetFolioByRoomNo`（按房号取账单）、
`GetFingerPrint*`、`GetAppUrl`。

别样红：`/API/{Room,Order,CheckIn,Checkout,Bill,Log}/Query` 六个控制器动作**缺鉴权注解**，
差分依据 = 同命名空间 `Security/*` 返 401 而这六个返 500。

### 3.3 命名空间动作型（`xmsopen.*`）
西软已验证：`xopgetteaminfobydate`（读）、`xopimportlic`（**写**，授权导入，未授权可达）、
`xopgetoauthplatform`（配置泄露）、`xopgetfoxshortkey`（角色目录）。
`xop` 前缀 = 开放接口，命名规律稳定，**同前缀批量试**。

## 4. PSB 公安报送面（本行业独有）

**这条线比 PMS 主数据面更值钱**：PMS 里是会员和订单，PSB 里是**证件级住宿登记**。

已知端点：

| 端点 | 家族 | 说明 |
|---|---|---|
| `/gw/psbmgr/guest/reportCheckIn` | 鹿马 | 住宿登记上报 |
| `/gw/hotel/roominfo/syncPsb` | 鹿马 | 房态同步 PSB |
| `xmsopen.common.xopgetpsblist` | 西软 | PSB 报送列表 |
| `<host>/psb/*` 旅业接口 | 住哲 | 未鉴权，可查到 628 家门店的 PSB **开通状态** |

打法：
1. 从 bundle 里搜 `psb|PSB|公安|旅业|reportCheckIn|syncPsb|适配器`，拿到适配器名（`09_*_PSB适配器清单`）。
2. 每个省一个适配器实现，**适配器配置里有对接凭据**（appid/密钥/上传地址）。
3. 未授权的 actuator / 配置端点常把整份 PSB 配置吐出来（鹿马实证：生产 PSB 全路由经未授权 actuator 泄露）。
4. **密钥复用**：鹿马把登录用的 AES key/IV 原样复用成 PSB 的 `encodeKey/encodeIv` ——
   逆出登录密钥即等于拿到 PSB 加密通道。

判据：能读到 PSB 配置 = 高价值；能读到报送列表 = 证件级数据；只看到开通状态 = 面测绘。

## 5. 多租户枚举（两个方向）

### 5.1 域名门 oracle（别样红）
`https://<name>.beyondh.com/` 返回 **200 且体积 ≈ 7570B** ⇒ 租户域已登记（PMS 实例）；
**434 + 10167B** ⇒ 未登记。命中即得租户清单，含品牌连锁（7 天 / IU / 城市便捷）与城市站
（`bj sh sz hz wh cq xa wx fs zh cs hf jn ts ly by`）。

枚举词表：城市三字码 + 品牌名 + `admin api h5 cloud mobile test dev uat pre bak`。
`admin/api/h5/cloud/mobile` 这类**必须也试**——它们登记了就说明管理面挂在同域。

### 5.2 groupCode / OEM 横向（金天鹅）
拿到一个有效 `groupCode` 后六条扩量路径：集团→门店、门店→集团、OEM 租户→母租户、
直连库白标、共享 session、同底座互认。**同底座互认**是最常见的：金天鹅/住哲/云掌柜被实证同一底座，
一套凭据可跨品牌用。

### 5.3 品牌短码 oracle（金天鹅 `/group/oem-list`）

```
POST https://g.<domain>/r-jte/pms-biz/group/oem-list
{"domainName":"<品牌短码>"}
```

→ 200 + 该 OEM 租户的 groupCode / 品牌信息；短码错回另一档文案。
⇒ **不需要已知租户**的枚举 oracle：字典（品牌名 / 城市 / 拼音首字母）直接兑租户。
配套：菜单配置项（`C00001108` / `C0000617` / `1_44`）里写着真实子应用路由 ——
此时 404 多半是**路径猜错**，不是接口不存在，回去 read 菜单配置。

### 5.4 鉴权边界矩阵（金天鹅实证：同一个后端，域间不同）

| 业务域 | groupCode 校验 | 结果 |
|---|---|---|
| 会员域（会员列表等） | **不校验** | 任意集团的 ticket 可读**全平台**会员姓名 / 手机 / 证件号 |
| 订单域 新版 `list-by-column` | 校验签名 | 跨租户失败 |
| 订单域 旧版 `order/inhouse/list` | **不校验** | 跨租户落地住宿记录 |

⇒ 判租户隔离必须**逐业务域**打，一个域的结果不能代表整套。新版堵了就看旧版端点。

### 5.5 备份环境是常开的第二入口

`bak-*` / `bak.g.*` / `bak-login.*` 域名实测全部存活：前端可加载、`oem.js` 里**硬编码生产 groupCode**、
登录网关参数不全时 500（入口存在）。⇒ 主站加固后回头打备份域；备份域通常滞后一个版本（旧版端点全开）。

## 6. 硬编码密钥 / 客户端逆向

| 家族 | 硬编码材料 | 用途 |
|---|---|---|
| 鹿马 appstaff | AES-CBC/PKCS7，key/IV 在 `app.*.js` 请求拦截器 | 登录体加密 + PSB encodeKey/IV |
| 鹿马 manage | `md5("lumous" + 明文)` | 端口令 |
| 鹿马 签名 | `md5(ts + "lmrjhotel" + sortedJSON)` / `md5(ts + "PMSAPT1032" + ...)` | `lmsignature` 头 |
| 西软 | DES3 硬编码 | 客户端加密 |
| 麦田 | `sha1((params + "login_chainid=" + chain_id + "&login_brandid=" + brand_id + "&_=" + ts + "&token=" + token).toLowerCase())` | `sign` 参数 |

**`base.js` / `app.*.js` 免鉴权可下载**是常态（麦田 144KB `base.js`、鹿马 `app.5e77...js`）——
先下静态资源，再谈探测。

## 7. 两个结构性缺陷

### 7.1 伴生本地服务（DNS rebinding / CSRF）
麦田 `base.js` 明文：`var FingerPrintUrl = "http://127.0.0.1:4050/GetFingerPrint";`
后台页面在每台前台/收银机上向本机 4050 发请求。任何能打开后台页面的浏览器都会触发 →
本地服务面对任意 Web 内容暴露。测试：在受控页面 `fetch('http://127.0.0.1:4050/...')` 看是否有
`Access-Control-Allow-Origin`；或改 Host 头（`Host: attacker.tld`）看本地服务是否还应答（rebinding）。

### 7.2 未授权返回内网地址
`sso.wfpms.com/api/GetAppUrl` → `{"State":200,"Data":"http://127.0.0.1:8818"}`
同路径在 `admin.booking.wfpms.com` 返空串、`api.pms.wfpms.com` 返"非法请求" →
说明 sso 把该端点误加进白名单，且配置里把内网地址下发给了客户端。

## 8. 登录面的两种极端

- **弱**：鹿马无服务端验证码，账号级锁定 5 次/29 分；钛合云 manager 接口**无登录拦截**。
- **强**：麦田**先校验机器指纹再校验口令**（`机器指纹错误，系统未获取到授权指纹`）→ 有正确口令
  的异地设备也进不去。遇到这种别浪费时间爆破，转指纹参数（`GetFingerPrint` / `btn_fingerprintauth`）。

## 9. 坑

- **不要把 404 当修复**。先补 Referer / Host / 网关目录前缀复测。
- **500 不等于没洞**。500 = 进了业务码但缺会话上下文，是"鉴权缺失"的正面证据，不是失败。
- **别用字典猜 REST 路径**。网关型的探测空间来自 JS 里的 `method` 字符串和契约命名空间。
- **PSB 列表为空 ≠ 不存在**。鹿马实证：未授权访问成立，但实例只有 1 家酒店且列表为空 ——
  如实记"配置/凭据泄露"，不要写成"海量开房记录导出"。
- **`roles:0` 能绕 `notblank`**（西软 `xopgetfoxshortkey`）：数字 0 被当成"空"，校验被跳过。
  所有"必填"校验都值得用 `0` / `""` / `[]` / `false` 各试一次。
- 反序列化入口（`/fox-invoker/FoxLookupInvoker/`）白名单可能真的有效：西软实测白名单
  `{MarshalledInvocation, MarshalledValue, [B}` 拦住了 `ObjectName` 和 `InvocationKey`，
  外层过、内层 `ClassCastException`，两条约束互斥 → **判负要写清是哪一层拦的**。

## 10. 收线判据

一个家族可以收线，当且仅当：
1. 三类端点形态各命中或各判负（网关型 / REST 型 / 命名空间型）；
2. PSB 面单独判过（端点 / 配置 / 开通状态 三档）；
3. 多租户枚举跑过一次，有效租户数已记录；
4. 硬编码密钥清单已出（key/IV/盐/md5 前缀）；
5. 登录面只做错误预言机，不做爆破。

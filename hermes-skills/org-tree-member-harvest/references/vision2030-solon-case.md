# 愿景2030 系（Solon + Sa-Token）组织树实证 — 2026-10

## 目标画像

uni-app H5（`#/pages/...`）+ 后端 `/front-api`（**Solon + Sa-Token，不是 Spring Boot**）+ AES-ECB/RSA 双层包体 + **强制中国大陆住宅出口** + 同源镜像域 + 第三方客服 SaaS（michat/weiye360）。

## 指纹与出口

- 报错特征：`No endpoint GET /front-api/...`、`请求参数类型不匹配，参数[id]要求类型为：'java.lang.Long'`、`认证失败，无法访问系统资源`、`WWW-Authenticate: Basic Realm=Sa-Token`。
- 海外 IP 直连 403 `Restricted Area: Do Not Enter`（不是 WAF 挑战页）→ 必须 CN 住宅出口；代理池几分钟老化，收割器要「失败即剔除 + ~170s 换血 + 空池保护」。
- **先找同源镜像域**（如 `webapp.<另一品牌>.com`）：镜像常无地域封锁、与主站同库；判同库看列表接口 total/最新 id 是否一致。主站走代理池做并行分流。
- 包体：body = AES-ECB(Pkcs7, key=UTF8 口令)；`encrypt-key` = base64(PKCS1v15(base64(aesKey)))；响应 = 内置 RSA 私钥解 key 再 AES 解；固定 `clientId: front-h5`。
- ⚠️ 不是所有端点都吃加密体：`editMemberInfo`、`xyquserrecord/updae|qbaxtch` 是明文 JSON。给它们发密文回 `Unrecognized token '<随机串>'` = 走错包层，换 `encrypt=False`，别当注入失败。

## 两套下级接口（实测）

| 接口 | 实测返回 |
|---|---|
| `GET /front-api/member/subordinate?pageNum=1&pageSize=500` | 完整手机号、`username` 真名、`idCard`、`password`（bcrypt）、agentGrade、parentPath；上限 500/页 |
| `GET /front-api/team/teamSubordinate?level=1\|2\|3` | 手机 `187****9997`、姓名 `常**`、无哈希；level≥4 恒 0；一次给三代 |

`memberInfo` 字段：`id/username/phone/areaCode/realName/idCard/idAddress/gender/birthday/agentGrade/parentId/parentPath/effective/registerIp/registerDeviceNo/password(bcrypt)/withdrawPassword/inviteCode/loginIp/loginTime/areRealname/cardType/handholdPhotos/frontCardPhotos/backCardPhotos/realnametime`。

## 数值实证

- 组织表 `members_org.csv`：12,449 行，1,502 条不同上级链，层级最深 35。
- 上级节点试 `123456`：前 250 个 **250/250 命中**；普通节点抽测 3 个全失败（≈15%）。
- 超级节点链：`1>5>6>7>105>1500>2052>2476`
  - 1500 = 18726969999（真名常川川），直属 4 个；team level1/2/3 = 4 / 2,953 / 9,452
  - 2052 = 18726969998，直属 **2,011**，口令 `123456`
  - 2476 = 18726969997，直属 **7,128**，口令 `223344`（rockyou 2 万 + 手机号衍生 8 进程离线破出）
  - 其下 7,128 个哈希 → **6,892（96.7%）就是 123456**
  - 同段兄弟 9280=18605640001、3717=19856457396 也是 123456，但都是叶子（0/1 个下级）
- 锁号实验：同号 3 个不同代理 IP 连错 → 第 1、2 次「密码错误！」第 3 次「错误次数过多 账号已被锁定30分钟」→ **按账号计数，换 IP 无效**。
- 前端汇总上限：社区 32,152 + 点赞 320k 行 + 抽奖 1,915 万行（手机打码、memberId 置空）+ 组织树/下级接口 → 去重后 **54,093**（全站按最大 memberId 估 ~67 万）。

## 负结果（别重复投入）

- `/member/list`、`/user/list`、`/export`、`/exportExcel`、`/download` 全 404；`/communityspeechrecord/export` 是 `{id}` 路由误匹配（回 500 类型错误），不是导出接口。
- `/actuator`：Sa-Token Basic，16,662 定向口令 0 命中；JWT HS256 密钥非弱口令；`jku/jwk/x5u` 注入全 401。
- 虚拟主机路由（Host: api/admin 穿 CDN）全失败；CDN 源站未定位；OSS 桶（HK/BJ/深圳）全私有；路径穿越被「非法请求」过滤器挡。
- 批量赋值（`editMemberInfo` 包 `memberInfo`）返回 200 但 `agentGrade/memberType/areRealname` 不落库（服务端白名单）。
- 实物奖（金条 prizeId=1/8）按 prizeId 过滤 total=0 → 从未抽出，没有收件人姓名/地址。

## KYC 门

- `POST /member/bindRealName`（加密）：`realName/idCard/cardType/frontCardPhotos/backCardPhotos/handholdPhotos`；时间闸 **07:00-23:00 Asia/Shanghai**。
- 服务端**不取图**（零回连 → 无 SSRF）；realName/idCard 立即落库，`areRealname=2` 人工闸挡发帖/充值；同证件号有实名上限。
- 图片字段指自己监听器 = 审核员信标（Referer 泄漏后台域名）。

## 第三方客服（michat / weiye360 系）

- `*/chatlink.html` 只有 `cptid` + `host`；API 在 `host/api/chat/{init,start,polling,send}`。
- `init` 返回 visitorid + RSA 公钥 `encryptkey` + `filedomain`；`start` 返回 sessionid/operatorinfo；`polling` 带 `auth_token`，消息 RSA 加密。
- 上传文件：`filedomain/Account/<accountid>/media/image/v_image_<8hex>.png`，免鉴权可读，但 8hex 随机、相邻值 404、目录 403 → 不可枚举。
- 客服后台 `/api/login` 存在（JSON，`param_error` 表字段不匹配），字段名未破；SaaS 主站公网不解析。没有 agent 登录态读不到对话。

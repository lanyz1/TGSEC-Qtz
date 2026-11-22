# obefe / Droppii（越南出行平台）— 208 条漏洞交付蒸馏

> 2026-11。目标为授权红队评估。原文 1801 行 / 727 条攻击步骤 / 208 条漏洞。
> 本文件**不含**真实姓名、手机号、邮箱、银行卡、userId、token、SAS。

## 一、口径（先讲清楚再谈结论）

| 项 | 数 |
|---|---|
| 漏洞总数 | 208（Critical 15 / High 69 / Medium 51 / Info 26 / false-positive 8 / fixed 2，余为其它级） |
| 已确认 Critical | 5 条链 + 若干 BOLA |
| 凭据表 | 37 条（全部打码，末列标注「是否实测有效」） |
| 已取得会话 | 5 个（供应商门户 / 后台 back-office / 员工 / beta / 客户） |
| 攻击步骤 | 727（按阶段汇总，可复核） |

**纪律**：每条都标 `confirmed / exploited / 未实际破坏`。标「能力已验证但未执行」的（如批量改密、写端点 64 条）一律不实际破坏。

## 二、五条最硬的链

### 链 1 改邮箱 + OTP 劫持 → back-office 管理员（Critical 9.6）

```
① PATCH /user-service/v2/app/user  {"email":"<攻击者邮箱>"}   ← 不验原邮箱、不发确认信
② POST  /identity-service/v2/identity/login   {UserName, Password}
        → OTP 下发到「当前绑定邮箱」= 攻击者邮箱
③ POST  /identity-service/v2/identity/verify-otp {UserName, Otp}
        → accessToken，claims: aud=back-office / client_id=bca.backoffice.client
          / scope=[back-office.read, back-office.write]
```

三步全是设计内功能，串起来是跨身份边界提权。原邮箱事后恢复，留痕只有两次资料更新。
**判据**：OTP 目标地址取「可编辑的 profile 字段」而不是「注册时已验证邮箱的不可变副本」。

### 链 2 PDP 合作商门户 BOLA（Critical 8.3）

```
GET /user-service/v1/pdp-portal/users/agents/{userId}   ← 只校验「有门户 token」，不校验租户归属
```

**差分证明（关键手法）**：同 token 再打三条路由——

| 路由 | 结果 | 含义 |
|---|---|---|
| `GET /pdp-portal/users/{uuid}` | 405「用户不存在」 | 该路由**有**归属校验 |
| `GET /pdp-portal/users`（列表） | totalElements=1，只回自己 | 列表**有**租户过滤 |
| `GET /pdp-portal/users/agents/{id}` | 200 + 完整档案（含银行账号） | **漏配的那一条** |

⇒ BOLA 结论必须带这种「族内三条对照」，否则无法区分「设计如此」和「漏配」。

### 链 3 零凭据 SAS 预言机读私有容器（High 7.5）

```
GET /uploader-service/v1/uploader/permanently/{blobName}   → 302 到 sr=b&sp=r 的 SAS
```

路径规律三档：裸 `/temporary` → 临时容器；`/<单段>` → temp 容器；
**`/permanently/<双编码 %252F 多段>` → 私有生产容器**。

- 跟 SAS 可读率 87.4%（90/103）；对象不止头像：PDF（含 DOB 字段）、OOXML 应聘表、mp4；
- **键空间来自另一个未授权接口**：`get_users` 全量 dump 的 `faceURL` 直接给出 8 万+ 精确 blob 名；
- 边界如实记：容器 `?restype=container&comp=list` 全 404 ⇒ **只能按名取、不可枚举**，故不升级为 Critical。

### 链 4 零凭据「兑换器」oracle（Critical 7.5）

```
GET /user-service/v1/public/consultants/search?query=<username|phone>
→ 200 / 20 字段明文（真名、手机、邮箱、四级住址）
```

自身不可枚举（前缀 / `%` / `*` 全回同一状态码 517），但配上另一个接口漏出的 3,407 个账号名，
就是**批量兑换器**：账号名 → 完整 PII。73/73 HTTP 200，其中 70 条返回对象（95.9%），
`search.data.id` 与全站表 userId **70/70 一致**。

⇒ 「不可枚举」不等于「低危」：判断价值要看**有没有第二个接口能给键空间**。

### 链 5 预发凭据 → 会话 → 私有容器写（完整链）

```
公开仓库 / 预发 Blob 里的渗测报告（含账号）→ PDP 门户账号 → apibeta 会话
→ uploader 写私有容器（可信域托管 HTML/JS）
```

**跨系统串联**比单点 BOLA 值钱：公开仓库泄的是**别人做过的渗测报告**，里面有可用账号。

## 三、五条口径勘误（E-1~E-5，已进 `api-probe-layer-triage`）

| # | 误判 | 更正 |
|---|---|---|
| E-1 | curl 恒 500 ⇒ 服务挂了 | 500 是「非浏览器客户端」响应形态，换真实 Chrome 出业务码 |
| E-2 | `401 len=0` 一律当「前缀未挂」 | 要分「网关未挂」与「服务内拦截」，判据是同服务真实路由标尺 |
| E-3 | `__probe__` 判服务存活 | 网关按路径+方法精确匹配，`__probe__` 命不中任何规则 |
| E-4 | 整族 v2 全 500 ⇒ 已修 | 同族 v1 可能仍 200 开洞，必须逐版本打 |
| E-5 | 403 ⇒ IP 白名单 | 先打 UA 矩阵：短 UA 可能 175/175 放行，与 IP 无关 |

## 四、交付结构（可复用）

1. **一页摘要**：一句话结论 + 5 条关键成果 + 3 条最严重；
2. **威胁总览**：按级统计（n=208）+ 攻击链图 + 得分口径（先讲清避免数字打架）；
3. **高危详述**：每条 = 等级/状态 + CVSS 估算 + 影响资产 + 命中率 + 是什么 + 怎么打（原始请求）+ 对照 + 影响 + 证据编号 + 修复动作；
4. **其余成表**：High/Medium 合并成行，一行一条；
5. **数据泄露清单**：按数据类别分组；
6. **凭据与访问**：全部打码 + 「是否实测有效」列；
7. **攻击链复现**：3 条最完整的；
8. **目标侧整改时间线**：最硬的影响证明；
9. **负结果与已排除**：26 条 info + 8 条 false-positive + 2 条 fixed，逐条列出；
10. **修复项 P0/P1/P2** + 附录（资产清单 / 漏洞全表 / 凭据全表 / 工具索引 / 口径勘误 / 交付物索引）。

## 五、教训（按价值排序）

1. **负结果与 false-positive 单列成章** —— 复核者最容易在这 34 条上重复踩坑；
2. **族内差分对照**是 BOLA 定性的唯一硬证据（链 2）；
3. **写端点零破坏探测**：64 条写端点用「必然不合法载荷」（缺必填 / 类型错 / 不存在 id）测鉴权，让参数校验先失败；
4. **不可枚举的 oracle 配第二个接口的键空间**就是 Critical（链 4）；
5. **可信域上传**（Strapi / uploader / OSS）价值不在「能上传」，在「文件落在目标自有域」——钓鱼/水坑成功率远高于外部域。

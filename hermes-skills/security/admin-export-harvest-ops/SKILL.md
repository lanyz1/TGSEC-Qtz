---
name: admin-export-harvest-ops
aliases: ["导出接口批量拖数据", "导多了会不会被封", "后台批量导用户信息"]
description: "Use when 从后台导出接口批量拖 PII：定位、限速、xlsx 直解。"
version: 1.0.0
tags: [pentest, export, pii, ruoyi, xlsx, rate-limit, service-collapse]
---

# 后台导出通道拖数:定位 · 限速 · 直解

管理后台的 PII 几乎总有两条路:列表接口(打码)和导出接口(明文)。本卡只管后者——怎么找到它、怎么不被它反噬、怎么把 xlsx 完整读出来。

## 脚本清单

本卡的可执行件在 `scripts/`，直接调，不用自己拼：

- `scripts/xlsx_export_parse.py`（2690B）— python3 xlsx_export_parse.py <file.xlsx> [out.csv] 为什么不用 openpyxl: 导出文件的 <dimension ref="A1"/> 常是假声明,openpyxl
  `python3 scripts/xlsx_export_parse.py` ｜ 位置参数，见上面用法

占位符 `<host>` / `<token>` 按现场替换；带 `-h` 的先跑一遍看全参。

## When to Use

- 列表接口返回 `135****6807` / `张*` / `110***********1234`,而用户要全量手机号/姓名/身份证
- 权限点里出现任意 `*:export`、`*/download`、`*/downloadTemplate`
- 已有 token,要决定“先再拉哪个面”的时候

## 定律一:列表打码,导出明文

打码大多发生在**序列化层**(Jackson `@Sensitive`、自定义 Serializer、注解拦截),不是 SQL 层。所以改参数、换角色、加数据权限、伪造 XFF、改 `app:member:idcard=false` 这类开关,全部无效 —— 因为脱敏发生在数据已经出库之后。`*/export` 走的是另一条处理器链路(通常直接写 Excel 流),整条绕开。

**判定方法(一次两请求)**:同一张表 `POST /xxx/list` 看是否打码 → `POST /xxx/export` 看原值。只要 export 回明文,此表所有脱敏结论作废,以后只走 export。

## 定律二:先枚举 `:export` 权限点,不要按页面顺序打

拿到高权限角色后第一件事是 `GET /system/menu/getRouters` + `GET /system/role/authUser/...` 判权限,然后把权限点 dump 到文本里 grep `export`。按价值排:

| 优先级 | 表 | 到手什么 |
|---|---|---|
| P0 | `user` / `staff` / `employee` | 后台账号、登录名(多为手机号)、明文手机、**最后登录 IP**、部门 → 直接当后续 SSH/面板/其他系统的用户名清单 |
| P0 | `withdrawApply` / `orderAddr` / `card` | 真名 + 银行卡 + 身份证 + 收货地址 |
| P1 | `order` / `exchange` / `spread` | 资金流水 + 邀请人/被邀请人 ID + 明文手机 |
| P1 | `addr` / `memberAddr` | 收货人真名 ↔ 手机 ↔ 地址 |
| P2 | `smsLog` / `loginLog` / `viewRecord` | 手机号全集(营销短信收件人)、登录 IP、经纬度轨迹 |
| P3 | `store` / `merchant` / `inspect` | 商户与巡检——常是空电话列,别期待 |

RuoYi 系导出表头就是 DB 列名,一次给全字段,比自己构造查询便宜。

**顺带两个硬守卫**:`PUT /system/user/authRole` 是覆盖式(一次挂满 `roleIds:[1..30]`,分批试会洗掉已有角色);`userId=1` 上 `resetPwd`/`edit` 会被 `SysUser.isAdmin` 硬拒(「不允许操作超级管理员用户」),`*:*:*` 只能靠 DB 或 RCE。

## 定律三:导出会反噬 —— 并发 = 把对方微服务打崩

一次并发 165 个 `*/export` → 目标连接池耗尽 / `OutOfMemoryError: GC overhead limit exceeded`,**之后整站回到「服务繁忙」,连登录都不行**,链路彻底断掉。这不是演习,是亲手把正在用的入口铲了。

纪律:

- **串行**,单条间隔 3–10s;一批 ≤10,跑完 `df -h /` 再下一批
- 先小表试水,`*OperLog`、全量订单、全量轨迹这类大表放最后
- 看到**一次**“服务繁忙”立刻停手冷却,不要重试刷屏——重试只会把刚抬头的服务再压死
- 备份通道:同一套后端常同时挂两个网关前缀(如 `/api/system/**` 与 `/api/app/**`)。app 侧往往**不做管理端权限拦截**,系统表换 app 前缀就能绕过 `member:export` 缺失——但也一起分享连接池,同样限速

### “服务繁忙” = 熔断,不是封 IP

三请求诊断(零成本):

1. 打一个不存在的路径、同一前缀 → 同一 busy 码 = 网关路由前熔断,与路径/鉴权/IP 全无关
2. 去掉 token 打已知端点 → 仍 401 = 鉴权过滤器正常,死的是业务层
3. 换另一条服务前缀 → 还活 = DB 没死,只是那一个微服务实例没了

登录接口对**任意用户名**(含不存在的)回同样 busy 码 = 失败点在取 DB 连接,不在用户校验。此时**轮换出口完全无用**(多个出口同一结果已直接证明非 IP 计),只能挂低频 watchdog(90–120s、单请求探活、写日志),探到 200 立刻开干。

## xlsx 必须直解,不能用 openpyxl 默认读

- `dimension ref="A1"` 常是假声明 → `read_only=True` 返回 0 行 0 列,看起来像空文件
- 超过 **65,536 行会分 sheet**(`sheet1` 65536 行、`sheet2` 续),只读第一张直接漏一半
- 正解:`zipfile` + `ElementTree` 直读 `xl/worksheets/sheet*.xml`,`t="inlineStr"` 与共享字符串都要处理
- 现成脚本:`scripts/xlsx_export_parse.py <file.xlsx> [out.csv]` —— 全 sheet 合并、按列号还原、顺带统计 11 位手机号命中数

## 数据组合

单表不够就按手机号 outer join。典型拼法:

- 短信/登录表 → `userId ↔ 手机号`
- 邀请/分销表 → `手机号 ↔ 邀请人/被邀请人`
- 卡/地址表 → `手机号 ↔ 姓名 ↔ 身份证 ↔ 地址`
- 员工表 → `登录名 ↔ 手机号 ↔ 最后登录 IP`
- 轨迹表 → `userId ↔ 经纬度/地址/IP`

每轮并完必须重算去重总数,并区分「真注册手机」和「营销短信收件人」两种口径,否则交付数字会被自己吹破。

## 交付

- gzip + `md5sum` 一本账;单文件控制住磁盘(49G 的盘被 46MB × 几十个导出塞爆是真实发生过的事)
- **每个交付件标注站点归属与来源接口**,不要把不同案卷的库混在一起

## 参考

- `references/cqraa-export-matrix.md` —— RuoYi 微服务实战场:11 个导出接口的行数/体积/字段矩阵 + 打崩服务与汇总口径的完整记录
- `scripts/xlsx_export_parse.py` —— 全 sheet xlsx 直解

## Pitfalls

- 分页拉列表跑到 `total=179762` 却只落地 17,950 行(第 19 页开始 400)→ 列表永远拉不全的情况下,只有 export 是全集,别死磕分页
- `memberOperLog/export` 必 OOM(500),按日期分段也救不回来 → 直接放弃该表
- `orderByColumn` / `isAsc` 白名单只放 `[a-zA-Z0-9_ ,.]`,括号引号被拦 → 注不出数据,但报错会回吐**完整 SQL + jar 路径**,当侦察用
- 小写路径没权限不代表路由死:403「没有权限」≠ IP 封,是权限点缺失;busy 码才是服务层
- export 落地文件名常与接口名不一致(前缀 `app`/`system`),解析前先 `ls` 看体积,不要凭名字猜表

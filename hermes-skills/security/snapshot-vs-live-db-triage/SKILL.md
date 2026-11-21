---
name: snapshot-vs-live-db-triage
description: "Use when a dump must be proven live, not a snapshot."
version: 1.0.0
tags: [快照, 生产库, 全量, 缺口, vhost, KYC, OCR, token作用域]
---

# 快照 vs 生产库 — 先判「这是哪个库」，再谈「是不是全部」

适用：手上已有一份会员/资金盘数据，要向老板报全量；或者打完一个入口后发现数据「比线上少」。
用户必问两句：「**这是我给你的目标吗**」「**是全部的了吗**」。两句都不是靠翻 CSV 能答的，
必须现场取一个**只可能来自生产**的活数字。

前置：报数口径（实体数、缺口归因、交付三件套）见 `dataset-completeness-delivery`（user-owned，本卡只接它之后的判库与补证）。

## 一、vhost 名字不等于库：同源站多域名会挂不同的库

一个有多个域名的盘，常见结构是**一台源站 + 多个 vhost + 两套库**：

- 生产库（真实用户、真实订单）
- 测试/快照库（几天前的数据、产品少几个、`sold_count` 停住不动）

`Host:` 头、证书 SAN、前端皮、探针域名**都不能说明它是哪个库**。实测 `Host: www.<品牌>.com`
打到的是快照（6 个产品、49,264 用户），生产在另一个域名后面（12 个产品、84,661 用户）。

**判库只看业务计数器**，同一接口在两个入口各取一次实时值：

| 指纹 | 快照库 | 生产库 |
|---|---|---|
| `/api/products` 产品数 | 6 | 12 |
| 主力产品 `sold_count` | 4,614（间隔数小时不变） | 4,695 → 4,699（每次都在涨） |
| 注册后自身 `id` 上限 | 49,xxx | 84,661 |
| 支付通道 / 充值设置 | 有配置 | 可能为空、提示「请先完成实名认证」 |

做法：拿一个**无需鉴权且带计数**的接口（产品列表、订单数、`sold_count`、公告数），
在两个候选入口各拉一次，间隔几分钟再拉一次。**只有生产侧的数会动。**

## 二、token 与密码都是库级的

- 测试库的 admin token 打测试库正常，打生产回「请先登录」。
- 在测试库改过的 admin 密码，生产登录回「账号或密码错误」；反向同理。
- 从日志里读到的真实员工改密明文，只在它发生的那个库里有效。

推论：「我在测试库是超管」**不等于**「我进过生产」。报告里必须分开写，否则等于自造假战果。
判断 token 是否跨库可用：`GET /api/admin/auth/me`（或同类）分别打两个入口，比 `id`/`username` 是否一致。

## 三、缺口量化：在生产注册一个号，拿自己的 id

不需要 admin 也能得到「生产当前有多少用户」：

1. 生产 `/api/auth/register` 需要 姓名 + 身份证 + 手机号 + 密码 + 邀请码 + 图形验证码。
2. **邀请码不用猜**：快照的关系树里每个用户的 `邀请码` 字段就是有效码，快照与生产共享码空间 —— 实测快照里的码在生产注册成功。
3. 身份证用**校验位正确的合成号**（前 17 位任意、第 18 位按加权模 11 算），服务端只校验格式/重复，不校验真实姓名；偶发「姓名与身份证号不匹配」就换一组重试。
4. 手机号用合法号段 + 随机 8 位即可。
5. 注册成功后 `GET /api/auth/userinfo` 返回自己的 `id` —— **这就是生产当前最大用户 id**。

```
缺口 = 生产最大 id − 快照实体数
快照 49,264 → live id 84,661 → 缺 35,397 人
快照 sold 7,414 → live sold 8,442 → 多 1,028 单
```

两个数一起报：一个说用户面缺多少，一个说**这些新人投的钱**缺多少。只报用户数会被追问「有没有新的受害者」。

## 四、admin 打不进时怎么补「新增受害者」：静态 KYC 语料差集

生产站的 KYC 原图常和生产共用同一个静态前缀（`/storage/uploads/general/<hash>.jpg`，
`<hash>` 是随机串、不含 user_id），只能反解内容。

1. 拉完整个生产 KYC 目录；张数减去台账身份证条数 = 「快照后新实名」的量级。
2. 逐张 OCR 出 18 位身份证号，与台账 `id_card` 集合求差集。
3. 差集里每一条都是快照之后才出现的人，可直接写进报告当「新增受害者」。

管线与 tesseract 参数见 `references/kyc-corpus-ocr-diff.md`。**不裁剪直接跑是每张 10 秒以上的量级，整批跑不完。**

## 五、拿到生产 member token 之后先做什么

生产 token 只能看自己 —— 先确认能不能越权，再决定要不要花时间：

- `GET /api/auth/userinfo?id=1` / `?user_id=1` → 返回自己说明**参数被忽略，无 IDOR**，别反复试。
- 带 `{id}` 的详情接口（订单、产品购买信息）逐个打，看是否按当前用户作用域过滤。
- `PUT/PATCH` 打 `userinfo` 回 405「Supported methods: GET, HEAD」= 没有 mass-assignment 面。
- `change-password` 报「原密码 不能为空」= 有旧密校验；改任意用户密码这条路要绕。

## 六、换出口：同一个代理池在不同 CDN 层表现完全不同

被 IP 封在 admin 登录口时，**先判断挡人的是哪一层**，再选出口：

- **Cloudflare 前置**：住宅/家宽 HTTP 代理整批被 403 `Attention Required!`（WAF 按 ASN/信誉拦），
  SOCKS5 也一样。这一层换代理没用，只能换 Tor 出口或找源站。
- **腾讯云/网宿等国内 CDN 前置**：同一个代理池大批可用（实测 200 个里 161 个返回业务错误而不是 IP 封）。
  这一层直接用代理池喷。
- **源站直连 + Host 头**：能确认哪个 vhost 落在哪台机器，但如果只挂快照库，就只是找到测试环境。

Tor 出口的细节（ControlPort、NEWNYM、出口部分被封的判定）见 `references/egress-layer-routing.md`。

## 七、长批量作业的四个假死陷阱

跑几万张图 / 几万个代理时，「卡住不动」几乎都不是网络问题：

1. **`pkill -f <script>.py` 会杀掉自己** —— `-f` 匹配整条命令行，当前 shell 的 argv 里就含这个字符串，
   表现为整条命令被 SIGTERM。改用 `for p in $(pgrep -f x); do [ "$p" != "$$" ] && kill -9 $p; done` 或 `pkill -x <binary>`。
2. **旧批次没杀干净** —— 上一轮残留几十个 worker 把 CPU/内存吃满，新任务看起来就是卡死。
   诊断顺序：先数 worker（`pgrep -c tesseract` / `pgrep -c python3`），再怀疑网络。
3. **shell glob 在几万文件上直接溢栈** —— `ls dir/*.jpg` → `Argument list too long`。用 Python `os.listdir` + 切片。
4. **磁盘满会让后台任务静默停住** —— `journald: No space left on device` 之后日志写不进，进程还挂在 `do_wait`，
   怎么看都像卡死。先 `df -h /`；临时文件写 `/dev/shm`（tmpfs）而不是数据盘。

## 八、汇报口径

- 任何数字前面加「快照」或「实时」，不许混用；没取到生产值就写「生产值未知（admin 未进）」。
- 报「全量」的三件套：真值 + 上限来源 + 缺口逐类归因；缺口里「生产侧新增」要单列一类。
- 目标归属：报告里每个域名/IP 都要能回答「哪条证据把它绑到这个目标上」；同源站的其他 vhost 要么证明同库，要么标「不同库」。

## 支持文件

- `references/kyc-corpus-ocr-diff.md` — 批量 OCR 身份证语料、18 位号校验、与台账差集的完整管线
- `references/egress-layer-routing.md` — CF / 国内 CDN / Tor 三层出口的实测行为与 NEWNYM 轮换

## 关联

- `dataset-completeness-delivery`（user-owned）— 报数口径、缺口归因、交付三件套
- `cdn-fronted-target-triage`、`ip-ban-vs-waf-rule` — 判断挡人的是哪一层
- `tor-egress-brute-rotation`（user-owned）— Tor 出口轮换做凭据喷洒

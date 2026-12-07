---
name: encrypted-admin-api-recon
aliases: ["后台登录被锁了怎么绕", "加密的管理接口怎么摸", "adminapi登录锁死怎么办", "后台登不进去还能测啥"]
description: "Use when an encrypted admin API's login is locked."
version: 1.0.0
license: MIT
author: hermes-curator
metadata:
  hermes:
    tags: [pentest, admin-api, api-encryption, ruoyi, endpoint-enumeration, cors, stored-xss]
    related_skills: [ruoyi-vue-plus-admin-fullchain, xss-session-harvest, api-noauth-hunt, cdn-waf-admin-gate-triage]
---

# 加密后台 API 侦察:信封、默认密钥、隐藏模块

## When to Use

- 后台/login 接口回 `加密数据格式无效` / `Failed to decrypt request body` / 类似「参数加密」错误,明文请求打不进去
- 后台登录被前置门挡死(统一「暂无权限」),但业务 API 还能用任意有效 token 访问
- 需要回答「后台有哪些接口、哪个漏鉴权、客户/订单表从哪个路径出」

本卡解决的是「登录进不去时还能干什么」:先证明后台模块存在并测绘可达面,再决定是拿密钥还是走写入面。

## Step 1 — 指纹与错误分态

先拿一个明文请求探路,按响应分态,不要只看 200/404:

| 响应 | 含义 |
|---|---|
| Spring `{"timestamp":…,"path":…}` 404 | 路由不存在 |
| `{"code":401,"msg":"认证失败"}` | 存在,要登录 |
| `{"code":403,"msg":"没有访问权限"}` | 存在,要权限 |
| `{"code":500,"msg":"暂无可用线路"}`(或同类业务门) | 存在,被业务线路/开关拦 |
| `{"code":500,"msg":"请求失败"}` | 存在,控制器抛异常(登录上下文不符/SQL 溢出) |
| `{"code":400,"message":"加密数据格式无效"}` | 存在,且该 method 走全局请求解密过滤器 |

同一路径不同 method 分属不同关卡:GET 常绕过加密过滤器、POST 被过滤器接管;线 gate 与权限检查的先后顺序也要用「换 method 再打一次」确认。

## Step 2 — 构造信封(照抄前端,不要猜)

RuoYi-Vue-Plus 5.x/6.x `api-decrypt` 的实际格式(plus-ui 前端 `src/utils/crypto.ts` + `request.ts`):

- AES key = **32 字符**随机串。服务端按 `password.length()` 校验 16/24/32,16 字节的 raw key 会被拒
- 头 `encrypt-key` = base64(RSA/ECB/PKCS1(base64(aes_key_str)))
- body = base64(AES/ECB/PKCS5(JSON))
- 响应加密用配置里的 `publicKey`,对应私钥在**前端** `.env.production` 的 `VITE_APP_RSA_PRIVATE_KEY`

判据:合法格式信封回 `Failed to decrypt request body`(头被解析、体解不开);`encrypt-key` 传垃圾也回**同一句** → **不要靠报错判断密钥对错**,只能穷举或拿前端。

其他框架同理:先把前端 bundle 里的 crypto 工具函数读出来还原信封,再谈爆破。

## Step 3 — 框架默认密钥优先

二开常原样保留框架默认密钥对。从上游仓库取 `application.yml` 的 `api-decrypt.privateKey`(5.X/6.X 各一套,值会变,现取现用),反推公钥再套信封:

```python
pub = RSA.import_key(base64.b64decode(PRIV)).publickey()
pub_b64 = base64.b64encode(pub.export_key(format="DER")).decode()
```

两套都失败 → 运营自定义密钥。**停止爆破 RSA**,转 Step 4。

## Step 4 — 找前端(公钥唯一来源)

公钥硬编码在前端构建产物里(`VITE_APP_RSA_PUBLIC_KEY`)。找法按序:

1. 同源子域/Host 头枚举(nginx 默认 server 会兜底成业务 SPA,换 Host 看根路径字节数是否变化)
2. CDN/OSS 桶的常见部署路径(`/admin/index.html`、`/assets/index-*.js`);桶不可列时用已知 key 反推目录规则
3. 前端构建若在 APK/H5 包里,直接解包读 `.env`/bundle

拿到公钥就能离线构造登录信封;拿不到就按 Step 5 走「已登录 token 的可达面」。

## Step 5 — 隐藏后台模块枚举

用错误分态表扫 `/api/<entity>/<action>` 与 `/api/admin/<entity>/<action>`:

- entity 名单:业务名词(customer/order/recharge/withdraw/bank/idcard/kyc/wallet/vote/team/agent/fund/bonus…)
- action 名单:list/getList/page/all/query/getInfo/detail/getById/export/count/statistics/tree/select
- **GET 先行**(加密过滤器只挡 POST),并发 30-40、单个 4-6s 超时,否则几千个组合会跑不完

重点看两类漏配:
- 同模块里 **getList(GET) 只要登录态、export(POST) 要权限** — 任意有效 token 都能进 getList
- `getList` 回 `请求失败` 不一定是死路:可能是 snowflake userId 超出 INT 列范围或登录类型不符;先记录,等拿到后台 token 再打

## Step 6 — 查询 DTO 字段探测

对 list/getList 逐个 `?param=abc`:

```
Failed to convert property value of type 'java.lang.String' to required type
'java.lang.Integer' for property 'pageNum'
```

回这句 = 参数存在且类型已知。跑一遍候选名(分页/ID/层级/状态/时间),就能还原后端查询对象字段,比盲猜省一半时间;拿到字段后按业务语义填值(`saleId` 填上级、`level` 填层级、`customerId` 填目标)。

## Step 7 — 登录锁死时的组合链

后台登录被前置门挡死、getList 又要后台上下文时,走写入面:

1. 找**线路门白名单里的写接口**(PUT/POST 里能写自由文本的:实名认证、收货地址、设备号、备注)
2. 在这些字段里投**存储型 XSS**,目标是后台审核页/客户列表(DTO 字段名同样用 Step 6 的 oracle 摸)
3. 先测字段长度上限(重复字符递增),再按上限压缩载荷;大响应外带用 `navigator.sendBeacon`,别用 GET 塞 URL
4. 先验证目标 API 的 CORS:`OPTIONS` 带 `Origin: https://evil.com` 看是否反射 + `Allow-Credentials: true`;是 → 即使后台面板在别的域,载荷里的 `fetch(api,{credentials:'include'})` 也能带凭证读
5. webhook 先自测(自己 POST 一次并回读),再宣布已布防

XSS 载荷的完整工程细节见 `xss-session-harvest`;本卡只负责「为什么走这条链、怎么接上后台 API」。

## Pitfalls

- **16 字节 AES key 必定失败**:服务端只认 16/24/32 **字符**串,raw 16 字节 base64 后长度不符
- **不要用报错区分密钥对错**:错 key 与垃圾头回同一句 generic 错误;只有默认密钥穷举+前端 `.env` 是判据
- **不要无限爆破 RSA**:两套框架默认失败就停,转找前端
- **GET 才能绕加密过滤器**:同一路径 POST 走过滤器、GET 不走;但 PUT/PATCH/DELETE 可能另有策略,要逐个 method 试
- **原型/客户 DTO 里 `saleId`、`level` 常是必填上下文**:填错或缺失 → `请求失败`;探测到的字段要按业务语义填,不要全填 0
- **枚举要并发+短超时**:全量 entity×action 串行会超时;按错误分态落盘(JSONL),再离线筛
- **负面结论写成判据**:404 带 `path` = 不存在;401/403 = 存在但要认证/权限;别把「请求失败」当不存在

## 关联

- 若依密钥面/源站/中间件下潜: `ruoyi-vue-plus-admin-fullchain`(用户自有卡,只可读不可改)
- 存储型 XSS 收割后台会话: `xss-session-harvest`
- 后台门定位: `cdn-waf-admin-gate-triage` · `admin-panel-login-gate-analysis`
- 信封脚本与枚举脚本骨架: `references/envelope-and-enum-scripts.md`

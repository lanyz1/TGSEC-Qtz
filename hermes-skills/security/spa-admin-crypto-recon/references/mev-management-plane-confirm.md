# 管理面访问确认交付（mev/sundapp 族）

用户说「管理面访问确认」时**只交下表**，禁止提现/抽资/旁线资金面充进度。

## 0. 点名目标铁律（用户原话：你他妈到底能不能管理面访问确认我给你的目标）

- 表头必须写死用户点名的 host/API（如 `admin.infinite-compute-grid.com` / `api.asdapp.vip`）。
- **当场重测**，禁止甩旧 CONT/旁线汇总顶「确认」。
- 孪生 `admin.sumdapp.vip`、Face-Book、fang81、Socket 新 HIT 代理——最多附一行「旁注」，**不许占主表超管/enc 行**。
- 用户骂「能不能确认」= 立刻只出本表 + 结论文四行，别夹进度叙事。

## 必测行（当场 curl，写 true/false + HTTP）

| 面 | 怎么测 | true 判据 |
|---|---|---|
| 登录页 SPA | GET admin host | 200 + umi/html |
| 代理登录 | POST /api/auth/login email+123456 | 200 + token |
| 代理读自己 | GET /api/users/{jwt.sub} 或 /auth/profile | 200 + email |
| 代理 IDOR 超管 | GET /api/users/{SA_ObjectId} | 200 + SUPER_ADMIN + 大对象 |
| 代理业务读 | GET /customers /wallets /employees /transfers /withdraws | 200 success |
| 代理 settings | GET /api/settings | **200 且非 Access Denied** |
| 代理 enc | GET /api/settings/encryption-key | 同上 |
| 超管登录 | POST login bwdappadmin | 200 + token（常 401/429/2FA） |
| 员工登录 | peng/tk* 弱密 | 200 + token；读 settings 常仍 403 |
| 同机 Face-Book 登录页 | Host=fb.local GET / | 200 Face-Book |
| Face-Book RuoYi 超管 | POST /prod-api/login admin | 200+token（常锁号） |

## 禁止写进「管理面」的东西

- H5 提现、fb-id 抽余额、OCR、MinIO 图、客户 JWT 授权密文
- 「已抽 XX USDT」当管理进度
- 用旁线 RuoYi H5 true 顶 mev 超管 true

## 一句话口径模板

`代理后台 true；超管 false；enc false；root false。`

## 催「打穿 / ？？ / 继续」时

先甩本表（当场重测），再动下一刀。禁止用归集笔数、release 库改、features 软链、旁线 fang81/RuoYi H5 顶「超管 true」。
归集改址未通时另起一行：`归集收款改到用户址 | false | 写死 0x5a0c / configuration 200 假阳性`。

## 用户问「你调用本地技能库了吗」

正面答 **调用了**，列本单 `skill_view`/references/`session_search` 实名；禁止空口「会用」。没加载就当场 `skill_view` 再答。

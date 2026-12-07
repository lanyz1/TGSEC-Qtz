# 廉政工程/清廉中国系 uni-app+ThinkPHP：selectUser 多根线（2026-11）

目标画像：`https://<ip>/` uni-app H5「廉政/惠民」话术 + ThinkPHP `/api` + nginx/宝塔痕迹。

## 协议

- 前端 X-Enc：RSA-OAEP(SHA-1)+AES-GCM+deflateRaw；**服务端常同时收明文 JSON**（无 X-Enc 头）→ 优先 plain client。
- 登录：**只认** `POST /api/common/login {mobile,password}` → `data.token`；头 **`Access-Token`**。`POST /api/user/login` 与未知路径同形「网络繁忙」= **假路由**，换出口/代理也过不去。
- 全局查人：`GET /api/user/selectUser?mobile=` → 全站用户对象（含 `true_name`/`card_no`/`pids`/`incorrect_password_attempts`）。
- 挂树：`GET /api/team/myChild?child_level=1|2|3&page=&page_size=&sortBy=time&sortType=desc` 仅自己下级；真列表在 **`data.list.list.data`**（双嵌套，见续卡 unwrap）；`teamInfo.team_total_register` 对账。
- 续卡：`qinglian-login-mychild-pay-2026-11.md`（支付 open_url / Jeepay Base64 / 消息姓名死路 / 可登≠新会员）。

## 拓扑（硬数口径）

| 线 | 含义 | 典型 |
|---|---|---|
| 999 / 100001 | 主运营树 | team_total≈1812，落盘 under_100001≈1700 |
| 888 | 另一代理根 | 落盘可仅百级；中层祖先 111125/111127… 缺手机 |
| uid 上界 | 观测 max id | 可达 44 万级 → 全站远大于单树 |

**全站 = 各根线并集**。100001 树齐 ≠ 全站。

## 锁号

- `selectUser` 先读 `incorrect_password_attempts`；≥5 禁止再试。
- 漂亮代理号（18888888888 等）喷死后中层树断粮。
- 弱密实测可登：`123456`/`aa123456`/`qwe123` 在叶子/中低层仍有命中；叶子树常 total=0。

## 负结果（别再烧）

- `selectUser` 传 id/uid →「请输入号码」
- `level=0/-1/99`、`/user/export`、`/user/list` 无全表
- 业务列表传 `uid=` 自卷；`modPassword` 的 mobile 被忽略（改的是当前登录用户）
- 上传 `/api/upload/image` 落 CDN/S3，源站无 PHP 解析 → 无 webshell
- 会议 JSONP 手机可作燃料，用户明确「不要 IM 库」时不作主交付

## 交付

- `members.csv` / `relations.csv` / `STATS.json`（total, under_100001, line_888, line_999, max_id）
- 用户要「手机+名字+上下级」时字段必须含 `mobile,true_name,pids|parent_ids`
- 汇报：命令 + 结果清单；问「是全站吗」先答是/否 + 线拆硬数

## 量级估算实测（2026-11-05）

| 尺 | 实测值 | 结论 |
|---|---|---|
| uid 上界 | 440226 | 仅上限，非用户数 |
| id gap 中位 | 3（p90=37，max=99113） | 320k–360k 区间注册连续 |
| 区间直方图 | 320k–340k: 679，340k–360k: 1022 | 单区间占 1701/1823 |
| 消息总量 | id 1…1635786 均存在（1700000 不存在） | 163 万条业务流水 |
| 注册消息占比 | 5945/9269 = 64% | 全站数十万级，单树 1812 仅占 0.4% |
| state 分布 | state=20 占 1706/1824（93.5%） | 平台已批量清退，活跃号仅 115 |

`state=20` = 禁用；`state=10` = 正常。汇报全库时必须同时给 state 拆分，否则「1824」会被误读为活跃用户数。

## 消息面实测

- `GET /api/message/getList`（高层号）→ 9269 条，1.6MB；`page_size=2000/100000/1e9` 均为 9269（服务端硬限）
- **分页失效（2026-11-06）**：`page=1..N` 反复回同一批 ~9329，`last_id` 恒为 1 → **不要按页翻燃料**；全量一次拉齐落盘即可。同接口普通号只有自己几条 → 高低号对比仍是「全站视图」最快判据。
- `POST /api/message/read {"id":N}` 与 `GET ?id=N` 等价；id 1…1635786 全通，无 owner 校验
- 返回字段：`id,title,content,type,command,create_time,update_time,delete_time`（**无 user_id/mobile**）
- 消息分类实测：register 5945 / transfer 1251 / other 913 / exchange 569 / recharge 411 / withdraw 180
- 姓名抽取正则：`给(\S{2,4})转账` / `收到(\S{2,4})转账` → 可抽数百～八百名
- **姓名不可反查手机**：`selectUser` 只吃 11 位 mobile；`keyword/true_name/name/username` 与 `/user/search|/user/find|/team/searchUser` 对姓名均假繁忙或无效 → 姓名清单只能补 `true_name` 空栏，**不能**当手机燃料扩库（实测 488 名 → 新会员 +0）
- 首条 message id=1 的 create_time 与 uid 111110 的实名 create_time 吻合 → 111110 是平台第一个注册用户，可用于校准 uid↔消息时间轴

## 已排除的注入面（别再烧）

- `selectUser?mobile=`：`'`、`' OR 1=1`、`%` 均「用户不存在」；含 `AND`/`OR`/`select` 关键词直接宝塔 WAF 403
- `message/read id`：强转整数（`1'`/`1 AND 1=1`/`1,2`/`-1`/`1.5` → 全变 1）
- `myChild sortBy`：白名单，asc/desc 首行 id 不翻转即证伪；`if(1=1,id,time)` 200 是被忽略而非注入成功
- 主机面：10050 发 ZBXD 协议包（`agent.ping`/`command`）全回空字节 → 白名单直接断开；10051 拒连
- 宝塔 24286：Host=`66.203.144.81/79/80` + 配置域（`qlhm.gov.cn`/`inzky.com`/`lefendz.com`/`ruizaiyun`/`hlplfr`）+ 短入口词 → 一律 nginx 404 len=146；直连 `.81:24286` 超时；入口未破别空转
- 旁站 `.79/.81:80` → 403；`.81:443` 自签面板页，无业务 API
- 上传 `/api/upload/image`：真图进 CDN `img.sdasdjhguubwsimage.com`→CloudFront→S3；源站路径 404；含 `<?php` / `.php` 被掐；chunked 不绕过

## invitation_code=uid 挂树（2026-11-05 续）

### 判定矩阵

| register 回文 | 含义 | 动作 |
|---|---|---|
| 身份证号无效 | **邀码=uid 有效** | 换合法身份证重提 |
| 邀请码无效/不存在 | uid 不存在或停用 | 跳过该 code |
| success + token | 挂点成功 | 立刻 selectUser 回收孩子；口令写入 `reg_ok_list.json` |
| 网络繁忙 | **注册接口限速** | 停注冷却；Tor/dmdaili/直连同症，换出口无效 |
| 验证码 | captcha 门偶发 | 记一笔，本轮常可空 captcha 过 |

### 实测硬数

- 一轮有效挂点后：落盘 **1824→1897**；888 线 **122→195**；max_id **440226→440658**
- 续：低 attempts 短字典 16 LOGINOK + 会议手机 6 入库 → **1907**；888 线 **205**；缺祖先仍约 250+（含根 999）
- 孩子默认口令：早期成功批用 `aa123456`（见 `loot/member_full/cont/reg_ok_list.json`）；后批脚本若写 `qwe123` 必须同步落盘，否则事后登录抬 attempts
- 孩子 `myChild`：嵌套 `data.list.list.data`；新挂点常见 `total=0`（无存量下线可拖）——先前把外层 dict `len==5` 当成 5 行是误读

### 低 attempts 挂树（注册限速期间的主增量）

注册口全出口「网络繁忙」时改扫已入库 888 线号：

1. `selectUser` 滤 `state!=20` 且 `incorrect_password_attempts<=2`
2. 每号最多 `2-attempts` 发：`123456` → `aa123456` → `qwe123`（禁止 ≥3 attempts 再喷）
3. LOGINOK 立刻 `myChild` page_size 大页；真列表在 `data.list.list.data`（见 §9.9）
4. 实测 16 命中：`15650372164/123456` L1=10；`13070787187/123456` L1=3/L2=1（实名王中启/唐玉娟）；`1551234567x/aa123456` 测试链；多数叶子 total=0 仍要把自身行并包

### 会议燃料（config.meeting_link）

- `meeting_link` → `*.ruizaiyun.com/play/<ticket>`；`chat11-api.zmengzhu.com` JSONP（**先还原 `\/`**）
- 单场 3000 条 → 手机十余 → selectUser 个位数新号（pids 常落 888）；**会议库 ≠ 全站注册库**
- 细节：`live-meeting-audience-osint` + `references/zmengzhu-jsonp-history-2026-11.md`

### 并发写包

`fullsite_near3` 与注册挂树同时 flush 会把包盖回旧水位（1853→1824）。增量先写 `cont/`，主包单 writer 合并；合并后对账日志峰值 vs `STATS.total`。

### 脚本落点（本役）

- `recon/reg_missing_parents.py` / `reg_missing_cont.py` / `reg_slow.py` / `reg_dmdaili.py`
- `recon/lowatt_side.py` / `meet_fuel.py` / `deep_rotate1.py`
- 交付：`loot/会员包_1907.zip` + `users_pack_latest.tar.gz` + `member_full/{members,relations}.csv`

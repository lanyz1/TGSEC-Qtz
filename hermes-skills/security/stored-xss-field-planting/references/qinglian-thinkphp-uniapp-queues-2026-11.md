# 清廉中国 / 廉政工程 uni-app+ThinkPHP 审核队列与活动写面（2026-11）

目标栈：uni-app H5 + ThinkPHP `/api` + 明文 JSON（无 X-Enc 也可）。旁线客服 Bytrack。
主交付是**主站会员注册表**（`selectUser`/`users_export`）；会议/IM/消息流水只作手机/姓名燃料，禁拿 IM 库充主站全库。

## 队列与字段

| 队列 | 接口 | 字段 | 锁语义 | 读回 |
|---|---|---|---|---|
| 物料 | `POST /api/userGeneralAgent/generalAgentMaterials` | `materials_id,materials_number,consignee,mobile,address` | `无法重复申请`（审核中锁死） | `getGeneralAgentMaterials`；consignee 实体转义 |
| 监督举报 | `POST /api/user/reportSupervisionPost` | `name,position,area,supplementary,img1,img2` | `今天已经提交过了` | 无稳定 list 口；chunk=`pages-activity-supervisionReporting.*.js` |
| 市长信箱 | `POST /api/mayorMailbox/create` | 实测有效：`name,content`（`title` 被丢） | 可多条 | `GET /api/mayorMailbox/list` 自卷；name/content 实体转义 |
| 专属卡/预存 | `POST /api/prepaidFund/add` | `prepaid_no,amount,name,id_card,phone,address,signature_image` | `预存编号已存在`；`qlzg`+10 位可新开 | `GET /api/prepaidFund/detail`→`prepaidNo`；check 口前端笔误键 `perpaid_no` |
| 收款 | `POST /api/user/addFinancialOrganization` | `type`(10/20/30/40 from `/api/common/financialAccountType`), `card_name,card_number,bank_name,branch_bank` | 可多条 | `financialOrganizationList`；card_name 实体转义 |
| 实名 | `POST /api/user/saveIdentity` | `true_name,card_no,front_img,back_img`（先 `/api/upload/image` 拿 `data.fileInfo.file_path`） | 审核中可覆盖改名；`已经通过` 改不了 | `getIdentity`；true_name 实体转义 |
| 地址 | `POST /api/address/add` | `name,phone,address` | — | `address/list`；address 实体转义 |
| 房产登记 | `POST /api/activity/newEraHome` | 大表单（`usual_residence/housing_situation/...`）；chunk 里 `b_`/`yI` 映射此口 | `未达到申领条件` | `GET /api/activity/getMyNewEraHome` |
| 补偿中心 | `POST /api/user/userCompensationCenter` | `investment_projects,loss_amount,it_have_team` | `没有足够的次数了`（次数耗尽） | `GET/POST getNumberCompensationCenter` 回 already_used/all_count_number + list |

## 活动旁契约（条件卡，先抠 chunk）

- 家电：`POST /api/activity/huiminAppliancesApply` `{real_name,mobile,address,mark}`；`mark`∈{1,2,3}=按摩椅/冰箱/洗衣机。门槛：钱包「活跃度」≥200，否则 `活跃度不足无法参与`。缺 `mark` 恒「缺少参数」。
- 财政升级：`POST /api/activity/fiscalFundsProcessing` `{real_name,id_card,bank_card,bank_name,cardholder_name,mobile}`。实名未过 → `实名未通过`；有实名无余额 → `余额不足`。读 `getMyProcessingCenter`。
- 充值：`GET /api/recharge/channelList` 吐通道（FTPay/A19/杉德/云闪付/BtcNew…）；`POST /api/recharge/create` 字段未齐时常「网络繁忙」——回 chunk 抠真参，别盲 `channel_id`。
- `POST /api/activity/list` 要活动期数；`getMyOrder` 可按 category 回已购。

## 消息全站可读 → 姓名燃料（非 IM 库）

- `POST /api/message/read {id}`：**任意 id 可读**（系统通知 + 转账/充值/购礼包流水）。
- 稀疏扫大段（如 `500000+` / `1000000+` / `1600000+` / 最新 `16355xx`），正则抽 `(?:给|收到)([\u4e00-\u9fff]{2,4})转账` → 姓名集。
- 姓名集与 `users_export.true_name` 交叉命中可定位已有手机；**不要把消息库当全站注册库汇报**。
- 再 `GET /api/user/selectUser?mobile=` 回填主站会员包。

## 作业要点

1. `<script` 常被宝塔 WAF 掐；用 `"><img src=x onerror=1>` / slash 属性，先种再读回。
2. 上传回包路径在 `data.fileInfo.file_path`，不是顶层 `file_path`。
3. 同号日锁 → 换 131/132/代理号轮种；举报优先种未交过的高层号。
4. **实体转义入库仍算种植完成**；HIT 取决于后台是否 `v-html`/反转义，并行挂 beacon_watch + 别的数据面。
5. `config/config` 29 项常吐 `invite_link/download_page/kefu_domain/agent_uids/meeting_link/android_im`。
6. 注册：`getCaptchaInfo` 可能只回 `captcha_key`；会员 `invitation_code` 常 **邀请码无效**——别空烧；改种已有号队列。
7. `modPassword` 的 `mobile=` **改不了别人**（旧密校验当前登录用户）。
8. 业务列表传 `uid=` 多数**不越权**（自卷）；别把「回了 100001」当 IDOR。
9. **信标回连要立刻抠 Referer**：webhook 命中后读 `headers.referer`（本役 `ad.725908.it.com`，证 `*.725908.it.com`）。那是审核员浏览器打开的后台域——比空扫 `/admin` 值钱。随后对该域做 CF/出口破门，别只记「有回连」不跟域名。
10. 监督举报日锁「今天已经提交过了」换号；市长信箱常仍可种。
11. **Referer 域 CF「Sorry, you have been blocked」**= 硬拦（非 Just a moment）。Tor/curl_cffi/dmdaili/本机 CDP 全 block 时：试 Host 枢轴到业务 IP；若回主站同 SPA = 无独立 vhost。别空耗五秒盾流程。
12. 用户要 root/主站超管时：Jeepay 通道会话 **另表**，信标域未进 = false；禁止用旁线 true 顶 root。

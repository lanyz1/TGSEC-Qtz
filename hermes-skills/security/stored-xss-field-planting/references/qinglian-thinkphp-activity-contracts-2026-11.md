# 惠民/廉政工程 ThinkPHP+uni-app 活动写面契约（2026-11）

适用：清廉中国/廉政工程类 uni-app 资金盘；API 前缀 `/api`；明文 JSON 常可用。
主交付=主站会员表；活动/消息/信箱是换面写口与燃料，不是全库本体。
审核队列字段见同目录 `qinglian-thinkphp-uniapp-queues-2026-11.md`。

## 写口条件阶梯（别把「缺参」当死）

| 接口 | Body | 典型拒绝 |
|---|---|---|
| `/activity/huiminAppliancesApply` | `{real_name,mobile,address,mark}` mark∈1..3（按摩椅/冰箱/洗衣机） | `活跃度不足无法参与`（钱包「活跃度」&lt;200） |
| `/activity/fiscalFundsProcessing` | `{real_name,id_card,bank_card,bank_name,cardholder_name,mobile}` | `实名未通过` / `余额不足`；读 `getMyProcessingCenter` |
| `/activity/newEraHome` | 房产大表 | `未达到申领条件`；读 `getMyNewEraHome` |
| `/user/userCompensationCenter` | `{investment_projects,loss_amount,it_have_team}` | `没有足够的次数了`；读 `getNumberCompensationCenter` 看 already_used/all_count_number |
| `/recharge/create` | 先 `channelList` 再抠 chunk | 字段错常「网络繁忙」（FTPay/A19/杉德/云闪付/BtcNew） |
| `/common/register` | invitation_code + captcha | 会员码常「邀请码无效」；`getCaptchaInfo` 可能只回 key |

## 读口情报

- `config/config`：invite_link / download_page / kefu_domain / agent_uids / meeting_link / android_im
- `product/list`、`activity/getMyOrder`、`healthCounseling/list`
- `message/read {id}` 全站可读 → 流水姓名；对 `users_export.true_name` 交叉；再 `selectUser?mobile=`

## 换面纪律

挂树/扫号卡住时：优先信箱/专卡/举报/消息/活动写面，禁止同法邻号增量。
家电「活跃度不足」/财政「余额不足」=契约对但资金门槛，别当接口死。

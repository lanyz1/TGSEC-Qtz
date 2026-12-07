# 双币商城盘画像（资金盘的兑付橱窗）

这类「商城」不是电商，是资金盘给受害人看的**兑付橱窗**：挂 iPhone/黄金当饵，用平台自印的币种结算，实物库存几乎全 0。

## 1. 双币结构 = 第一眼判据

商品 `salePrice` 恒为 `0.00`，只收内部币种：
- `pointCost`（积分）= 拉人/签到/返利刷出来的，平台自印
- `healthCoinAmount`（健康金 / 投资金）= 法币充值进来（对应后台 `recharge`）

双币夹一个商品 = 把「投资」与「拉人头」两个动作都绑在兑付橱窗上；两币都不可提 = 闭环印钞机。

## 2. 返利卡 = 庞氏算式（最硬的证据）

会员卡/问诊卡类商品的 `description` 自带收益率，乘一遍天数即可：

```
2 次卡：38 积分 → 日返 3 × 30 天 = 90    (235%)
5 次卡：98  → 8 × 30 = 240              (245%)
10 次卡：199 → 20 × 30 = 600           (302%)
30 次卡：580 → 60 × 30 = 1800          (310%)
```

30 天 2.4–3.1 倍、无对应收入来源 = 后进者的钱付前人的息。**报告写算式，不写形容词。**

## 3. 伪科学商品 = 定性铁证

实测原文（直接引用即定案）：

> ZFK·5D<伪科学词><理疗器械>：生物电细胞共振、太赫兹、旋磁切割、远红外线、石墨烯、负氧离子、光能波、臭氧、高频筋膜松解……输出有序的能量，改善人体微循环，让细胞从无序逐步转向有序，达到**自然修复状态**。（39999 积分 + 500 健康金）

饵料型商品：旗舰手机、纪念黄金 1g、足银 999、面巾纸 —— 实测 5 个商品库存 `0/0/0/2/1`，兑换即画饼。`stockQty` 未授权可读，直接引用。

## 4. 未授权端点（实测无需 token）

```
GET  /api/client/mall/product/list?pageNum=1&pageSize=200     # 全量商品：双币价 + stockQty + coverUrl
GET  /api/client/mall/product/detail?id=<id>
POST /api/client/member/package/list  {"pageNum":1,"pageSize":50}   # 会员包 + 返利参数
POST /api/client/common/agreements    {"type":"service|privacy"}    # 协议全文（运营主体线索）
GET  /api/client/home/index            # 401 登录状态已失效（这层有门，正常）
```

坑：`cms/article/page`、`recharge/options`、`consult/profile/list`、`meeting/current` 用 GET 回 405、用 POST 回 `500 系统繁忙` = 要 body 字段或需登录，别当「无洞」也别当「已排除」。

## 5. 配套画像

- `health-coin/transfer/*`（币可转赠）+ `merit/levels`（功勋值等级）+ `consult/*`（问诊权益）= 拉人 + 权益 + 变现三段式。
- `meeting/current`、`offline-salon-*`、`dreamer-apply`、`team-leader-apply` = 线下宣讲会 / 团队长体系，目标人群是中老年。
- 同类「健康盘」常配一个独立 IM App（Flutter + openIM）= 一对一陪伴话术，防受害人被家人劝住。

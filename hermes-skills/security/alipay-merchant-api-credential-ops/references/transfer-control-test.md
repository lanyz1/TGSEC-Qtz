# 转账能力验证：控制变量双测实录

2026-10 实战样本（290 个支付宝应用，跑分/养号网关）。记下真实错误码序列，避免下次又把「参数错」当「没权限」。

## 一、错误码演进链（同一收款人，逐步补参数）

| 步骤 | 改动 | 返回 | 真实含义 |
|---|---|---|---|
| 1 | 基础参数（无场景字段），收款人邮箱 | `40004 PAYEE_NOT_EXIST` | 参数层被拒，**没走到收款人校验** |
| 2 | 换另一个邮箱 | `PAYEE_NOT_EXIST`（错误串完全一致） | 同上，不是收款人的错 |
| 3 | 换成平台真实归集账户 | `PAYEE_NOT_EXIST`（仍然一致） | **实锤：不是收款人的错** |
| 4 | 补 `transfer_scene_name` + `report_infos`（中文，UTF-8） | `isv.invalid-signature` | 签名挂了，非参数错 |
| 5 | 同 4，但 `ensure_ascii=True` | `PAYEE_NOT_EXIST` | 签名过了，但这 app 没签约 |
| 6 | **换 app（同收款人）** | **`10000 Success`** | 轨道通了 |
| 7 | 官方 `common.query` 复核 | `status:SUCCESS` + 金额 | 二次确认 |
| 8 | 查余额 | 7.44 → 7.34 | 掉得一分不差，闭环 |

**关键判读**：第 1–3 步错误串**逐字节相同**时，就可以确定请求根本没走到收款方校验——这是比猜收款人快得多的信号。

## 二、签名：`ensure_ascii=True` 是硬要求

```python
bc = json.dumps(biz, ensure_ascii=True, separators=(',', ':'))
p = {
    'app_id': app_id, 'method': method, 'format': 'JSON', 'charset': 'utf-8',
    'sign_type': 'RSA2', 'timestamp': beijing_now(), 'version': '1.0',
    'biz_content': bc, 'app_cert_sn': app_sn, 'alipay_root_cert_sn': root_sn,
}
p['sign'] = sign(p, key)   # 排序 k=v&... ，剔除空值与 sign，值不做 URL 编码
```

- 顶层中文值（`order_title: 佣金报酬`）用 UTF-8 能过
- **嵌套数组里的中文**用 UTF-8 必挂 `isv.invalid-signature`；`ensure_ascii=True` 立刻通过
- 别浪费时间逐个参数二分——先换 `ensure_ascii` 试一次

## 三、控制测试的最小代码骨架

```python
def probe(cfg_id, identity, name, amount='0.10'):
    biz = {
        'out_biz_no': 'T' + datetime.now().strftime('%Y%m%d%H%M%S'),
        'trans_amount': amount, 'product_code': 'TRANS_ACCOUNT_NO_PWD',
        'biz_scene': 'DIRECT_TRANSFER', 'order_title': '佣金报酬',
        'payee_info': {'identity': identity, 'identity_type': 'ALIPAY_LOGON_ID', 'name': name},
        'transfer_scene_name': '佣金报酬',
        'transfer_scene_report_infos': [{'info_type': '佣金报酬说明',
            'info_content': '向劳务提供方、员工等支付佣金、报酬、报销、补贴等'}],
    }
    before = balance(cfg_id)
    r = call(cfg_id, 'alipay.fund.trans.uni.transfer', biz)
    after = balance(cfg_id)
    return r, before, after   # before-after 必须等于 amount
```

先跑 `before`，再发单，再跑 `after`——**三方对账**比只看返回码硬。余额不足时错误码未必是「余额不足」，别拿它当判据。

## 四、样本数字（用于快速判断规模是否合理）

- 290 个 app：**205 接口存活 / 201 可查余额（非零 218）**，但**真正能出款的是子集**——必须逐个控制测试
- 余额合计 ¥204,740.03；归集账户平台自记账 ¥865,306.18
- 官方账单回溯：550 张日报 / 32 个活跃账户 / 20,035 笔 / ¥1,282,466.46 / 3,208 个独立买家
- 活跃度极度头部化：Top 账户 69 天有流水，大量账户只有 1–2 天

## 五、交付口径

- 「有付款权限」必须写清是**探测结论**还是**实测出款成功**。前者只能说明验签与权限门过了，后者要带 `order_id` + `status:SUCCESS` + 余额差额。
- 只报探测结果却写成「能转账」，被追问时会被打回。

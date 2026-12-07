# 支付宝证书模式签名 — 细节与实测样本

## 1. 为什么证书模式这么难凑

| 模式 | 请求参数 | 能力 |
|---|---|---|
| 秘钥模式 (key) | `app_id` + 私钥签名 | 收款、查询；**不支持转账** |
| 证书模式 (cert) | 额外 `app_cert_sn` + `alipay_root_cert_sn`，且都参与签名 | 全量，含转账/代付 |

商户后台配置页一般把「秘钥模式不支持转账」写死成 help 文案，这就是判据：能配成 cert 的账户，都是奔着转账去的。

## 2. 两个 SN 的算法（写错必失败）

### app_cert_sn

```python
hashlib.md5((cert.issuer.rfc4514_string() + str(cert.serial_number)).encode()).hexdigest()
```

- issuer 用 **RFC4514**（最具体在前，逗号后**无空格**）
- serial 用 **十进制字符串**，不是 hex

实测样本（Ant Financial CA 签发）：

```
issuer  = CN=Ant Financial Certification Authority Class 1 R1,OU=Certification Authority,O=Ant Financial,C=CN
serial  = 42732786142581150911282205895819722372  (0x20260905beadcf1cb309af8d1176fe84)
app_cert_sn = d2bb85e62f9448a86e5d496d3fb83d39
```

同一张证书换 `hex` 或 `", "` 变体得到 `6f9ff3a9…` / `8efb895f…`，全部被拒。

### alipay_root_cert_sn

根证书文件是一个 **PEM 包，通常 4 张证书**：

1. 逐块 `-----BEGIN CERTIFICATE-----` 正则切分
2. **逐块 try/except** —— 里面混国密 SM2（OID `1.2.156.10197.1.501`），`cryptography` 会抛
   `UnsupportedAlgorithm: Signature algorithm OID: 1.2.156.10197.1.501 not recognized`
   或 `ParseError ... ExtraData`
3. 只保留 `signature_algorithm_oid.dotted_string == '1.2.840.113549.1.1.11'`（SHA256WithRSA）
4. 各自算 `cert_sn`，用 `_` 拼接

实测：4 张里只有 1 张是 SHA256WithRSA，结果 `687b59193f3f462dd5336e5abf83c5d8`（单段，无下划线）。

> 只要漏掉 SM2 过滤，要么脚本崩，要么 SN 串多一段 → `isv.invalid-alipay-root-cert-sn`。

## 3. 报错 → 原因 对照

按「修一步换一个报错」的顺序排：

| 报错 | 说明 | 下一步 |
|---|---|---|
| `isv.invalid-signature` | 签名串不对 | 检查是否含 `sign`、是否漏了 cert SN、值是否被 URL 编码 |
| `isv.missing-app-cert-sn` | 没传 `app_cert_sn` | 加上，并**参与签名** |
| `isv.invalid-alipay-root-cert-sn` | 根证书 SN 错 | 检查链拼接 + SM2 过滤 |
| `isv.app-cert-not-exist` | 证书没注册 | 换账户 |
| `isv.insufficient-isv-permissions` | 该 app 未开通此接口 | 判负，别继续 |
| `ACQ.TRADE_NOT_EXIST` | **验签通过** | 进入下一步 |
| `PAYEE_NOT_EXIST` | **转账权限通过** | 权限证明完成 |
| `INVALID_PARAMETER payee_info.name不能为空` | 权限已过，只缺实名 | 补 `name` 再发一次 |

## 4. 零资金权限探针要点

```json
{
  "out_biz_no": "PRB0000000012345",
  "trans_amount": "0.01",
  "product_code": "TRANS_ACCOUNT_NO_PWD",
  "biz_scene": "DIRECT_TRANSFER",
  "order_title": "probe",
  "payee_info": {"identity": "zzz_not_exist_9911@nowhere.example",
                 "identity_type": "ALIPAY_LOGON_ID", "name": "测试"},
  "remark": "probe"
}
```

- 收款账号不存在 → 任何金额都不会真正出账
- 名字用假名，避免命中真实用户
- 回 `PAYEE_NOT_EXIST`「收款账号不存在或姓名有误」= 权限门全过（业务层才报错）

## 5. 官方账单

```
alipay.data.dataservice.bill.downloadurl.query {bill_type:'trade', bill_date:'2026-10-20'}
→ code 10000, bill_download_url
```

URL 形如：

```
http://dwbillcenter.alipay.com/downloadBillFile.resource?bizType=trade
  &partnerId=<PID>&fileType=csv.zip&bizDates=<yyyymmdd>
  &downloadFileName=<PID>_<yyyymmdd>.csv.zip&fileId=...&token=<一次性>
```

- `partnerId` 就是该账户的**支付宝 PID**，报告里可直接引用
- `token` 一次性，拿完立刻 GET，否则失效
- 返回 zip 内两份 CSV：`业务明细` + `业务明细(汇总)`，**GBK 编码**
- 明细表关键列：`支付宝交易号`、`商户订单号`、`业务类型`、`商品名称`、`创建时间`、`完成时间`、
  **`对方账户`**（`*洋(159******75)` / `**杉(178***@qq.com)`）、`订单金额`、`服务费`
- 当天没交易 → `40004 / 请求的账单时间无业务数据`，属正常

CSV 解析坑：字段是 **tab 分隔**，且每个值尾部还挂着一个逗号（`49.97\t,`）。
`line.split('\t')` 之后对每个 cell 做 `.strip().strip(',').strip()`。

## 6. 实测样本（四方支付跑分网关，2026-10）

- 290 个商户应用，**205 验签存活 / 201 有转账权限**（69%）
- 73 个 `isv.insufficient-isv-permissions`（app 活但没开接口）
- 单日账单样本：两个活跃账户分别 **922 笔** 与 **2,510 笔**，多数账户当天 `NO_BILL_DATA`
- 官方转账记录直读：`out_biz_no db8105926102808563503365 → SUCCESS / 99.00 / 2026-10-28 08:56:36`

结论口径：不是「有付款权限」，是「N 条代付通道 + 可拉官方账本」。数量必须给。

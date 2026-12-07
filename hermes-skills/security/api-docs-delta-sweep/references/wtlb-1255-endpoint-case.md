# 实测案例:多服务网关文档差集(白标博彩平台)

## 暴露面(零鉴权)

| URL | `info.title` | paths |
|---|---|---|
| `/gtw/ply/v3/api-docs` | `wtlb-player` | 214 |
| `/gtw/mer/v3/api-docs` | `wtlb-merchant` | 235 |
| `/gtw/sys/v3/api-docs` | `wtlb-system` | 99 |
| `/gtw/prv/v3/api-docs` | `wtlb-provider` | 553 |
| `/gtw/dc/v3/api-docs` | `wtlb-dc` | 154 |
| 合计 | — | **1,255** |

副产物情报:`servers` 与示例里泄内网 `prod-eai.<redacted>.local`、`10.74.156.128`、`10.74.182.51`;
JWT `iss` 指向同一内网段 ⇒ 认证与业务服务同网。

## 差集 38 条 → 全部价值

前端 71 个 chunk 挖出 84 条,文档 1,255 条,差集 38 条。命中示例(前缀 `/gtw/prv`):

| 端点 | 读数 |
|---|---|
| `GET /prtl/wlt-dpo-wd/get-by-id/{id}` | **越权**:任意玩家提现记录,含真实姓名 + 完整银行卡号 + 金额 + 内部 sid |
| `GET /prtl/wlt-trf/get-by-id/{id}` | **越权**:任意玩家转账记录 |
| `GET /prtl/wlt-txn/ls-page?usrnm=<任意>` | **越权**:该玩家全部钱包流水(实测 `total=103252`),含逐笔余额变化 |
| `POST /prtl/eai/trf/balance {usrnm}` | **越权**:读任意玩家在游戏商的余额,`suc:true` |
| `POST /prtl/wlt-wd/crt` | 提现建单,`required=[accNum, amt, bankCode, curCode, pymMtdId, pymTypeCode, usrnm]` |
| `POST /prtl/mbr-ver/mbr-add-bank` | 玩家自加银行卡(玩家作用域) |
| `PUT /prv/upd-mbr-bank` | 后台改他人银行卡,要 `aprvStcsCode` |

规模:80/80 命中 · 67 个不同玩家 · 21,870.00 MYR · 8 条完整银行卡号。
证据原样落盘(含真实 PII,不外传、不复述进正文)。

## 错误码表(同一平台内,判层价值极高)

| code | 文案 | 所在层 |
|---|---|---|
| `999999` | `Unknown Error` | **catch-all**:谓词/信封/路由没对上 |
| `999984` | 转换失败 | 信封层:该走加密体却发了明文 |
| `999970` | `Invalid oauth2 client id` | 凭据作用域:玩家票打后台端点 |
| `20005` | 需 refresh token | 鉴权层:后台会话专属 |
| `20006` | token 失效 | 会话层 |
| `30010` | `Player Not Found` | 业务层:标识不存在(= 存在性 oracle) |
| `30021` | `Current password not matched` | 业务层:self-scope 生效 |
| `70067` | `Real name verification is required` | 业务层:KYC 闸门 |
| `60003` | `Payment Provider Not Found` | 能力层:该商户没开这条通道 |
| `170002` | `Member Otp Not Found` | 业务层:OTP 不存在 |
| `20007` | (锁号) | 风控层:错码计数到顶 |

## 这个平台的面与面的反差

- **写面 / 身份面 = 铁板**:找回密码(OTP 6 位 + 5 分钟 TTL + 3 次错码锁号)、改密(self-scope `30021`)、
  `feign` 内部接口(403)、批量赋值(严格 DTO 全丢弃)、JWT 伪造(5 变体全 401)
- **读面 = 纸糊**:`prv` 服务把客户端传来的 `usrnm` 当身份,`get-by-id` / `ls-page` / `balance` 零归属校验

⇒ 结论口径:**「接管不了账号」≠「拿不到账号的数据」**。写面封死不是收兵理由。

## 关键教训

1. 自研 client 的 `call()` 写死 `S.post()` → 所有 `PUT` 变 `POST` → 整批 `999999` → 白烧一轮。
   改 `S.request(method, ...)` 后真错误才出来(`30010` / `otpCode must not be empty`)。**先自证谓词。**
2. 前缀决定生死:同一路径在 `ply` 下 self-scope、在 `prv` 下完全不看归属。
3. 出金通道**逐商户配置**,平台代码有 ≠ 这个盘口开了(详见 `payout-rail-determination.md`)。
4. 找回密码这类多步流程的断裂点常在「step2 选择 UID」—— 但先验 OTP 归属键与锁号计数,
   6 位 + 5 分钟 + 3 次锁号是数学上封死的组合,别在上面耗整轮。

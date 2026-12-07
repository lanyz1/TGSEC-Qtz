# 2026-11 同心聊/智康心语 bootstrap 实测

## 发现路径

同一个 Flutter 模板（`libapp.so`）分发两个产品（智康心语健康 App、同心聊 IM），二进制里都出现：

```
https://dns.google/resolve?name=dnstongxin.com&type=TXT
https://dns.alidns.com/resolve?name=dnstongxin.com&type=TXT
https://doh.pub/resolve?name=dnstongxin.com&type=TXT
https://doh.360.cn/resolve?name=dnstongxin.com&type=TXT
https://cloudflare-dns.com/dns-query?name=dnstongxin.com&type=TXT
```

`dnstongxin.com` 的 A 记录：`Status:3`（NXDOMAIN），但 TXT 有值。

## TXT 解码

```
Answer[0].data = "Z2J1d2tlLmVnbHN3LmNvbSxjaGF0LnRvbmd4aW5saWFvLmNvbQ=="
base64 -d → gbuwke.eglsw.com,chat.tongxinliao.com
```

## 三个域名并列（同一运营方）

| 域名 | 形态 | 证据 |
|---|---|---|
| `im.xinyuim.com` | OpenIM 网关 | `/api/auth/user_token` → userID is empty |
| `chat.tongxinliao.com` | OpenIM 网关 | 同上；根路径 `404 page not found` |
| `gbuwke.eglsw.com` | OpenIM 网关 + 业务接口 | `/account/login`、`/account/register/precheck`、`/account/captcha/slide/*` |

`/account/register/precheck` 带 phone → `slide captcha required`；带 account → `20033 RegisterMethodDisabled`（用户名注册关闭）。
`/account/captcha/slide/challenge`（scene=register/login）返回 320x160 背景 + 52x52 拼图 + pieceTop。
**每次挑战只能 verify 一次**（第二次回 `challenge expired`），所以滑块必须一次算准；`offset`/`distance`/`position`/`x`/`track` 各格式实测均回 `verify failed`，未定论。

## 错误码原文（可直接引用）

```
{"errCode":1001,"errMsg":"ArgsError","errDtl":"userID is empty: 1001 ArgsError"}
{"errCode":1002,"errMsg":"NoPermissionError","errDlt":"secret invalid: 1002 NoPermissionError"}
{"errCode":1001,"errMsg":"ArgsError","errDlt":"header must have token: 1001 ArgsError"}
{"errCode":1505,"errMsg":"TokenUnknownError","errDlt":": 1505 TokenUnknownError"}   ← 平台 JWT 打 IM
```

## 附带：官方群二维码

客服配置里的群二维码（从对象存储直拉）`zbarimg` 解码得：

```
io.openim.app/joinGroup/3688005187
```

即运营方在自建 IM 上的官方群；进群需要该 IM 的账号（OpenIM token 或短信注册），是「客服之外的第二个活人面」。

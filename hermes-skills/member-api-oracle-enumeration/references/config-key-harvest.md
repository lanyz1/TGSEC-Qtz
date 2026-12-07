# 按键取配置接口的收割清单

会员 App 几乎都有一类 `getConfigValueByKey(key)` 接口（客户端拿开关/客服/下载地址用）。实现不校验 key 白名单时，一张字典能把运营方的支付、存储、源站凭据全捞出来。

## 先找接口

- `/<prefix>/getConfigValueByKey`、`/getConfigValueByKeyNoLogin`（免登录变体，优先试）、`/getSetting`、`/config/get`、`/common/config`
- 从 bundle 里 grep `getConfigValueByKey|getSetting|configValue|config_key`，同时记下客户端实际用的 key 列表（往往只有 5~10 个，说明接口存在）
- 响应可能是明文 JSON，也可能是 `{"o":"<base64>"}` 信封（AES-ECB + 硬编码 key），先解包再判空

## 字典构造

`<base> × <suffix>`，约 1,500 条，10 线程 ≈ 40 秒：

```
base:   domain oss kefu pay merchant secret sms ali tencent qiniu jwt token admin login
        manage line api url host switch status open close money bank card real name id
        user customer vip level agent sale team group mission subsidy vote turntable
        download ios android h5 web site title logo kf service qq wechat telegram tg
suffix: "" _url _key _secret _id _switch _status _name _list _config _domain _host
        _token _code _api _path
```

可再加平台专属词（品牌名、域名前缀、App 名）+ `_key/_secret/_url/_id`。

## 判空与分级

只保留 `data` 非 null / 非空串 / 非空数组的键。典型命中分级：

| 键 | 价值 |
|---|---|
| `merchant_id` + `secret_key` | 支付网关商户凭据（签名/查单的钥匙，需另找网关地址） |
| `pay_domain` | **常直接是源站 IP**：直连同 SPA 指纹即源站，PTR 反查云厂商/区域 |
| `oss_url` / `*_bucket` | 对象存储自定义域/桶名 |
| `recharge_switch` / `withdraw_switch` / `vip_switch` | 平台是否停收（`0` = 所有 POST 业务回「暂无可用线路」） |
| `kefu_url` / `download_url` / `invite_url` / `ios_download_url` | 新域名、客服 SaaS、落地页、兄弟 App 下载域 |

## 落地用法

1. `pay_domain` 直连：`curl -s -D - http://<ip>/`，与 CDN 前端同 `ETag`/`Last-Modified`/标题 = 源站；再 nmap 全端口（本案仅 80）。
2. 源站上把 CDN 侧的所有应用层判定复验一遍（登录门、线路门、403 面）——**不要假设源站更松**，本案完全一致。
3. `secret_key` 别急着当 JWT secret：先试离线签名（hashcat -m 16500，CPU 可跑），再试 AES 解包；两者都失败就归为支付商户密钥。
4. 开关类键是状态 oracle：`recharge_switch=0` + 支付通道 `state=0` ⇒ 平台停收，POST 业务全断；这时别把「暂无可用线路」当成鉴权失败去绕。

## 坑

- **`sys_config` 与业务配置是两张表**：客户端 `getConfigValueByKey` 读的是业务 `t_config`；若依自带的 `sys.*` 键走 `/system/config/configKey/{key}`，需要权限，不在同一接口上。
- **免登录变体与带 token 变体可能不是同一张表**：两个都扫，结果取并集。
- **别把 1,500 个键的扫描打成 1,500 次串行**：单请求 0.3~0.7s，串行 15 分钟；10 线程是甜点（再高会被 CDN 限速）。
- **命中后立刻落盘 `config_hits.json`**：这些键随运营方改动，且会话/凭据随时轮换。

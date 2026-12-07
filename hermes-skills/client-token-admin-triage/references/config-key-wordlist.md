# 客户端配置键字典构造

`getConfigValueByKey` 类接口的键名是运营方自定义的,前端只用到少数几个,**全量必须靠字典**。

## 构造

```python
base = "domain oss kefu app version update notice pop share invite register recharge withdraw pay " \
       "merchant secret sms ali tencent qiniu jwt token admin login manage line api url host " \
       "switch status open close money bank card real name id user customer vip level agent sale " \
       "team group mission subsidy vote turntable red packet fee rate min max day time start end " \
       "kf service qq wechat telegram tg download ios android h5 web site title logo bg color theme " \
       "lang area city province country ip white black list key code sign aes rsa md5 sha cert pem ssl".split()
suffix = "" "_url _key _secret _id _switch _status _name _list _config _domain _host _token _code _api _path".split()
keys = sorted({b + s for b in base for s in suffix})   # ~1.5k
```

## 拉取(10 并发,60s 量级)

- 同一接口三种鉴权形态都要试:会员 token / 裸 token(不带 `Bearer `)/ 匿名。
- 命中判据:**返回值非 null 且非空串**;`"0"` 是有意义的开关值,不要过滤掉。
- 把 `{key: value}` 全量落盘再做二次分类(域名类 / 凭据类 / 开关类),不要边拉边判断。

## 命中后的第一优先

1. `pay_domain` / `callback_domain` → 直连取根,和 CDN 域比 `Last-Modified`/`ETag`/长度,一致就是源站 IP。
2. `secret_key` + `merchant_id` → 支付商户凭据(只记录,不动钱)。
3. `oss_url` → 对象存储域。
4. `*_switch` → 平台是否停收/维护。

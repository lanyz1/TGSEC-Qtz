# Woodyapp / 爱交易 端点表

Session: land on `/links/<hex>` first; send the PHP session cookie on every ajax call.

| Path | Method / body | Auth | Behavior |
|---|---|---|---|
| `/ajax/getgoodlistjson` | GET `cateid=&userid=` | landing cookie | JSON array; `kucun` = unsold count; empty cate `[]` |
| `/ajax/selectcard` | GET/POST `goods_id=` | cookie | `goods_id` required. `goodid` → 不存在该商品. `card_order=0` → 此商品不能选号 |
| `/ajax/getdiscount` | GET `goodid=&quantity=` | cookie | coupon math |
| `/ajax/getrate` | GET `userid=&cateid=&goodid=&channelid=` | cookie | rate |
| `/ajax/checkpwdforbuy` | GET `goods_id=` | cookie | buy-password page when `is_pwdforbuy=1` |
| `/index/order/dumpCards` | GET `trade_no=` | cookie + paid order | plaintext cards; else 不存在该订单 |
| `/checkgoods` | GET/POST | checkout token | 非法请求 without token |
| `/index/plugin/complaintCard` | GET `trade_no=` | none | 订单不存在 vs order payload; no cooldown |
| `/index/Order/getLastOrder` | GET | guest | `{msg:"not found"}` unless a recent guest order exists |
| `/orderquery` | GET `orderid=&querytype=&chkcode=` | click-captcha | querytype 2 = order id (16–21 chars), 3 = contact |
| `/admin` | GET | Entrance | JSON `登录超时，请重新登录!` = renamed admin path |
| `/login` `/merchant` | GET | — | 用户登录 (merchant panel), not platform admin |
| `/liebiao/<code>` | GET | — | often 500 `app\common\model\User->user`; ThinkPHP version in footer |
| `/?s=captcha` | GET | — | PNG captcha; PATH_INFO `invokefunction` usually nginx 404 |

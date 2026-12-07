# 兄弟 IM / App 后端

主站 `get_setting` 的 `service_android_url` / `android_url1` 指向同一运营方的 IM/聊天 App 时，按下面顺序开。

## 1. 先拿包，再 blutter

- APK 里通常是 `lib/arm64-v8a/libapp.so` + `libflutter.so`。
- blutter 要一个目录同时放两个 so：

  ```bash
  mkdir -p im_blutter && cp libapp.so im_blutter/libapp.so
  unzip -p app.apk lib/arm64-v8a/libflutter.so > im_blutter/libflutter.so
  python3 /opt/blutter/blutter.py im_blutter im_blutter_out
  ```

- `Analysis error ... handleOptionalNamedParameters` 不致命，仍会产出 `pp.txt` / `objs.txt` / `asm/`。
- 快情报：`grep -ao 'String: "[^"]*"' pp.txt | grep -iE 'http|api|\.com|\.top|\.xyz|\.cc|\.vip|domain|baseUrl'`；包名/类名看 `asm/<package>/...`。
- 不要只 `strings libapp.so`：Dart 快照里的 URL 常被拆成多段，`pp.txt` 的对象池更全。

## 2. 自研 Go IM 的 `/v1` 指纹

不是 OpenIM 时，常见一套自研 Go API：

- `GET /v1/config/all`、`/v1/common/appconfig` 未授权 200，给 `register_mode`、`register_captcha_on`、`wallet_on`、`withdraw_on`、`customer_service_url`。
- `GET /health` 回 `{"db":"up","redis":"up","status":"up"}`。
- `POST /v1/user/login` 字段 `username`；`POST /v1/user/register` 字段 `zone`（区号）+ `code`；`country_code` 不认。
- `POST /v1/user/sms/registercode` 可能回“发送短信验证码失败” → 注册路死；`/v1/admin/*`、`/v1/console/*`、`/v1/manage/*` 全 404。
- 拿到 token 后再测 `/v1/wallet/txpwd/*`、`/v1/group/*`、`/v1/conversation/*`。

## 3. 对象存储

- Dart 字符串里的 `*.s3.*.amazonaws.com` / `*cos.*.myqcloud.com` 是运营方 CDN。
- 先试 `?list-type=2`、`/logo.png`、`/config.json`、`/app.apk`；常见结果是 logo 公共读、桶不可列、APK 403。
- 不要因为桶名出现就判定“有备份/可写”；先实测 list/PUT。

## 4. 止损

- 短信通道坏 + 无 admin 面 + 与主站不共享账号 → 这条线对主站 DB 没帮助，记“独立 live 后端”后换面。
- 不要用主站的手机号/密码去猜 IM 账号；先看 `/v1/user/login` 是否同一套用户表（错误文案/注册结果）。

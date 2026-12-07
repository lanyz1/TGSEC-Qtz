# Auth contract probes (exact shapes)

All requests are `POST` with `Content-Type: application/json` against `/appai/...`.

## Profile read

```json
POST /appai/member/getUserInfo
{"token":"<token>"}
```

Response carries `info.userid`, `info.uid`, `info.username`, `info.phone`, `info.mail`, `info.is_verified`, `info.grade`, `info.is_realname`, `info.front_pic_idCard`.

## Identifier matrix

```json
POST /appai/member/login
{"username":"<value>","password":"Zz_wrong_9xQ"}
```

- `<value>` = phone → `密码错误` (exists, matched by username)
- `<value>` = uid → `用户不存在` (uid is not an auth column)
- `<value>` = userid → `用户不存在`
- `<value>` = mail → `用户不存在`
- short numeric username (`1`, `123456789`) → `密码错误` (test/operator account)

Success: `{"code":1,"token":"...","success":true,"msg":"登录成功"}`.

## Invite-code oracle

```json
POST /appai/member/register
{"phone":"<fresh>","password":"Abc123456","re_password":"Abc123456",
 "recommend":"<candidate>","realname":"测试","identity_id":"<checksum-valid 18-digit>"}
```

- Valid → `{"code":1,"success":true,"msg":"注册成功"}`
- Invalid → `{"code":0,"success":true,"msg":"邀请码[x]无效"}`
- The invite column is the uid returned by the profile read.

## Team read and username filter

```json
POST /appai/taran/myTeam
{"token":"<token>","page":1,"limit":100}
```

```json
POST /appai/taran/myTeam
{"token":"<token>","username":"%1%"}
```

Response: `data.direct_1|direct_2|direct_3`, each `{ratio, list[], data_count, effective_count, page, total_page}`; list items carry `team` (userid), `username`, `phone`, `realname`, `reg_time`, `is_verified`.

`username` behaves as a LIKE bounded by your own team — counts never exceed the team size.

## Team summary

```json
POST /appai/taran/myTeamInfo
{"token":"<token>"}
```

Returns `total_reg`, `total_active`, `total_realname`, `today_reg`, `month_reg`.

## Timing

25 threads with a per-request rotating `True-Client-IP` header: ~10k logins per 5–8 min. A static header value trips per-IP throttles; vary it every request.

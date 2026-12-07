# Go/proto 会员 API 错误码阶梯（实测）

按出现顺序排列；每一条都直接给出下一步动作。

| reason / message | 含义 | 下一步 |
|---|---|---|
| `CODEC` + `body unmarshal proto: invalid value for string field X: 0` | 字段 X 类型必须是 string | 把 X 改成字符串；错误信息直接暴露字段名 |
| `REGISTER_CONFIRM_PASSWORD_EMPTY` | 缺确认密码 | 加 `confirmPassword` |
| `CAPTCHA_EMPTY` / `请输入验证码` | 缺验证码 | 加 `code` + `uuid` |
| `CAPTCHA_ERROR` / `验证码错误` | 验证码 OCR 错 | 换新 captcha，纠错 `o/O→0, I/l→1, S→5, B→8, g→9, Z→2` |
| `CALLING_CODE_EMPTY` / `请选择区号` | 缺区号 | 加 `callingCodeId`（从 `/v1/calling-code` 取 id，不是 `86`） |
| `REGISTER_ACCOUNT_INVITE_CODE_ERROR` / `邀请码不存在` | 验证码已过，缺有效邀请码 | 试 `100001`、`888888`、`666666`、`123456`、`111111`、`100000` |
| `REGISTER_ACCOUNT_ALREADY_EXITS`（原文拼写） | 手机号已注册 | 说明上一轮注册已成功，直接解 200 响应里的 token |
| `LOGIN_PASSWORD_ERROR` / `请输入正确的登陆密码` | 账号存在、密码错 | 可做手机号存在性 oracle；不要用它爆破 |
| `PARSING_PHONE_NUMBER_ERROR` | 账号不是有效手机号 | 换手机号格式，别试 `admin`/`test` |
| `LOGIN_RATE_LIMITED` + `metadata.retryAfter` | 按账号/IP 限频（≈900s） | 停，换路径（注册 token 更直接） |
| `USER_AVATAR_FILE_INVALID` | 头像只收 base64 图片 | 不收 multipart、不收 URL，SSRF 走不通 |
| `LOGIN_ACCOUNT_EMPTY` | 缺登录账号字段 | 加 `username`；`callingCodeId` 只在带 `phone` 时被读取 |

## 注册字段完整形态（Go/proto）

```json
{
  "username": "186xxxxxxxx",
  "phone": "186xxxxxxxx",
  "password": "abc123456",
  "confirmPassword": "abc123456",
  "callingCodeId": "1",
  "code": "<ocr>",
  "uuid": "<captcha uuid>",
  "inviteCode": "100001"
}
```

- 注册 200 的 `data` 解码后是 `{"expire":...,"expireTime":...,"token":"eyJ..."}`，token 直接可用。
- 用同一个手机号再注册一次返回 `REGISTER_ACCOUNT_ALREADY_EXITS`，就是账号已落库的确认。

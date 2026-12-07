# 登录面墙分诊 · 2026-10 实测样本

目标类型：国产「APK 打包分发后台」（React SPA + Go 后端），入口 `gojghtml.<provider>`。

## WAF 弱口令拦截

- 触发：`{"username":"admin","password":"admin",...}` → **403**，title「网站防火墙」，
  正文 `您的登录所使用的密码为弱密码，已被管理员拦截`；提示里写「全局设置中关闭弱密码拦截」。
- 强口令 `Zz@2026#Test` → `{"code":401,"msg":"用户名或密码错误"}`（链路通，WAF 只拦弱口令）。

## 绕过尝试结果表

| 尝试 | 结果 |
|---|---|
| JSON `\u0061dmin`（转义 admin） | WAF 403（WAF 解码后匹配） |
| 重复键，对象在前 + 明文弱口令在后 | WAF 403 |
| 重复键，数组在前 | WAF 403 |
| 重复键，数字在前 | WAF 403 |
| 全角 `ａdmin` | 过 WAF，回 401（应用不归一化） |
| 尾随/前导空格、`\t`、`\x00` | 过 WAF，回 401（应用不 trim） |
| 表单体 `application/x-www-form-urlencoded` | WAF 403 |
| 只带 `pwd`（弱口令） | 过 WAF，回 `400 参数错误`（应用只认 `password`） |
| 只带 `passwd`（弱口令） | WAF 403（WAF 也看这个键） |
| 额外字段 `x:"123456"` + 强 `password` | 过 WAF（WAF 只查 password/passwd） |
| 路径 `//login` `/./login` `%6cogin` `/login/` `login;.js` | 404 / 301 / 同 WAF |
| 登录 SQLi（`admin' or '1'='1` 等） | 多数被 WAF 拦；`admin'--`、`admin'#` 过 WAF 但回 401 |
| 空 `captcha_id` / 缺 captcha 字段 | `400 参数错误`（无验证码旁路） |
| 复用 `captcha_id` | 第二次「验证码错误」（一次性） |

## 时间侧信道样本（同一时段，每次新取码）

```
admin                [0.35, 0.31, (400 丢弃), 0.37]
nonexistentuser12345 [0.25, 0.22, 0.24, 0.23]
root                 [0.21, 0.22, 0.24, 0.22]   ← 不存在
```

结论：`admin` 存在；`root` 不存在。差值 ~100ms ≈ bcrypt cost。

## 图形码

- `GET /api/admin/captcha` → `{captcha_id: uuid, captcha_img: data:image/png;base64,...}`
- 4 位字母数字，ddddocr 单次命中约 1/3；失败回 `400 验证码错误`，重试即可。
- 校验在凭据之前：错码 400，对码错密 401。

## 判据小结

- 「WAF 页」≠「口令错」≠「账号锁」。
- 拿到可疑用户名后用短字典（本案 42 个品牌/年份/符号组合全阴），中不了立刻换面，
  不要扩到大字典——每次都带验证码，成本 ~1s/次。

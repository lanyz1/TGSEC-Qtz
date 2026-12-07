# 注册/验证码/上传门（无 token 时的上游）

## 症状
每次提交注册都 `{"code":0,"msg":"验证码错误"}`，即便 OCR 读出正确字符。

## 三段排查（按命中率）

### 1) 字段名错（最常见）
`chunks/pages-login-register.*.js` 搜 `form:{` / `captchaSrc` / `getYzm`：
```js
form:{phone:"",password:"",password1:"",realname:"",yzm:"",yzmid:(new Date).getTime(),cardno:"",share_code:""}
captchaSrc: function(){ return window.getSafeApiDomain()+"/captcha/"+this.form.yzmid }
getYzm: function(){ this.form.yzmid=(new Date).getTime()+""+100*Math.random() }
```
- 字段是 `yzm`，**不是 code**；必须同时带 `yzmid`，值与 `GET /captcha/{yzmid}` 完全一致
- `yzmid` 是**浮点字符串**（`179457888767240.1035`），不是纯整数
- `password1 / realname / cardno / share_code` 缺一报「请填写完整信息」
- 姓名/证件只做格式校验，假证能过（实名状态另外补）

### 2) 取图域 ≠ 提交域（第二常见）
```js
n = f.A.baseURLList[0] || window.__BASE_URL_LIST__[0]
fetch(n+"/api/index/ping")        // msg=="+PONG" 才用 n
else n = window.highDefenseApi    // 回落高防 IP:8088
window.getSafeApiDomain = () => n
```
CDN 域取图 + 高防域提交 = 两个 session store = 永远「验证码错误」。
**图与 POST 必须同域、同 `requests.Session`**。

### 3) 识别
`ddddocr` 直接吃带彩色干扰的 130×40 图：35 连测 0 命中。
人工/视觉路线：放大 5×，只读**深色**那 4 个字符（深绿/深青/深紫），浅色全是诱饵；
拿到后同一 `yzmid` 立刻提交，错了重新取图（一次性）。

## 错误语义
| msg | 含义 |
|---|---|
| 请填写完整信息 | 缺 realname/cardno/password1/share_code |
| 邀请码无效 | share_code 不在该盘用户表 |
| 访问太过频繁 | **全局限速**，换号段/换 XFF 都无效 |
| 验证码错误 | 见上三段 |

## 实名上传字段考古
`chunks/pages-mine-realName.*.js` 搜 `uni.uploadFile`：
```js
url: getSafeApiDomain()+"/api/user/authadd"
files:[{name:"sfzz_image",uri:...},{name:"sfzf_image",uri:...}]
formData:{token,site,realname,cardno,phone,country,address}
```
- 文件名 `sfzz_image`/`sfzf_image`，**不是 sfzz/sfzf**
- `realname` 必须与注册姓名一致，否则「姓名与注册姓名不一致」
- 只收 jpg/png + 图片魔数：纯 `FFD8FF` 头 + PHP 被「图片异常」拒；**真图尾部追加 PHP** 能过
- 存 `md5(内容).jpg` 于 `/uploads/{YYYYMMDD}/`，扩展名不可控
- 可读域是 `admin.<brand>.xyz`（`www` 域返回 SPA fallback 200 text/html，看着像 404）
- 执行面：`.php/.phtml/.php5/.PhP` 被白名单拦；`x.jpg/.php`→403；`%00`/`..%2f`→400/404；`.jpg` 原样 image/jpeg

结论：这条链只适合「文件落地 + 证件照直读」，不产出 RCE。真正的杠杆在登录后 PII 面。

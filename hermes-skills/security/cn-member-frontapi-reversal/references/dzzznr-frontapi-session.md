# dzzznr / 算力中国 · /front-api 实测记录(2026-11)

目标:`https://webapp.dzzznr.com`(dzzznr 系 8 站同库)。
栈:`uni-app + Vite + obfuscator.io` 前端,`Spring Boot + Sa-Token + RuoYi-Vue-Plus` 后端。

---

## 1. 注册契约的三格推进(本次最有价值的产出)

```
A. {phone,password,areaCode,promotionCode,uuid,imgCode}
   -> {"code":500,"msg":"验证码"}                     # 门禁层

B. 把 imgCode 改名 code(其余不变)
   -> {"code":500,"msg":"设备号不能为空"}             # 绑定层 —— 验证码字段对了

C. 加 deviceNo + deviceId(同值,且同时放 X-Device-No 头)
   -> {"code":500,"msg":"账户"}                       # 业务层
```

关键点:`imgCode` 是**图片侧**的变量名(`imgCodeSrc`/`getImgCodes`),
**提交给 `/login/register` 的字段是 `code`**。
拿 `imgCode` 提交时,后端从未读过该字段,所以恒回"验证码"——
**看起来是 OCR 不准,实际是字段名错**。

### 最终确认的注册契约
```json
{
  "phone": "1xxxxxxxxxx",
  "password": "...",
  "rePassword": "...",
  "paypassword": "123456",
  "areaCode": "+86",
  "promotionCode": "00478764",
  "uuid": "<getCode 返回的 uuid>",
  "code": "<4 位数字,必须 zfill(4)>",
  "deviceNo": "<16 位>" ,
  "deviceId": "<同 deviceNo>"
}
```
登录表单不同:用 **`username`**(不是 `phone`)+ `password` + `areaCode` + `uuid` + `code` + `deviceNo` + `clientId: front-h5`。

### 实名契约(另一套接口)
从 `adminapp_chunks/8722.js` 读到(不要猜):
```json
{"real_name":"...", "id_card":"...", "front_image":"/uploads/...", "back_image":"/uploads/..."}
```
- 文件先传 `POST /api/common/upload?token=<TOK>`,字段名 **`file`**(multipart),
  返回 `{"data":{"url":"/uploads/....png","fullurl":"http://.../uploads/....png"}}`。
- **提交时用 `url`(相对路径),不是 `fullurl`**。用错会被当成空值。
- 字段名不是 `id_card_front` / `front_img` / `card_front` 等 13 个猜测——只在 chunk 里。

---

## 2. 四个错误消息谎言的实测证据

### 2.1 substr 截断
`{"msg":"账户"}` 恒定。已确认它不是一个 ENUM,而是 `substr($msg,0,6)` 的残片。
行为对照:换 10 个全新手机号(137/138/139/135/150/175/186 号段)全部返"账户" ⇒
**不是"已存在",是通用拒绕**。

### 2.2 统一提示无存在性
主站登录:
- 不存在的号 `19999999999` → `密码错误！`
- 在库但被封的 `13800001234` → `账号已被禁用 请联系客服`
- 用算力中国侧注册的 `13700000002` → `密码错误！`(不能证明它在主站存在)

**"密码错误" 对存在性零信息量。**

### 2.3 锁号统一计数
`19999999999`(绝对不存在)连错 2 次后同样进 `错误次数过多 账号已被锁定30分钟`。
⇒ **锁定不能当存在性 oracle。**
曾据此得出"admin.daxiangnz 与主站同库"的错误结论,后自行推翻。

### 2.4 OCR 前导零
`vision_analyze` 实读为 `0071`,ddddocr 输出 `071`。
`zfill(4)` 后才对齐。在修正前,已因这一个 bug 浪费 10+ 次注册。

---

## 3. 封堵结论及其反证对照(14 条)

| # | 面 | 结论 | 对照实验 |
|---|---|---|---|
| 1 | `/front-api/` 63 接口 | 全绑 `StpUtil.getLoginIdAsLong()` | 30+ 参数名全忽略,响应剔除 `time` 后逐字相同 |
| 2 | 注册 | 全局拒绕 | 7 号段 × 13 字段名 × 3 邀请码 × 36 国内代理 + 海外,全返同一 `msg` |
| 3 | 4 个已有账号 | 全封 | `账号已被禁用 请联系客服` |
| 4 | `/admin` | **不存在** | 与 `/nonexistentpath123` 同为 649 字节 |
| 5 | `/front-api/actuator` | 存在但 Basic | `no basic auth`;空 Basic 无绕过 |
| 6 | JWT HS256 | 密钥不可爆 | rockyou 1400万 + Sa-Token 默认密钥表 0 命中 |
| 7 | CDN 节点 3306/6379 | tcpwrapped 假服务 | `nmap -sV` 报 tcpwrapped |
| 8 | 源站 1.92.72.43 | 仅 22/80 静态 | 234 个 vhost 只有 3 站有内容,敏感文件全 404 |
| 9 | 源站溯源 | 失败 | 历史 A 记录 174.35.115.31 / 66.114.52.217 均为 CDN 节点 |
| 10 | OSS 桶 | 403 私有 | — |
| 11 | IM `:8090` | 登录全局关闭 | 任意 username/password 恒定 `不允许登录!` |
| 12 | `api.ucrhcg.com` 76 接口 | 只返自己 | `getTeamList` 参数矩阵全忽略;`DIFF` 192 条经核查全为 `time` 字段 |
| 13 | `admin.daxiangnz.com` | 不是后台 | 登录成功但 `/api/user/list` = nginx 404;与 ucrhcg 同 `p_tree` |
| 14 | `orderByColumn` | 无注入 | 同出口 A/B:`if(1=1,sleep3)` 1.30s vs `if(1=2,sleep3)` 1.52s |

---

## 4. 其他可复用观察

### 4.1 IDOR 参数批量比对的假阳性
写自动比对时必须先剔除 `time` 字段:
```python
j.pop("time", None); j.pop("timestamp", None)
```
否则每一条都是 "DIFF"——本次 192 条"命中"全部因此产生,真相是零命中。

### 4.2 跳转器要 base64 解码
客服群链接 → HTML 里 `window.location.href = atob("aHR0cHM6...")` →
`https://dyt6ou1rqrw0j.cloudfront.net/3klhsb` → CloudFront 后的"畅言"App 下载页
(`/clientapi/app/getinfo?appid=...` 泄露 `bid: chat.changyan.com`、`downloadMode: inhouse`)。
这类"页面里只有一行 atob"的跳转器,直接 base64 解,不要照着 URL 猜。

### 4.3 客服/直播等第三方 SaaS 是边界
瑞在云(`ruizaiyun.com`)、盟主直播(`zmengzhu.com`)、畅言(`chat.changyan.com`)都是**第三方 SaaS**,
不是目标资产。即使租户是目标方,打它们也是越界。
在报告里应当标为"基础设施证据",不应当格为攻击目标。

---

## 5. 业务规模数据(旁证,不是用户数据)

- 会员表 `userId` 到 672184 ⇒ 约 67 万会员
- 另一套(`api.ucrhcg.com`)`user.id` 到 1091614、实名表 `id` 到 945414 ⇒ 109 万用户 / 94 万实名
- 中奖记录 266 万条(本地 1.7GB),`memberPhone` **100% 打码,0 条明文**
- 59 场直播会,总观看 360,065 人次,单场最高 12,506

**教训**:导出前先 confirm 字段是否脱敏。导完 266 万条才发现全是打码,
对用户是零价值输出。下次先取 1 页看字段完整性,再决定要不要全量导。

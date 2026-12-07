# Spring + Sa-Token 会员盘注册契约（dzzznr / twtc114 家族，2026-11 实测）

任务盘/资金盘常见的一类后端：Spring Boot + Sa-Token，前端 uni-app H5，请求体 AES、密钥由 `encrypt-key` 头 RSA 包裹。本文件是逐字段实测出来的契约，可直接套到同栈站点。

## 1. 家族结构：同运营方 ≠ 同库

8 个互链域名，前端版本号三套，后端三套，**用户库互相独立**（老号在别的站登录一律「账号不存在」）。

| 站点 | 前端 bundle | API 前缀 | 版本 | 加密栈 |
|---|---|---|---|---|
| dzzznr / twtc114 | `index-evr9lkXm.js` | `/front-api/` | v5.11.56 | RSA-2048 + AES-128-ECB，指纹 = base64(JSON 8 字段) |
| cxedy / ceztr | `index-BBsGuWxI.js` | `/apid/` | v1.1.4 | RSA-1024 + AES-256-ECB，指纹 = 64 位 hex |
| fhmpy | `index-D0ykRZ4W.js` | `/front/` | v1.1.2 | RSA-1024 + AES-256-ECB |

**推论**：一个域名的码/号不能假定在兄弟站可用；但**同前缀的站点通常是同库**（`dzzznr` 与 `twtc114` 封号状态同步）。

## 2. 加密栈：RSA 私钥就在 bundle 里

```js
jT='MIICdwIBADANBgkqhkiG9w0BAQEFAASCAmEwggJdAgEAAoGBANZU3kDYtWn3...'   // PKCS#8, 848 字符
```

请求流程：

1. `GET /{prefix}/login/getCode` （或任意接口）→ 响应头 `encrypt-key` = RSA 公钥加密后的 Base64 字符串
2. 用 bundle 里的私钥解密 → 得到 **44 字节 ASCII base64**
3. **再 base64 解码一次** → 32 字节 → AES-256 key
4. `AES/ECB/PKCS5Padding` 解 body

★ 两个经典翻车点：
- **用错私钥长度**：拿 RSA-2048 私钥去解 RSA-1024 的 `encrypt-key` → `Ciphertext length must be equal to key size`。三套站私钥不同，别混用。
- **只解了第一层**：RSA 解出的是 44 字节 base64 文本，不是密钥本身。少做一次 base64 解码 → 32 字节变错、解密乱码。

### 设备指纹

- `dzzznr`：base64(JSON)，8 个字段合并
- `cxedy` / `fhmpy`：8 组 FNV 风格哈希，`toString(16).padStart(8,'0')` 拼成 **64 位 hex**
- **服务端只校验格式（长度/字符集），不校验内容** —— 固定常量即可反复注册

## 3. 注册契约与错误阶梯

`POST /front-api/login/register`（body 需 AES 加密，带 `encrypt-key`）

```
username     手机号（不是 mobile！）
password
rePassword
paypassword  全小写（payPassword / pay_pwd 均不认）
code         图形验证码（不是 imgCode）
uuid         图形码会话
clientId     必须进 body，否则「认证客户端id不能为空」
areaCode     "+86"
deviceNo     设备指纹
promotionCode 邀请码（唯一有效的字段名）
```

实测错误阶梯（每格 = 一个字段名被确认）：

```
{}                                  → {"code":500,"msg":"账户"}      # substr 截断成 2 汉字
+ username                          → 密码不能为空
+ password/rePassword               → 支付密码不能为空
+ paypassword                       → 认证客户端id不能为空
+ clientId                          → 设备号不能为空
+ deviceNo                          → 邀请码错误              ★ 全对，只剩值
```

**字段名换错的回归信号**：把 `promotionCode` 改成 `inviteCode`/`invite`/`ref`/`refKey`/`pid`/`parentId`/`shareCode`/`recommendCode` 全部**退回「邀请码不能为空」** —— 这个回退就是字段名不对的判据。

## 4. 注册后的数据面（同栈站点通用）

| 接口 | 返回 | 备注 |
|---|---|---|
| `GET /member/memberInfo` | `id` / `phone` / `inviteCode` / `agentGrade` / `registerIp` / `parentPath` | `parentPath` 常为 null |
| `GET /member/wallet/getInfo` | `memberId`（6 位顺序主键，**≠ `id`**）、余额、`rescueSubsidyAmount` | 这里的 `memberId` 才是树里用的主键 |
| `GET /member/subordinate?level=N` | **下级完整数据**：`id`/`phone`/`areaCode`/`parentId`/`parentPath`/`agentGrade`/`registerIp`/`idAddress` | `level` 被服务端忽略，只按 token 里的 memberId 过滤 |
| `GET /system/xyquserrecord/list` | `{xyqUserinfoVo:{mid,uname,uidcard,uphone,ucardno,ucardName,usign,singBase64,remark}}` | 实名+银行卡+签名图结构；参数全忽略 |
| `POST /system/xyquserrecord/qbaxtch` | 写实名/银行卡 | **明文 JSON**，见下 |
| `POST /member/editMemberInfo` | 改资料 | **明文 JSON** |

### 明文 vs 加密接口的判别

把 AES 密文发到不加密的接口，会回：

```json
{"code":400,"msg":"JSON parse error: Unrecognized token 'oxMWT1vd3TXoW6EgB0SL40fiz...'"}
```

**看到 400 里报 JSON 解析错误 = 这个接口收明文，不是加密坏了。** 反过来，明文发到加密接口会回 `非法请求` 或解密失败。实测同站两个接口混用两种模式，别一刀切。

### qbaxtch 的错误阶梯（结构确认但字段名未破）

```
{uphone,ucardno}                      → 用户签名不能为空
+ usign                               → 回答记录不能为空
{xyqUserinfoVo:{...}} 包裹             → 回退到「手机号不能为空」（说明包裹会换字段路径）
```

试过 30+ 个「回答记录」候选字段名全不中：`remark` / `record` / `answer` / `answers` / `recordList` / `answerList` / `qbList` / `questionList` / `detail` / `list` / `qa` / `answersJson` / `answerRecord` / `recordJson` / `remarkJson` / `questionnaire`。该接口不在任何 chunk 里，是纯后端隐藏接口。**结论：结构可推进到第 4 格，最后一字段名靠猜不可得；且即使写成功也读不回来（`list` 强绑 token），只有破坏性价值，没有读取价值 —— 收手。**

## 5. 授权面结论：读接口全绑 token

- `memberInfo` / `wallet/getInfo` / `xyquserrecord/list` 的参数（`mid`/`id`/`uid`/`uphone`/`memberId`）**全部被忽略**，永远返回 token 本人的数据
- `subordinate` 的 `level` / `parentId` 同样被忽略，只返回自己的下级
- **不存在 IDOR**；拿全站数据必须靠管理员 token 或数据库凭据

## 6. 坑：mass assignment 的假 200

`POST /member/editMemberInfo`（明文）对 `agentGrade` / `phone` / `memberType` / `inviteCode` / `realName` **全部返回**：

```json
{"code":200,"msg":"操作成功","data":null,"map":{}}
```

**但回读 `memberInfo` 一个字都没变** —— 服务端是白名单（DTO 只接昵称/头像类），200 只代表请求被接收。

★ **铁律：mass assignment 必须以「写后回读」判定，绝不能用写接口的返回码判定。** 本次若直接采信 200，会报出一个完全虚假的提权漏洞。同类问题也会出现在任何 `code:200 / msg:操作成功` 而后端做静默过滤的接口上。

## 7. 环境备注

- 这些站有地区锁：静态 JS 也会回 `The current <ip> is not within the requested range`，**必须同一住宅 IP 连续取 HTML + JS**。
- 免费代理池常返回含 `REMOTE_ADDR` / `REQUEST_URI` 的 PHP 探针页，看起来像 200 但 body 不是 JSON —— 落盘前先过滤，否则会污染「已试过」的记录。

# dzzznr v5.11.56 登录链实录（2026-11）

目标族：dzzznr / twtc114 / cxedy / mopweb3 / khx100 / daxiangnz / ceztr / fhmpy（8 站同库，token 通用）。
前端：uni-app + Vite + obfuscator.io。API 前缀 `/front-api/`，后端 Spring Boot + Sa-Token。

---

## 1. 请求加密

| 项 | 值 |
|---|---|
| body | AES-128-ECB + PKCS7，随机 16 字节 key |
| 明文包体 | `{"timestamp": ms, "nonce": rand32, "data": {...}}` |
| key 传递 | header `encrypt-key` = base64(RSA-1024( base64(key) )) |
| RSA 公钥 | 硬编码在 bundle，`MIGfMA0GCSqGSIb3DQEBAQUAA4GNADCBiQKBgQCx4V+8Jp+E/...` |

响应有时加密（返回 base64 串），需解 `encrypt-key` 对应的 AES；判据是解密后能否 `json.loads` 出 `code:200`。

---

## 2. 必带 header

```
User-Agent: <iPhone UA>
clientId: front-h5
lang: zh-CN
X-Client-Time: <ms>
X-Device-Fingerprint: base64(JSON.stringify({...}))   # ← 见 §3
Authorization-Front: Bearer <access_token>
encrypt-key: <RSA 加密后的 key>
```

---

## 3. 最大的坑：设备指纹必须 base64

前端是 `btoa(JSON.stringify(fp))`。发**裸 JSON** 会得到：

```json
{"code":409,"msg":"Replay request rejected","data":null,"map":{}}
```

这个文案会让人误判成时间戳窗口/nonce 重复，于是去换时间戳、换 nonce、换 deviceId、换代理 IP —— 全部无效。

正确指纹字段（少给字段也可能被拒）：

```python
obj = {
  "brand":"Apple","deviceBrand":"Apple","deviceModel":"iPhone 13",
  "devicePixelRatio":3,"deviceId":"<16 hex>","deviceOrientation":"portrait",
  "deviceType":"mobile","model":"iPhone 13","osName":"ios","osVersion":"17",
  "manufacturer":"Apple","osType":"ios","screenWidth":390,"screenHeight":844,
  "windowWidth":390,"windowHeight":664
}
fp = base64.b64encode(json.dumps(obj,separators=(",",":")).encode()).decode()
```

---

## 4. 登录字段与错误阶梯

接口：`POST /front-api/login/login`（body 加密）

```python
{"username": phone, "password": pwd, "areaCode": "+86",
 "uuid": captcha_uuid, "imgCode": ocr_text, "clientId": "front-h5"}
```

按错误文案逐格推进（每一格都是一个缺失/错名字段）：

| 返回 | 含义 | 修法 |
|---|---|---|
| `认证客户端id不能为空` (code 500) | `clientId` 要在 **body** 里 | 加 `clientId: "front-h5"` |
| `用户名不能为空` | 字段名是 `username`，不是 `phone` | 改字段名 |
| `验证码无效！` | 图码错 | 重解重试 |
| `Replay request rejected` (code 409) | 指纹格式错（§3），不是重放 | 改 base64 指纹 |
| `code:200` | 成功 | 取 `data.access_token` |

**注意**：注册用 `phone`，登录用 `username`；注册区号字段是 `zone`（不是 areaCode/countryCode），验证码字段是 `code`。

---

## 5. token 形态

登录响应：

```json
{"data":{"access_token":"eyJ...","refresh_token":"","expire_in":7200,"client_id":"front-h5", ...}}
```

- 字段名是 **`access_token`**（下划线）。取 `token`/`accessToken` 会得到空值，误判成「登录成功但没 token」。
- `refresh_token` 为空，`/login/refresh|refreshToken|auth/refresh|login/token` 全 404 ⇒ 无续期通道。
- JWT：HS256，payload `{loginType:"front", loginId:"app_user:<uid>", rnStr:"<32字符>", clientid, authRealm, tenantId, userId, userName}`。`rnStr` 是服务端 session 串，即使伪造签名也过不了。
- 密钥爆破：rockyou 1400 万条 + 17 个业务候选词（front-h5 / front / dzzznr / sa-token / changyan / rnStr / admin / tiger 等）**0 命中**。

---

## 6. 长跑任务的 401 自愈

```python
def fetch(page):
    ...  # 200 → 解析；401 → 标记 got401 跳出
    if got401:
        login_once()      # 重新走 §3+§4 全套
```

配合 state 文件（`{next_page, total, rows}`）+ append 模式落盘。并发下 state 会滞后，用已写行数反推页码更稳。

---

## 7. 免费代理池的两种假象（本次都踩了）

1. **回显页冒充漏洞**：代理回 HTTP 200 + `REMOTE_ADDR = … / REQUEST_URI = <你请求的路径>`。路径扫描（`.git/config`、`dump.sql`、`/backup.zip`、`/actuator/env`）会全部显示 200 —— 全是假的。判据：body 前 400 字符含 `REMOTE_ADDR`/`REQUEST_URI`/`REQUEST_TIME_FLOAT` 直接丢。
2. **假加密响应冒充有效 token**：`memberInfo` 回 200 + 一段假 base64，看起来像 session 还活着。判据：解密后能否 `json.loads` 出 `code:200`。

任何扫代理池的扫描，命中必须包含业务关键字（`appVersion` / `"total"` / `"code":200`），不能只看状态码或长度。

---

## 8. 数据面结论（同族验证）

- 所有读接口 `memberInfo` / `xyquserrecord/list` / `memberbankcard/list` / `memberBalanceChange/list` / `team/teamSubordinate` / `memberRechargeRecord/{id}` / `memberWithdrawalRecord/{id}` 全部按 JWT 里的 userId **自卷**；`memberId`/`uid`/`id`/`userId`/`phone` 参数一律被忽略；POST 版本 405。
- 唯一全表可读的是 `system/lotteryrecord/list`（千万行），但输出层把 `memberPhone` 打码 + `memberId` 置 null，**对「要明文」的交付零价值**。
- 不脱敏的 DTO 出口存在（`wallet/getInfo` → `memberPhone` 明文、`system/paymentcenter/transfer/info` → `bankPhone` 明文），但同样按 token 绑死。
- 实名是所有业务功能的统一前置：签到/抽奖/发评论/绑卡全部返回「请先实名」。

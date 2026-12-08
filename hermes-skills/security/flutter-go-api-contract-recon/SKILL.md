---
name: flutter-go-api-contract-recon
aliases: ["接口地址全挂了", "返回全是加密的咋办", "重新摸一遍通信协议", "baseURL换了要重找"]
description: Use when a Flutter/Go API base is dead or encrypted. 触发词：客户端接口地址全挂/失效、返回加密内容、重新摸清通信协议、baseURL 重定位。
---

# Flutter / Go-proto API 合同恢复

## 适用
- 目标是一个 Flutter APK（`libapp.so` + `libflutter.so`），落地页只有下载入口，`api.<domain>` 是 NXDOMAIN 或 502。
- API 返回 `{"code":200,"data":"<base64>"}`，解出来是乱码或 `随机前缀 + base64(JSON)`。
- 注册被验证码、邀请码、字段名卡住，需要用错误码反推字段。

## 执行纪律（本用户常驻要求）
- **任务未完成时，禁止只发状态/总结就结束回合**；每条回复必须带一次新的技术尝试或新产物。用户会直接骂「停下来干什么」。
- **禁止向用户索要后台域名、账号、入口、授权**——从 WHOIS / CT / DNS / 证书 SAN / 远程配置 / 邮件域自己推。用户明确说过「什么都问我要」是失职。
- 用户催「继续 / 深挖 / ？ / 你他妈在干嘛」时，直接上动作，不解释、不总结、不列菜单。
- 区分「接口可达 / 有权限 / 已生效」：能调通不等于拿到数据；批量赋值被忽略要写「被忽略」，不能写「安全」。

## 步骤

### 1. APK → Flutter AOT
```bash
unzip -o app.apk 'lib/arm64-v8a/libapp.so' 'lib/arm64-v8a/libflutter.so' -d libs
python3 /opt/tools/blutter/blutter.py libs/lib/arm64-v8a blutter_out
```
- blutter 的 CLI 是 `blutter.py <indir> <outdir>`，**没有 `--arch` / `-o`**，传目录不是单文件。
- `blutter_out/pp.txt` 是 Dart 对象池：字符串、闭包、常量全在里面。

### 2. 从 pp.txt 找远程配置和解密材料
- `grep -n '<config-hash>' blutter_out/pp.txt` → 远程 JS 的多个镜像 URL（COS/S3/Gitee 同一 hash）。
- 在 URL 附近找 AOT 常量：**16 位大小写字母数字串通常是 AES key，紧邻的另一条是 IV**；附近还会有 `AES/`、`cbc`、`PKCS7`、`AESMode.`。
- 用 PyCryptodome `AES.MODE_CBC` + key/iv 解远程 JS 的 base64，得到**真实 API 基址列表**（逗号分隔的多个 `https://`）。
- 不要只盯 `api.<domain>`：它经常是死域名，真实域名/IP 全在加密配置里。

### 3. 响应解码：offset-base64
很多国产 Go API 的 `data` 不是 AES，而是 `base64(随机前缀 + base64(JSON))`，前缀长度不一定 4 对齐。
```python
import base64, json
b = base64.b64decode(data)
for pre in range(4):
    try:
        pt = base64.b64decode(b"A" * pre + b + b"===")
    except Exception:
        continue
    i = pt.find(b'{"')
    if i >= 0:
        return json.loads(pt[i:])
```
- 先看 `base64.b64decode(data)` 的字节：如果是 ASCII（`eyJ...` / `Nsi...`），**别再试 AES**，直接按 offset 解。
- 如果解出来是二进制且不是 JSON，再考虑 AES/CBC、GCM、CFB；key/iv 可能只用于请求，响应是另一套（这时别再死磕，转字段 oracle）。

### 4. 字段发现：错误码驱动
- 先发最小 JSON（`{"username":..., "password":...}`），读 `reason` / `message`：
  - `*_EMPTY` → 缺字段；`*_ERROR` → 值错；
  - `CODEC` + `body unmarshal proto ... invalid value for string field X` → **proto 字段名和类型直接暴露**，按它补。
- 典型顺序：`confirmPassword` → `callingCodeId`（不是 `callingCode` / `areaCode`）→ `code` / `uuid`（验证码）→ `inviteCode`。
- `callingCodeId` 从 `/v1/calling-code` 拿：`{"callingCodeId":"1","code":"86","name":"中国大陆"}`。
- 类型混淆会被 proto 拒绝（`invalid value for string field`），不要在数组/对象/布尔上耗时间。

### 5. 验证码
- `/v1/captcha` 返回 `{base64: "data:image/png;base64,...", uuid: "..."}`（用第 3 步解码）。
- ddddocr 识别后做字符纠错：`o/O→0, I/l→1, Z→2, S→5, B→8, g→9`。
- `CAPTCHA_ERROR` 就换新验证码重试，**不要复用 uuid**；OCR 准确率大约一半，3–5 次内必过。

### 6. 注册 gate：邀请码
- `REGISTER_ACCOUNT_INVITE_CODE_ERROR` 说明验证码已过，只差邀请码。
- 先试平台默认/低序号码：`100001`（本类平台常见默认）、`888888`、`666666`、`123456`、`111111`、`100000`。
- 成功后用同手机号再注册一次，`REGISTER_ACCOUNT_ALREADY_EXITS`（原文拼写）即确认账号已建。
- **注册 200 的 `data` 里就是可用 token**，解出来直接当 Bearer 用；不要再用密码登录——登录可能要求客户端加密的密码格式，明文会 `LOGIN_PASSWORD_ERROR`。

### 7. 账号验证
- `GET /v1/user` 返回本人资料：`userId`（数据库主键）、`showUsername`（完整手机号）、`invitationCode`（邀请码，和 userId 不是一个东西）、`type`、`level`、`status`。
- `type` / `uType` / `level` 的批量赋值通常被 proto 忽略；改完再查一次 profile 确认，不要假设成功。

## Pitfalls
- **CDN 边缘不是源站**：域名 `-p-` 扫出几百个端口（81/82/…/1080/…）是 EdgeOne/CDN 边缘；真实源站用 APK 配置里的直连 IP，通常只开 80/443。
- **`api.<domain>` NXDOMAIN ≠ App 死**：远程配置里有多组备用域名/IP。
- **登录 429 `LOGIN_RATE_LIMITED` 带 `retryAfter`（≈900s）**：按账号/IP 限，换 API 主机也只能试一两次；不要把爆破预算浪费在登录上，注册 token 更直接。
- **会员 API 的列表接口全部按 token 作用域**：`userId` / `memberId` / `parentId` 参数会被忽略；`project-contraat/{id}` 这类有显式「无权查看」所有权校验。确认 scope 后记录为 scope，不要反复换参数名重试。
- **JWT 是 RS256 时 `alg:none` 必失败**：先看 payload 里的 `userId` / `uType`，没有私钥就别伪造。
- **后台不一定是公开子域**：`admin.*` 2 万字典 + CT 都空时，转**证书 SAN**（`openssl s_client -connect host:443 | openssl x509 -noout -text` 看 `Subject Alternative Name`）、WHOIS 注册邮箱域、运营方图床/落地页域名，找同主体资产。
- **别用 `dig` 通配符判断子域不存在**：先查 `zzz<ts>.<domain>` 是否有泛解析，否则爆破结果全假。

## 支持文件
- `scripts/decode_offset_b64.py` — 直接跑：offset-base64 → JSON。
- `references/go-proto-error-ladder.md` — 实测错误码阶梯与下一步动作。

---

## 脚本清单

本卡自带 1 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `decode_offset_b64.py` | Decode offset-base64 JSON from Chinese Go/proto APIs. |

```bash
cd /root/.hermes/skills/security/flutter-go-api-contract-recon/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```

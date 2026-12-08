---
name: passphrase-encrypted-api-triage
aliases: ["接口返回全是Salted开头", "每个包都是密文看不懂", "响应加密了怎么解开", "口令加密的返回怎么处理"]
description: "Use when every API response is a CryptoJS Salted__ blob."
version: 0.1.0
tags: [cryptojs, openssl, salted, api-envelope, auth-oracle, jwt, nodejs]
---

# 口令包络 API 分诊（CryptoJS / OpenSSL `Salted__`）

**一句话**：响应（连错误响应一起）整包加密时，**先解包，再判任何东西**；解完错误信道就白送一个认证 oracle。

## 触发信号

- body 是 `{"_enc":1,"v":1,"ts":<ms>,"data":"U2FsdGVkX1..."}` 这类包装，或干脆一整串 base64
- base64 解开后前 8 字节是 `Salted__`（**base64 前缀几乎必然以 `U2FsdGVkX1` 开头**）
- 同接口换个 token 后密文字节数变化 ⇒ 密文里装的是结构化数据，不是错误串
- 错误响应也是密文（401/500 都给 `_enc` 包络）
- 典型载体：Node.js 贴牌 SaaS、国产客服/支付/白标后台；`Server: uWebSockets` 很常见

## 一、先判形态：口令派生，不是裸 key

看到 `Salted__` 就停止猜「16/24/32 字节密钥」，那是另一套（裸 key + 固定 IV）。这里是
**CryptoJS `AES.encrypt(msg, passphrase)`**：随机 salt 参与派生，key/iv 都不是硬编码的。

```python
def evp(pw, salt):          # OpenSSL EVP_BytesToKey, MD5, 1 round
    d = b''; p = b''
    while len(d) < 48:
        p = hashlib.md5(p + pw + salt).digest(); d += p
    return d[:32], d[32:48]     # key(32) / iv(16)

raw  = base64.b64decode(b64)    # raw[:8] == b'Salted__'
salt, ct = raw[8:16], raw[16:]
key, iv  = evp(PASSPHRASE, salt)
pt = AES.new(key, AES.MODE_CBC, iv).decrypt(ct)
pt = pt[:-pt[-1]]               # PKCS7；末字节被污染时退回 pt.rstrip(b'\x00') 或原样
```

直接跑：`python3 scripts/decrypt_salted.py '<body或JSON>' '<passphrase>'`（自动从 `_enc.data` 取串、宽容去填充）。

## 二、口令去哪拿

按命中率排序：

1. **访客端/挂件 JS 与监控脚本**——`AES.encrypt(` 调用点旁边那个整句常量（见下条）
2. **整句硬编码是常态**：`KEFU_API_2024_ENC_KEY_!@#$%`、`XYZ_2024_SECRET_@#!` 这种带年份+业务名的完整字符串。
   别只搜 `key/secret`，直接 grep `[A-Z_]{8,}_[A-Za-z0-9_!@#$%^&*]{6,}`
3. 前端 bundle 里的 `CryptoJS.AES.encrypt(x, '...')`、`.toString()` 链
4. 同一口令**通常同时用于请求体**：解通响应后拿它构造请求，能伪造服务端以为合法的参数

## 三、错误信道 = 免费认证 oracle（本卡最值钱的一段）

包络把 401/500 也加密了，握口令就握了完整错误面。**同一路由四发，逐发解密比对**：

| 发送 | 解密后 message | 读出的结论 |
|---|---|---|
| 无认证头 | `缺少认证信息` | 该路由要认证头 |
| `Authorization: Bearer bogus` | `jwt malformed` | **头名 = Authorization: Bearer** |
| 自签 HS256 任意密钥 | `invalid signature` | jsonwebtoken 验签，可继续爆密钥 |
| `alg:none` | `jwt signature is required` | 强制签名，none 不可用 |

四发拿齐「头名 + 算法栈 + 是否接受 none」，不用猜、不用读源码。
**同名路由回不同句**（`缺少认证信息` vs `认证失败`）= 两个不同中间件，分别记账。

## 四、判死要快

- **登录口固定串 = 无 oracle**：空 JSON / NoSQL `$ne` `$gt` `$regex` / SQLi / 数组 / null /
  `admin:admin` 全回**一字不差**同一句 ⇒ 不是注入面，也没有用户名枚举。记一行，换面，别加字典。
- **JWT 密钥**：先跑常见词 + 目标词变异（品牌/域名/年份/`!@#$`）几千条，全 `invalid signature` 就是随机级。
- **路由面先摸全**：登录口和管理面常在**不同前缀**（`/api/v1/admin/login` vs `/api/admin/*`），
  只扫一个必漏。已知存在性判据：密文 401/500 = 真路由，纯文本 `File not found` = 未映射。

## 五、陷阱

1. **密文里 grep 错误串 = 必然全错**。判「这个 JWT 密钥对不对」时在原始 body 搜 `invalid signature`，
   43 个候选会**全部**被误判成「有差异」（密文随机，永远不包含明文串）。正确姿势：先解一发已知错密钥取 baseline，
   之后每个候选**解密后**与 baseline 文本逐字比。
   **同源错误**：把「响应字节数变化」当判据——加密包里只说明明文长度变了，不说明内容。
2. **旧案卷的 404 不可信**。案卷里记成 404 的登录口，一周后重扫可能是 200。
   收口一个面之前，按前缀（`/api`、`/api/v1`、`/api/admin`）各重扫一发。
3. **泛解析坑**：`*.vendor` 全部解析时，子域枚举 0 信息量。先 `getent hosts zzzqqq123.<vendor>` 验一遍。
4. 解出明文只看第一屏就下结论——完整字段里有 `_说明`、内部进程号、房间数这类「值不值得打」的判据。

## 支持文件

- `scripts/decrypt_salted.py` — 从 `_enc.data` / 裸 base64 / 文件读入，EVP_BytesToKey(MD5)+AES-CBC 解密，宽容去填充
- `references/uws-kefu-saas-case.md` — 2026-11 实测：uWebSockets 贴牌客服 SaaS 的完整路由表、stats 明文、四发认证 oracle 报文、login 固定串证据

## 相关

- 裸 key/ECB/CBC 矩阵破解（非 `Salted__` 形态）：`api-response-encryption-recovery`
- 管理登录面 oracle 化（未加密形态）：`admin-auth-oracle-triage`
- 白标客服 SaaS 作为目标类：`support-chat-platform-pentest`

---

## 脚本清单

本卡自带 1 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `decrypt_salted.py` | Decrypt CryptoJS/OpenSSL 'Salted__' blobs (EVP_BytesToKey MD5 + AES-CBC). |

```bash
cd /root/.hermes/skills/security/passphrase-encrypted-api-triage/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```

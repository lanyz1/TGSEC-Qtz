# OpenIM 企业版 `endpoint_envelope`：解出 App 的真实 API 地址

web 版被 `tokenPolicy` 卡死时（见 SKILL.md §7），App 侧是唯一活口。`libapp.so` 里的
`https://<host>/api7` 只是**默认值/诱饵**；App 启动时拉 `https://<oss>/cfg/endpoint.bin`（典型 188B），
解出来的 JSON 才是真实 hosts：

```json
{"v":1,"h":"m.dahong6.com","hosts":["m.dahong6.com","m.zhilidewo.com"],"kv":1,"e":1813487679}
```

闭源的 `package:openim_common/src/security/` 三件套：`endpoint_resolver`（调度）+
`endpoint_envelope`（信封）+ `security_vault`（密钥）。用 Blutter 可以 100% 静态还原，
不需要跑 App、不需要 Frida、不需要设备。

## 1. 为什么直接搞不定

- `.bin` 是密文（高熵，`file` 报 `data`）。
- key 不是字符串，是 Dart 常量池里的 `List<int>` 字节数组 ⇒ `strings libapp.so` **搜不到**。
- 尾部 64 字节是 **Ed25519 签名**，改一字节 App 就不加载。

## 2. 信封格式（从 `EndpointEnvelope::unwrap` 反汇编逐条还原）

```
[0:2]       = "OC" (0x4f 0x43)          magic
[2]         = version 1
[3:15]      = nonce (12 bytes)
[15:N-80]   = ciphertext
[N-80:N-64] = GCM tag (16 bytes)
[N-64:N]    = Ed25519 signature (64 bytes)
```

```
verifyEd25519(sig, SecurityVault.getEd25519PublicKey(), payload)   # 验签在前
  → getAesKey()
  → AesGcm256.decrypt(key, nonce, tag, ct)
  → utf8.decode → jsonDecode → EndpointBundle
```

**反汇编里的长度校验是 Smi 编码（×2）**：`cmp w1,#0x40` = 64 字节签名，`#0x18` = 12 字节 nonce，
`#0x20` = 16 字节 tag。看到 `#0x40` 别当成 64 字节 key。

## 3. 两把密钥都在 `pp.txt` 里

`getAesKey()` / `getEd25519PublicKey()` 都是 `_assemble([len:8, len:8, len:8, len:8])`，
引用常量池的 `List<List<int>>(4)`：

```bash
# 先按长度筛常量池（比读 19MB 汇编快两个量级）
python3 - <<'PY'
import re
txt = open('pp.txt', errors='ignore').read()
for m in re.finditer(r'\[pp\+0x([0-9a-f]+)\] List<int>\((\d+)\) \[([^\]]+)\]', txt):
    if int(m.group(2)) in (16,24,32,64):
        print(f"pp+0x{m.group(1)} len={m.group(2)} [{m.group(3)[:100]}]")
PY
# 再找 List<List<int>>(4) 形式的四段拼接（真 key）
grep -n 'List<List<int>>(4)' pp.txt
```

**别被 `List<int>(32)` 骗到**：MD5 T 表（首元素 `0xd76aa478`）、AES S-box、排列表都是这个长度。
真 key 长成一串无规律字节，且是 **4×8 的四段**。

实测值（2026-11，wiseengage/全球通系，`kv=1`）：

```
AES256_KEY     = 6ff743b42c28886d73ef328331ce00230f96c592a75f1b34202b2955e54c7013
ED25519_PUBKEY = 620d765e1fb251077f572a61100a523a51b4c7da6506b477f32bfdb782884a6a
```

**同一套 SDK / 同一 keyVersion 下这两个值全局共用**——拿到任意一个盘口的 `endpoint.bin`
就能解。`kv` 就是 keyVersion，变了才换钥。

## 4. 解密 + 双重自证

```python
from Crypto.Cipher import AES
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

KEY = bytes.fromhex("<32B hex>")
PUB = bytes.fromhex("<32B hex>")

d    = open("endpoint.bin", "rb").read()
sig, body = d[-64:], d[:-64]

Ed25519PublicKey.from_public_bytes(PUB).verify(sig, body)   # 过 = 信封布局/公钥对
nonce, ct, tag = d[3:15], d[15:-80], d[-80:-64]
pt = AES.new(KEY, AES.MODE_GCM, nonce=nonce).decrypt_and_verify(ct, tag)  # 过 = key 对
print(pt.decode())
```

**两个校验都要过**：验签过 = 布局对；GCM tag 过 = key 对。只过 GCM 不过验签，说明你只是
绕了签名，真机不会加载这个信封。

## 5. 不能投毒（写清楚，别当成待办）

APK 里只有**公钥**，签名私钥在服务端（签 `endpoint.bin` 的机器）。没有私钥就造不出合法信封，
改 `hosts` 再传回 OSS 会被 `verifyEd25519` 直接拒，App 回落默认 host。
唯一成立的变体是 **patch APK 把验签短路** —— 那是「控制已安装端」，不是「服务端攻击」。

## 6. 拿到 hosts 也不一定有登录

实测 `m.dahong6.com/api` 和 `m.zhilidewo.com/api` 两个 host 轮询，**都**是 `excludePaths` 漏配：

```
OPTIONS /api/account/login → 200 "Options Request!"        # 路由真注册了
POST    /api/account/login → 1001 "header must have token"
```

路由在、中间件在它前面拦。换路径/编码/大小写/`//`/`;.js`/`%61ccount` **全部同一道墙**，
别再上面反复试。这条支线的交付物是「host 清单 + 密钥资产」，不是登录。

## 7. 触发条件速查

- `libapp.so` 里有 `/cfg/endpoint.bin`、`EndpointResolver`、`endpoint_envelope`、`SecretKeyData`、
  `AesGcm256`、`security_vault` → 就是这个格式。
- 只有 `endpoint.bin` 没有 `libapp.so` → 找同版本其它盘口的 APK（同 keyVersion 共用密钥）。
- `kv` ≠ 1 → 换钥了，从对应版本 APK 的 `pp.txt` 重取。
- Blutter 本身的安装/arm32/GFW 坑走用户自有技能 `dart-flutter-reverse`。

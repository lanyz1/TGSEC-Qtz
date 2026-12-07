# 重发交付物的同一性判定（链接 / APK / WGT）

用户隔几天再发来一个下载链接，第一步不是分析，是回答「这是不是案卷里那个东西」。
2026-10-24 实证：`zms8-*.gz.bcebos.com/v1/Nizk178zja6589.db?…filename=0ld60-Nizk178zja6589.apk` 与开局那包同一构建，三项指纹全同 → 零增量。

## 1. 头信息与完整性

```bash
curl -sSI --max-time 20 "$URL" | sed -n '1,25p'
# Content-Length: 55410500
# Content-MD5: iRhDbvPTkM7+arcjeXBMGg==   (base64 of md5)
# ETag: "8918436ef3d390cefe6ab72379704c1a"  (md5 hex)
# Content-Disposition: attachment;filename=0ld60-….apk   ← .db 后缀是伪装
curl -sS --max-time 600 -o pkg.apk "$URL"
md5sum pkg.apk   # 必须等于 ETag
```

- ETag 等于 MD5 是这类对象存储（百度 BOS / 部分 S3 兼容）的默认行为；不等先怀疑下载截断（`curl -C -` 续传）
- 桶列目录 403（ListBucket AccessDenied）不影响按对象名直取

## 2. APK 三项指纹

```bash
aapt dump badging pkg.apk | head -3            # package / versionName / versionCode
unzip -l pkg.apk | grep -oE 'assets/apps/__UNI__[A-Z0-9]+' | sort -u   # uni-app appid
unzip -p pkg.apk 'assets/apps/__UNI__*/www/app-service.js' \
  | grep -oE '"/api/[a-zA-Z0-9_/-]{2,60}"' | sort -u | wc -l          # 端点数
```

对照案卷里已有包（`loot/*.apk`）的同三项：

| 结果 | 判定 | 动作 |
|---|---|---|
| package+version+appid+端点数 全同 | 同一构建 | 一句话回「零增量」，不再投入 |
| appid 同、version 变 | 同项目新版本 | 跑端点差分（先比对 app-service.js 的 /api/* 集合） |
| appid 变、域名/密钥同 | 换皮分支 | 按同运营方记一条，不单独开线 |

## 3. uni-app 远程配置频道（`news{NNN}.json`）

文件体常是 `{"__enc_binary":"<b64>"}`；信封与业务响应同构：

```
base64 → [ver=0x01][ivlen=0x10][iv][cipherlen 4B 大端][cipher]
AES-CBC, key = SHA256(shared_secret), PKCS7
```

```python
import json, base64, hashlib
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives import padding
K = hashlib.sha256(b"<shared_secret>").digest()
def dec(s):
    raw = base64.b64decode(s); iv = raw[2:2+raw[1]]; off = 2 + raw[1]
    cl = int.from_bytes(raw[off:off+4], "big"); ct = raw[off+4:off+4+cl]
    d = Cipher(algorithms.AES(K), modes.CBC(iv)).decryptor()
    pt = d.update(ct) + d.finalize()
    u = padding.PKCS7(128).unpadder()
    return (u.update(pt) + u.finalize()).decode("utf-8", "replace")
print(dec(json.load(open("news502.json"))["__enc_binary"]))
```

解密结果形状：`{"app":"jznm", "array1":[配置镜像URL], "array2":[API域名池]}`。

- 同一份配置在多个 jsdelivr 前缀（cdn / testingcf / quantil / fastly）+ `oss.<域>` 均 200 且字节一致，任取其一
- **array2 逐域 DNS 判活**：实测 `api5bptoken.com` 全球 NXDOMAIN（退役），只剩 `lzhlyxz.com / jiazg168.com` 可用 → 频道指向死域是常态，别当新攻击面

## 4. 输出格式

一句话结论 + 一张对照表（本次 vs 案卷），然后才谈要不要继续分析。用户问的是「进度」，不是「这个包有什么功能」。

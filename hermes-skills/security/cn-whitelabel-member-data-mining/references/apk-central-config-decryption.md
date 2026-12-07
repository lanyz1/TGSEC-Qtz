# APK 中央配置解密：从 BuildConfig 到隐藏站点服务器

目标：把 APK 里的「中央配置接口」解出来，拿到备用域名和另一台站点服务器。

## 1. 拆包与反编译
```bash
unzip -l target.apk | grep -E 'classes|lib/'
unzip -o target.apk 'classes*.dex' -d dex/
# 壳 dex 会让 jadx 全量卡住：逐个反编译可读的 dex
for d in dex/classes*.dex; do jadx -d jadx_dex "$d"; done
```
先在 `all_dex_strings.txt` 里搜 IP/域名，确认有哪几个后端。

## 2. 找密钥与站点码
```bash
grep -rn 'AES_SECRET_KEY\|SITECODE\|CENTERDOMAINS\|DOMAINS' jadx_dex/sources | head
grep -rln 'Cipher.getInstance' jadx_dex/sources
```
`BuildConfig` 里通常有：
- `AES_SECRET_KEY`（32 字符 → AES-256，用于 WebView 凭证）
- `SITECODE`（如 `xx4`，中央配置的站点参数）
- `CENTERDOMAINS[]`（18 个左右的中央接口域名）
- `DOMAINS[]`（站点域名通配）

## 3. 找真正的解密函数
`Cipher.getInstance("AES/GCM/NoPadding")` 所在的类才是关键。**注意 key 不一定复用 BuildConfig**：

```java
private String decryptCenterData(String str) {
    ...
    byte[] key = "<32字符>".getBytes(UTF_8);
    byte[] iv  = "<12字符>".getBytes(UTF_8);
    Cipher c = Cipher.getInstance("AES/GCM/NoPadding");
    c.init(DECRYPT_MODE, new SecretKeySpec(key,"AES"), new GCMParameterSpec(128, iv));
    return new String(c.doFinal(Base64.decode(pad(str), 0)), UTF_8);
}
```

另一种模式是动态 IV：`currentSafeBase64IV = Base64.encodeToString(12字节SecureRandom, NO_WRAP|URL_SAFE|NO_PADDING)`，放在 `Authorization` 头里给 WebView。**这种 IV 只对 WebView 页面生效，中央配置接口往往仍用固定 IV** —— 先用固定 IV 解，解不开再试动态。

## 4. 解密脚本模板
```python
import base64, requests, json
from Crypto.Cipher import AES
KEY, IV = b'<32字符>', b'<12字符>'
r = requests.get(f'{CENTER}/?code={SITE}', timeout=10, verify=False)
j = json.loads(r.content.decode('utf-8-sig'))
data = (j.get('data') or {}).get('data', '')
ct = base64.urlsafe_b64decode(data + '=' * (-len(data) % 4))
pt = AES.new(KEY, AES.MODE_GCM, nonce=IV).decrypt_and_verify(ct[:-16], ct[-16:])
print(json.dumps(json.loads(pt), ensure_ascii=False, indent=1))
```

## 5. 输出怎么用
典型明文：
```json
{"center_domain":[...18条...],"site_domain":[...8条...]}
```
- `site_domain` 里的**裸 IP:8088** 常是另一台站点服务器（同库同 API、可能没有 WAF），优先拿它做后续测试。
- 其余是 DDoS/CDN 前置域名（`*.ddos58.com`、Cloudflare），只用于确认存活。
- 18 个 center_domain 通常指向同一后端，不必逐个深挖；解一次即可。

## Pitfalls
- 固定 IV 时密文首块前缀在所有响应里相同；前缀相同不代表它是 IV，别直接把前 12/16 字节当 nonce 去试。
- GCM 的 MAC 失败（`ValueError: MAC check failed`）说明 key 或 IV 错，不要继续用 CBC/ECB 硬解 —— 去找另一个 decrypt 函数。
- 反编译 `BuildConfig` 可能在 `classes.dex`，而业务解密类在 `classes6.dex`；逐 dex 搜，不要只看主 dex。

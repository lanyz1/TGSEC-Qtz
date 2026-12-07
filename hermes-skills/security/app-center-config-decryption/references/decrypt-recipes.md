# Center-config decryption recipes

## APK decompile

```bash
curl -k -sSL -D- '<android_url>' -o app.apk   # follow the 302 to /pan4/<random>.apk
unzip -o app.apk 'classes*.dex' -d dex/
for d in dex/classes*.dex; do jadx -d out "$d"; done
grep -rn 'decryptCenterData\|GCMParameterSpec\|AES/GCM\|Authorization' out/sources | head
```

Read the `decryptCenterData` method: it holds the AES-256 key (32 hex chars) and a fixed 12-byte IV.

## Decrypt snippet

```python
import base64
from Crypto.Cipher import AES

KEY = bytes.fromhex('<32 hex chars from decryptCenterData>')
IV  = b'<12 ascii bytes from decryptCenterData>'
ct  = base64.urlsafe_b64decode(data + '=' * (-len(data) % 4))
pt  = AES.new(KEY, AES.MODE_GCM, nonce=IV).decrypt_and_verify(ct[:-16], ct[-16:])
print(pt.decode())
```

## Fetch

```python
r = requests.get(f'https://{host}/?code={code}',
                 headers={'Host': host}, proxies={'http': px, 'https': px},
                 verify=False, timeout=12)
data = r.json()['data']['data']
```

The site root is often the CDN edge IP with `Host: <ip>:<port>`; the vhost must match the IP form the edge expects.

## What good output looks like

```json
{"center_domain": ["<rand>.storagesproxy.com", "<rand>.centedikku.cc", "fix.anti-x.xyz"],
 "site_domain":  ["74zp704vq.<brand>.top", "154.38.99.114:8088"]}
```

Dozens of branded domains per site. Each is a new host to fingerprint; most wildcard to CDN edges. Use them to expand the surface, not as proof of origin.

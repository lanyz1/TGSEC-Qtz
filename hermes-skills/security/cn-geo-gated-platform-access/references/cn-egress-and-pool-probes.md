# CN 出口与域名池探针

## 1. 拉 CN 代理并验活

```python
import requests
lst = requests.get('https://api.proxyscrape.com/v2/?request=getproxies&protocol=http&country=CN&timeout=5000', timeout=20).text.split()
work = []
for p in lst:
    try:
        r = requests.get(TARGET, proxies={'http': f'http://{p}', 'https': f'http://{p}'},
                         timeout=12, verify=False,
                         headers={'User-Agent': 'Mozilla/5.0 (Linux; Android 13) Chrome/120 Mobile'})
        if r.status_code == 200 and len(r.text) > 2000 and '403' not in r.text[:200]:
            work.append(p)
    except Exception:
        pass
print(work)   # 通常只剩 1 个
```

验活标准必须是「真实页面」，不是状态码。WAF 拦截页也可能 200，按正文特征排除。

## 2. 从前端 asset 提取域名池

```bash
# 1) 主页（走 CN 代理）拿 asset 名
curl --proxy http://<cn> -sSk "https://<www>/" | grep -oE '(src|href)="[^"]+"'
# 2) 拉主包，找 domain.json / oss / s3 线索
curl --proxy http://<cn> -sSk "https://<www>/assets/index-XXXX.js" -o idx.js
grep -oE 'https?://[A-Za-z0-9._~:/?#@!$&()*+,;=%-]{6,140}' idx.js | sort -u | grep -iE 'domain|oss-|s3\.|amazonaws|aliyuncs'
# 3) 域名清单多为公开对象，直连即可
curl -sS "https://<oss-or-s3>/<name>-domain.json"
# → ["https://h5-a.com","https://api-a.com","http://1.2.3.4:45678"]
```

## 3. 逐边缘探针 + 路由 oracle

```python
def edge_probe(host):
    out = {}
    r = s.get(host + '/api/ping', timeout=15)          # 同后端判据：{"message":"pong"}
    out['ping'] = r.text[:60]
    r = s.get(host + '/api/admin/public-config', timeout=15)
    out['cfg'] = (r.status_code, r.text[:120])          # 403=白名单  401=真身  200=配置泄露
    return out

# 存在性 oracle：对候选管理路由发 error-method（GET 打 POST-only）
for p in CANDIDATES:
    r = s.get(host + '/api/' + p, timeout=8)
    if 'method is not supported' in r.text:   # 405 带路由名 + Supported methods
        print(p, 'EXISTS', r.text[:160])
    elif '已被禁止访问' in r.text:
        print(p, 'EXISTS(allowlist)')
```

常见候选族（Laravel 风）：`admin/auth/login|logout|change-password`、`admin/public-config|settings|dashboard|users|products|product-categories|banners|meetings|roles|menus|permissions`、`admin/news/list|create`、`admin/upload`。

## 4. 登录/注册计数纪律

```python
# 每次 POST 都算一次尝试：每出口 IP <=5 次，之后 403 黑名单。
# 结果分类写三个计数器：locked / ip_banned / wrong_creds，只有 wrong_creds 计入覆盖。
```

注册频控实测：约 6s 间隔可连续推进；连发 <=2 次即 `请求过于频繁`。

## 5. 加固壳快速判 bait

```bash
unzip -l app.apk | grep -E 'META-INF/.*\.(RSA|SF)|classes.*dex|assets/apg'
python3 - <<'PY'
import math, collections
d=open('payload.bin','rb').read()
c=collections.Counter(d); n=len(d)
print('entropy', round(-sum(v/n*math.log2(v/n) for v in c.values()),3))  # 8.0 = 随机/诱饵
PY
```

三判据：无签名 + 载荷熵 8.0 + 壳引用的 cfg 资产缺失 → 诱饵包，转 CN 真包/动态抓包。

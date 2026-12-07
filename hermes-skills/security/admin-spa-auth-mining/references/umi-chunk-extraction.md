# UmiJS / ant-design-pro chunk 映射与全量提取

目标：从 `umi.<hash>.js` 主 bundle 还原全部路由 chunk 的 URL，下载后抽取主 bundle 里没有的 item 级 API。

## 1. 结构

UmiJS 产物：
- `/umi.<hash>.js` — 主 bundle（含路由表、chunk 映射、公共模块）
- `/umi.<hash>.css`
- `/p__<Route>__index.<hash>.async.js` — 每个页面一个 chunk
- `/t__plugin-layout__Layout.<hash>.async.js` — 布局插件

主 bundle 里的两张表：

```js
// chunk id -> 名称
{9366:"p__User__Login__index", 8519:"p__Member__User__index", ...}
// chunk id -> 8 位 hash
{9366:"414de692", 8519:"3109259a", ...}
```

## 2. 解析并下载

```python
import re, os, requests

host = "https://<admin_host>"
s = open("admin.js", encoding="utf-8", errors="ignore").read()

names = dict(re.findall(r'(\d+):"(p__[A-Za-z0-9_]+)"', s))
hashes = {}
for m in re.finditer(r'(\d+):"([0-9a-f]{8})"', s):
    hashes.setdefault(m.group(1), m.group(2))

os.makedirs("chunks", exist_ok=True)
for cid, name in names.items():
    h = hashes.get(cid)
    if not h:
        continue
    url = f"{host}/{name}.{h}.async.js"
    r = requests.get(url, timeout=20, verify=False)
    if r.status_code == 200 and len(r.content) > 100:
        open(f"chunks/{name}.js", "w", encoding="utf-8").write(r.text)
        print("OK", name, len(r.text))
```

注意：
- 同名 chunk 可能因 hash 表顺序取错；以 bundle 里 `m.u` 函数的真实拼接为准，必要时同时试两个 hash。
- 有的 chunk 只有几百字节，是 `webpackChunk...push([[id],{module:...}])` 的壳，真正逻辑在共享模块 id 里（去主 bundle 搜 `moduleId:function`）。

## 3. 从 chunk 抽 API

```python
import re, glob
for f in glob.glob("chunks/*.js") + ["admin.js"]:
    s = open(f, encoding="utf-8", errors="ignore").read()
    for m in re.finditer(r'(path|url):"(/[^"]+)"', s):
        print(f.split("/")[-1], m.group(1), m.group(2))
    for m in re.finditer(r'method:"(GET|POST|PUT|DELETE|PATCH)"', s):
        print(f.split("/")[-1], "method", m.group(1))
```

## 4. 登录 chunk 的读法

`p__User__Login__index.<hash>.async.js` 里找：

```js
I.Z.v1.login({...i, password:(0,g.dh)(G, i.password||"")})
```

- `I.Z.v1.login` — API 客户端方法名，对应路径 `/v1/login`；
- `g.dh` — 加密函数，在共享模块里通常是 `setPublicKey(ee); encrypt(j)`（JSEncrypt，PKCS#1 v1.5）；
- `g.H4` — 包一层取公钥再回调，内部调 `encryptKey`（`/v1/encrypt`）；
- 表单字段列表（`name:"username"`、`name:"password"`、`name:"googleCode"`）就是登录 body 的候选键。

## 5. 隐藏路由的判断

主 bundle 的 `path:"/v1/..."` 往往只覆盖列表/详情；chunk 里才会出现：

- `/{id}/status`、`/{id}/hidden`、`/{id}/isPush`、`/{id}/rollback`
- `/{id}/incBalance`、`/{id}/decBalance`
- `/{id}/google-auth/reset`、`/{id}/force-logout`
- `/{id}/invite-code`、`/{id}/disableDividend`
- `blob-s3-sign`、`excel-log`、`*-export`、`*-batch`

这些是后认证阶段的高价值 action，拿到 token 后优先验证。
